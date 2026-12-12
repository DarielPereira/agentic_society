"""TDD tests for SQLite WAL arena database schema and idempotent seeding."""

import sqlite3
from pathlib import Path

import pytest

from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.icons import is_valid_icon_id


def _create_sample_config_dir(tmp_path: Path) -> Path:
    config_dir = tmp_path / "config"
    agents_dir = config_dir / "agents"
    agents_dir.mkdir(parents=True)
    roster_items = []
    for idx, name in enumerate(["Alice", "Bob", "Carol", "Dave", "Eve", "Frank"], start=1):
        prompt_rel = f"agents/agent_{idx}.md"
        (config_dir / prompt_rel).write_text(
            f"Strategy prompt for {name} (agent_{idx}).",
            encoding="utf-8",
        )
        roster_items.append(
            f'  {{ "id": "agent_{idx}", "short_name": "{name}", "prompt_file": "{prompt_rel}" }}'
        )
    (config_dir / "roster.json").write_text(
        "[\n" + ",\n".join(roster_items) + "\n]\n",
        encoding="utf-8",
    )
    return config_dir


def test_database_initializes_wal_foreign_keys_and_tables(tmp_path: Path) -> None:
    db = ArenaDatabase(tmp_path / "state" / "arena.db")
    db.initialize()
    # Calling initialize twice is strictly idempotent
    db.initialize()

    with db.read_connection() as conn:
        journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }

    assert str(journal_mode).lower() == "wal"
    assert foreign_keys == 1
    assert {
        "users",
        "sessions",
        "agents",
        "agent_versions",
        "tournaments",
        "tournament_participants",
    }.issubset(tables)


def test_seed_house_agents_is_idempotent_and_loads_prompts(tmp_path: Path) -> None:
    config_dir = _create_sample_config_dir(tmp_path)
    db = ArenaDatabase(tmp_path / "arena.db")
    db.initialize()

    first_inserted = db.seed_house_agents(config_dir)
    second_inserted = db.seed_house_agents(config_dir)

    assert first_inserted == 6
    assert second_inserted == 0

    with db.read_connection() as conn:
        agents = conn.execute(
            "SELECT id, name, icon_id, tier, owner_user_id, status, current_version_id "
            "FROM agents ORDER BY id"
        ).fetchall()
        versions = conn.execute(
            "SELECT id, agent_id, version_number, strategy_prompt "
            "FROM agent_versions ORDER BY agent_id"
        ).fetchall()

    assert len(agents) == 6
    assert len(versions) == 6
    for agent, version in zip(agents, versions, strict=True):
        assert agent["tier"] == "system"
        assert agent["owner_user_id"] is None
        assert agent["status"] == "active"
        assert is_valid_icon_id(agent["icon_id"])
        assert agent["current_version_id"] == version["id"]
        assert version["version_number"] == 1
        assert agent["name"] in version["strategy_prompt"]


def test_case_insensitive_unique_constraints_enforced(tmp_path: Path) -> None:
    db = ArenaDatabase(tmp_path / "arena.db")
    db.initialize()

    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO users (id, username, password_hash, is_developer, created_at) "
            "VALUES ('u1', 'Alice', 'hash1', 0, '2026-12-10T00:00:00Z')"
        )
    with pytest.raises(sqlite3.IntegrityError), db.transaction() as conn:
        conn.execute(
            "INSERT INTO users (id, username, password_hash, is_developer, created_at) "
            "VALUES ('u2', 'alice', 'hash2', 0, '2026-12-10T00:00:00Z')"
        )

    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO agents (id, name, icon_id, tier, owner_user_id, status, "
            "current_version_id, created_ip, created_at, updated_at) "
            "VALUES ('a1', 'Viper', 'byte_viper', 'free', NULL, 'active', NULL, "
            "'127.0.0.1', '2026-12-10T00:00:00Z', '2026-12-10T00:00:00Z')"
        )
    with pytest.raises(sqlite3.IntegrityError), db.transaction() as conn:
        conn.execute(
            "INSERT INTO agents (id, name, icon_id, tier, owner_user_id, status, "
            "current_version_id, created_ip, created_at, updated_at) "
            "VALUES ('a2', 'VIPER', 'byte_viper', 'free', NULL, 'active', NULL, "
            "'127.0.0.1', '2026-12-10T00:00:00Z', '2026-12-10T00:00:00Z')"
        )


def test_seed_developer_account_is_idempotent(tmp_path: Path) -> None:
    db = ArenaDatabase(tmp_path / "arena.db")
    db.initialize()

    created_first = db.seed_developer_account("dev_admin", "hashed_pw_1")
    created_second = db.seed_developer_account("DEV_ADMIN", "hashed_pw_2")

    assert created_first is True
    assert created_second is False

    with db.read_connection() as conn:
        rows = conn.execute("SELECT username, password_hash, is_developer FROM users").fetchall()
    assert len(rows) == 1
    assert rows[0]["username"] == "dev_admin"
    assert rows[0]["password_hash"] == "hashed_pw_2"
    assert rows[0]["is_developer"] == 1
