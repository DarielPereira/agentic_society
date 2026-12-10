"""TDD tests for scrypt password hashing and DB-backed session authentication."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agentic_society.arena.auth import (
    AuthService,
    hash_password,
    hash_session_token,
    verify_password,
)
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import (
    ArenaValidationError,
    AuthenticationError,
    ConflictError,
)


def test_scrypt_password_hashing_salts_and_verifies() -> None:
    h1 = hash_password("correct-horse-battery")
    h2 = hash_password("correct-horse-battery")
    assert h1 != h2
    assert h1.startswith("scrypt$")
    assert "correct-horse-battery" not in h1
    assert verify_password("correct-horse-battery", h1) is True
    assert verify_password("wrong-password", h1) is False
    assert verify_password("correct-horse-battery", "malformed-hash") is False


def test_register_login_resolve_and_logout_lifecycle(tmp_path: Path) -> None:
    db = ArenaDatabase(tmp_path / "arena.db")
    db.initialize()
    auth = AuthService(db, session_ttl_days=7)

    user, token = auth.register("Neo_01", "matrix-pass-123")
    assert user.username == "Neo_01"
    assert user.is_developer is False
    assert len(token) >= 32

    # Raw token is never stored in DB — only its SHA-256 hash
    with db.read_connection() as conn:
        row = conn.execute("SELECT token_hash FROM sessions").fetchone()
    assert row is not None
    assert row["token_hash"] != token
    assert row["token_hash"] == hash_session_token(token)

    resolved = auth.resolve_session(token)
    assert resolved is not None
    assert resolved.id == user.id
    assert resolved.username == "Neo_01"

    # Case-insensitive login succeeds and issues a distinct session token
    logged_in, token2 = auth.login("neo_01", "matrix-pass-123")
    assert logged_in.id == user.id
    assert token2 != token

    # Logout invalidates only the logged-out token
    auth.logout(token)
    assert auth.resolve_session(token) is None
    assert auth.resolve_session(token2) is not None


def test_register_rejects_duplicate_case_insensitive_and_bad_inputs(tmp_path: Path) -> None:
    db = ArenaDatabase(tmp_path / "arena.db")
    db.initialize()
    auth = AuthService(db)

    auth.register("Trinity", "password-1234")
    with pytest.raises(ConflictError):
        auth.register("trinity", "password-5678")

    with pytest.raises(ArenaValidationError):
        auth.register("ab", "password-1234")
    with pytest.raises(ArenaValidationError):
        auth.register("bad user!", "password-1234")
    with pytest.raises(ArenaValidationError):
        auth.register("valid_user", "short")


def test_login_invalid_credentials_uses_uniform_error(tmp_path: Path) -> None:
    db = ArenaDatabase(tmp_path / "arena.db")
    db.initialize()
    auth = AuthService(db)
    auth.register("Morpheus", "red-pill-999")

    with pytest.raises(AuthenticationError) as exc_missing:
        auth.login("unknown_user", "red-pill-999")
    with pytest.raises(AuthenticationError) as exc_wrong_pw:
        auth.login("Morpheus", "blue-pill-000")

    assert str(exc_missing.value) == str(exc_wrong_pw.value)


def test_expired_session_is_rejected_and_cleaned_up(tmp_path: Path) -> None:
    db = ArenaDatabase(tmp_path / "arena.db")
    db.initialize()
    auth = AuthService(db, session_ttl_days=1)

    _, token = auth.register("Oracle", "cookie-baker-42")
    future = datetime.now(UTC) + timedelta(days=2)

    assert auth.resolve_session(token, now=future) is None

    with db.read_connection() as conn:
        remaining = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    assert remaining == 0
