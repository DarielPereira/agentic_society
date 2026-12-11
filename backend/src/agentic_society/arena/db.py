"""SQLite WAL database management, schema initialization, and idempotent arena seeding."""

import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from agentic_society.arena.icons import get_house_icon_id
from agentic_society.state import load_roster

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    is_developer INTEGER NOT NULL DEFAULT 0 CHECK (is_developer IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    icon_id TEXT NOT NULL,
    tier TEXT NOT NULL CHECK (tier IN ('system', 'free', 'registered')),
    owner_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'retired')),
    current_version_id TEXT,
    created_ip TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_agents_tier_status ON agents(tier, status, created_at);
CREATE INDEX IF NOT EXISTS idx_agents_owner_status ON agents(owner_user_id, status);
CREATE INDEX IF NOT EXISTS idx_agents_created_ip ON agents(created_ip, created_at);

CREATE TABLE IF NOT EXISTS agent_versions (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL CHECK (version_number >= 1),
    strategy_prompt TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (agent_id, version_number)
);

CREATE INDEX IF NOT EXISTS idx_agent_versions_agent_id
    ON agent_versions(agent_id, version_number);

CREATE TABLE IF NOT EXISTS tournaments (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL CHECK (mode IN ('live', 'mock')),
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    seed INTEGER,
    doubler_agent_id TEXT REFERENCES agents(id) ON DELETE SET NULL,
    config_json TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_tournaments_mode_status_completed
    ON tournaments(mode, status, completed_at DESC);

CREATE TABLE IF NOT EXISTS tournament_participants (
    tournament_id TEXT NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    seat_index INTEGER NOT NULL CHECK (seat_index >= 0),
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE RESTRICT,
    agent_version_id TEXT NOT NULL REFERENCES agent_versions(id) ON DELETE RESTRICT,
    version_number INTEGER NOT NULL CHECK (version_number >= 1),
    role TEXT NOT NULL CHECK (role IN ('regular', 'doubler')),
    initial_balance TEXT NOT NULL,
    final_balance TEXT,
    final_rank INTEGER,
    eliminated INTEGER NOT NULL DEFAULT 0 CHECK (eliminated IN (0, 1)),
    idle_decay_amount TEXT,
    PRIMARY KEY (tournament_id, agent_id),
    UNIQUE (tournament_id, seat_index)
);

CREATE INDEX IF NOT EXISTS idx_tournament_participants_agent
    ON tournament_participants(agent_id, tournament_id);
CREATE INDEX IF NOT EXISTS idx_tournament_participants_version
    ON tournament_participants(agent_version_id);

CREATE TABLE IF NOT EXISTS tournament_encounters (
    tournament_id TEXT NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    round_num INTEGER NOT NULL CHECK (round_num >= 1),
    encounter_num INTEGER NOT NULL CHECK (encounter_num >= 1),
    opener_agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE RESTRICT,
    responder_agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE RESTRICT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    PRIMARY KEY (tournament_id, round_num, encounter_num)
);

CREATE INDEX IF NOT EXISTS idx_tournament_encounters_participants
    ON tournament_encounters(tournament_id, opener_agent_id, responder_agent_id);

CREATE TABLE IF NOT EXISTS tournament_steps (
    tournament_id TEXT NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    round_num INTEGER NOT NULL CHECK (round_num >= 1),
    encounter_num INTEGER NOT NULL CHECK (encounter_num >= 1),
    step INTEGER NOT NULL CHECK (step >= 1),
    speaker_agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE RESTRICT,
    counterparty_agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE RESTRICT,
    private_thought TEXT NOT NULL,
    public_message TEXT NOT NULL,
    transfer_status TEXT NOT NULL CHECK (transfer_status IN ('none', 'succeeded', 'rejected')),
    transfer_amount TEXT,
    fee_amount TEXT,
    minted_bonus TEXT,
    credited_amount TEXT,
    rejection_reason TEXT,
    fallback_reason TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tournament_id, round_num, encounter_num, step)
);

CREATE INDEX IF NOT EXISTS idx_tournament_steps_encounter
    ON tournament_steps(tournament_id, round_num, encounter_num, step);

CREATE TABLE IF NOT EXISTS tournament_belief_snapshots (
    tournament_id TEXT NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    round_num INTEGER NOT NULL CHECK (round_num >= 1),
    encounter_num INTEGER NOT NULL CHECK (encounter_num >= 1),
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE RESTRICT,
    belief_graph_json TEXT NOT NULL,
    truncated INTEGER NOT NULL DEFAULT 0 CHECK (truncated IN (0, 1)),
    fallback_reason TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tournament_id, round_num, encounter_num, agent_id)
);

CREATE INDEX IF NOT EXISTS idx_tournament_belief_agent
    ON tournament_belief_snapshots(tournament_id, agent_id, round_num, encounter_num);

CREATE TABLE IF NOT EXISTS scheduler_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1)),
    pause_reason TEXT,
    next_run_at TEXT,
    last_run_at TEXT,
    updated_at TEXT NOT NULL
);
"""


def utc_now_iso() -> str:
    """Return a normalized UTC ISO-8601 timestamp string."""
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class ArenaDatabase:
    """Thin SQLite WAL connection and transaction helper for the Arena platform."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path.resolve()

    def _open_connection(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=5.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    @contextmanager
    def read_connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a short-lived WAL-configured read connection and close it cleanly."""
        conn = self._open_connection()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute statements inside an atomic BEGIN IMMEDIATE transaction."""
        conn = self._open_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        """Create arena tables and indexes idempotently with WAL mode enabled."""
        conn = self._open_connection()
        try:
            conn.executescript(SCHEMA_SQL)
        finally:
            conn.close()

        now = utc_now_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO scheduler_state (
                    id, paused, pause_reason, next_run_at, last_run_at, updated_at
                )
                VALUES (1, 0, NULL, NULL, NULL, ?)
                """,
                (now,),
            )

    def recover_stale_running_tournaments(self) -> int:
        """Mark any leftover 'running' tournaments from a previous server crash as 'failed'."""
        now = utc_now_iso()
        with self.transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE tournaments
                SET status = 'failed',
                    completed_at = ?,
                    error_message = COALESCE(
                        error_message,
                        'Server restarted during tournament execution.'
                    )
                WHERE status = 'running'
                """,
                (now,),
            )
            return int(cursor.rowcount)

    def seed_house_agents(self, config_dir: Path) -> int:
        """Idempotently seed default house personas from config/roster.json as system agents."""
        roster_path = config_dir / "roster.json"
        if not roster_path.is_file():
            return 0

        profiles = load_roster(roster_path)
        inserted = 0
        now = utc_now_iso()

        with self.transaction() as conn:
            for profile in profiles:
                existing = conn.execute(
                    "SELECT id FROM agents WHERE id = ? OR name = ?",
                    (profile.id, profile.short_name),
                ).fetchone()
                if existing is not None:
                    continue

                if profile.prompt_file is None:
                    raise ValueError(
                        f"House roster entry {profile.id!r} is missing required prompt_file."
                    )
                prompt_path = (config_dir / profile.prompt_file).resolve()
                strategy_prompt = prompt_path.read_text(encoding="utf-8").strip()
                version_id = f"{profile.id}_v1"
                icon_id = get_house_icon_id(profile.id)

                conn.execute(
                    """
                    INSERT INTO agents (
                        id, name, icon_id, tier, owner_user_id, status,
                        current_version_id, created_ip, created_at, updated_at
                    )
                    VALUES (?, ?, ?, 'system', NULL, 'active', ?, NULL, ?, ?)
                    """,
                    (profile.id, profile.short_name, icon_id, version_id, now, now),
                )
                conn.execute(
                    """
                    INSERT INTO agent_versions (
                        id, agent_id, version_number, strategy_prompt, created_at
                    )
                    VALUES (?, ?, 1, ?, ?)
                    """,
                    (version_id, profile.id, strategy_prompt, now),
                )
                inserted += 1

        return inserted

    def seed_developer_account(self, username: str, password_hash: str) -> bool:
        """Idempotently create or promote a local developer account."""
        clean_username = username.strip()
        if not clean_username:
            return False

        now = utc_now_iso()
        with self.transaction() as conn:
            existing = conn.execute(
                "SELECT id, is_developer FROM users WHERE username = ?",
                (clean_username,),
            ).fetchone()
            if existing is not None:
                if existing["is_developer"] != 1:
                    conn.execute(
                        "UPDATE users SET is_developer = 1 WHERE id = ?",
                        (existing["id"],),
                    )
                return False

            user_id = f"usr_{uuid.uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO users (id, username, password_hash, is_developer, created_at)
                VALUES (?, ?, ?, 1, ?)
                """,
                (user_id, clean_username, password_hash, now),
            )
            return True
