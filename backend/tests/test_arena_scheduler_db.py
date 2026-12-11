"""TDD tests for Spec 013 config extensions, replay/scheduler DB tables, and crash recovery."""

from pathlib import Path

from agentic_society.arena.config import load_arena_config
from agentic_society.arena.db import ArenaDatabase
from agentic_society.llm import is_spending_cap_error


def test_arena_config_loads_scheduler_and_llm_settings(tmp_path: Path) -> None:
    cfg = load_arena_config(
        base_dir=tmp_path,
        environ={
            "ARENA_SCHEDULER_ENABLED": "false",
            "ARENA_TOURNAMENT_INTERVAL_MINUTES": "15",
            "ARENA_MAX_LIVE_MATCHES_PER_DAY": "8",
            "GEMINI_API_KEY": "test-key",
            "GEMINI_MODEL": "gemini-3.5-flash-lite",
            "INTERACTION_DELAY_SEC": "1.5",
        },
    )
    assert cfg.scheduler_enabled is False
    assert cfg.tournament_interval_minutes == 15
    assert cfg.max_live_matches_per_day == 8
    assert cfg.gemini_api_key == "test-key"
    assert cfg.gemini_model == "gemini-3.5-flash-lite"
    assert cfg.interaction_delay_sec == 1.5


def test_replay_and_scheduler_tables_and_stale_recovery(tmp_path: Path) -> None:
    db = ArenaDatabase(tmp_path / "arena.db")
    db.initialize()
    db.initialize()

    with db.read_connection() as conn:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
    assert {
        "tournament_encounters",
        "tournament_steps",
        "tournament_belief_snapshots",
        "scheduler_state",
    }.issubset(tables)

    # Insert one stale running tournament and one completed tournament
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO tournaments (
                id, mode, status, seed, doubler_agent_id, config_json,
                started_at, completed_at, error_message
            )
            VALUES
                ('trn_stale', 'mock', 'running', 1, NULL, '{}',
                 '2026-12-10T00:00:00Z', NULL, NULL),
                ('trn_done', 'mock', 'completed', 2, NULL, '{}',
                 '2026-12-10T01:00:00Z', '2026-12-10T01:05:00Z', NULL)
            """
        )

    recovered = db.recover_stale_running_tournaments()
    assert recovered == 1

    with db.read_connection() as conn:
        rows = {
            row["id"]: dict(row)
            for row in conn.execute(
                "SELECT id, status, completed_at, error_message FROM tournaments"
            ).fetchall()
        }
    assert rows["trn_stale"]["status"] == "failed"
    assert rows["trn_stale"]["completed_at"] is not None
    assert "restarted" in (rows["trn_stale"]["error_message"] or "").lower()
    assert rows["trn_done"]["status"] == "completed"


def test_is_spending_cap_error_helper_detects_billing_429() -> None:
    assert is_spending_cap_error(
        RuntimeError("429: temporarily rate-limited to prevent exceeding its monthly spending cap")
    )
    assert not is_spending_cap_error(RuntimeError("429: temporary per-minute burst limit"))
