"""Stdlib scrypt password hashing and DB-backed session authentication service."""

import hashlib
import hmac
import re
import secrets
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from agentic_society.arena.db import ArenaDatabase, utc_now_iso
from agentic_society.arena.errors import (
    ArenaValidationError,
    AuthenticationError,
    ConflictError,
)

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,24}$")
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_INVALID_CREDENTIALS_MSG = "Invalid username or password."


@dataclass(frozen=True)
class AuthUser:
    """Authenticated user identity resolved from a session cookie."""

    id: str
    username: str
    is_developer: bool
    created_at: str


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted stdlib scrypt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n_val = int(parts[1])
        r_val = int(parts[2])
        p_val = int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
    except ValueError:
        return False
    if n_val <= 1 or r_val <= 0 or p_val <= 0 or not salt or not expected:
        return False

    computed = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n_val,
        r=r_val,
        p=p_val,
        dklen=len(expected),
    )
    return hmac.compare_digest(computed, expected)


def hash_session_token(raw_token: str) -> str:
    """Hash a session token with SHA-256 before storing or querying in SQLite."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def validate_username(username: str) -> str:
    """Validate and normalize a username (3-24 chars, alphanumeric/_/-)."""
    clean = username.strip()
    if not _USERNAME_RE.fullmatch(clean):
        raise ArenaValidationError(
            "Username must be 3-24 characters using only letters, digits, '_' or '-'."
        )
    return clean


def validate_password(password: str) -> str:
    """Validate password length (8-128 chars)."""
    if len(password) < 8 or len(password) > 128:
        raise ArenaValidationError("Password must be between 8 and 128 characters.")
    return password


def _parse_iso_utc(raw: str) -> datetime:
    normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


class AuthService:
    """Manages user registration, login, logout, and HTTP-only cookie sessions."""

    def __init__(self, db: ArenaDatabase, *, session_ttl_days: int = 14) -> None:
        self._db = db
        self._session_ttl_days = session_ttl_days

    def _create_session_in_tx(
        self,
        conn: sqlite3.Connection,
        user_id: str,
        *,
        now: datetime | None = None,
    ) -> str:
        current = now.astimezone(UTC) if now is not None else datetime.now(UTC)
        expires = current + timedelta(days=self._session_ttl_days)
        raw_token = secrets.token_urlsafe(32)
        conn.execute(
            """
            INSERT INTO sessions (token_hash, user_id, created_at, expires_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                hash_session_token(raw_token),
                user_id,
                current.isoformat().replace("+00:00", "Z"),
                expires.isoformat().replace("+00:00", "Z"),
            ),
        )
        return raw_token

    def register(self, username: str, password: str) -> tuple[AuthUser, str]:
        """Register a new user account and immediately issue a session token."""
        clean_username = validate_username(username)
        validate_password(password)
        pw_hash = hash_password(password)
        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        created_at = utc_now_iso()

        try:
            with self._db.transaction() as conn:
                conn.execute(
                    """
                    INSERT INTO users (id, username, password_hash, is_developer, created_at)
                    VALUES (?, ?, ?, 0, ?)
                    """,
                    (user_id, clean_username, pw_hash, created_at),
                )
                raw_token = self._create_session_in_tx(conn, user_id)
        except sqlite3.IntegrityError as exc:
            raise ConflictError(f"Username {clean_username!r} is already taken.") from exc

        return (
            AuthUser(
                id=user_id,
                username=clean_username,
                is_developer=False,
                created_at=created_at,
            ),
            raw_token,
        )

    def login(self, username: str, password: str) -> tuple[AuthUser, str]:
        """Authenticate an existing user and issue a fresh session token."""
        clean_username = username.strip()
        if not clean_username or not password:
            raise AuthenticationError(_INVALID_CREDENTIALS_MSG)

        with self._db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT id, username, password_hash, is_developer, created_at
                FROM users
                WHERE username = ?
                """,
                (clean_username,),
            ).fetchone()

        if row is None or not verify_password(password, row["password_hash"]):
            raise AuthenticationError(_INVALID_CREDENTIALS_MSG)

        with self._db.transaction() as conn:
            raw_token = self._create_session_in_tx(conn, row["id"])

        return (
            AuthUser(
                id=row["id"],
                username=row["username"],
                is_developer=bool(row["is_developer"]),
                created_at=row["created_at"],
            ),
            raw_token,
        )

    def logout(self, raw_token: str | None) -> None:
        """Invalidate a session token if present."""
        if not raw_token:
            return
        token_hash = hash_session_token(raw_token)
        with self._db.transaction() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def resolve_session(
        self,
        raw_token: str | None,
        *,
        now: datetime | None = None,
    ) -> AuthUser | None:
        """Resolve an active session token to its AuthUser, deleting expired tokens."""
        if not raw_token:
            return None

        token_hash = hash_session_token(raw_token)
        with self._db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT s.expires_at, u.id, u.username, u.is_developer, u.created_at
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()

        if row is None:
            return None

        current = now.astimezone(UTC) if now is not None else datetime.now(UTC)
        if _parse_iso_utc(row["expires_at"]) <= current:
            with self._db.transaction() as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            return None

        return AuthUser(
            id=row["id"],
            username=row["username"],
            is_developer=bool(row["is_developer"]),
            created_at=row["created_at"],
        )

    def count_active_agents(self, user_id: str) -> int:
        """Return the number of currently active registered agents owned by user_id."""
        with self._db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM agents
                WHERE owner_user_id = ? AND status = 'active'
                """,
                (user_id,),
            ).fetchone()
        return int(row["cnt"]) if row is not None else 0
