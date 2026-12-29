"""TDD tests for ArenaScheduler concurrency lock, daily live cost fuse, and 429 auto-pause."""

import threading
from pathlib import Path

import pytest

from agentic_society.arena.config import ArenaConfig, ScoringMode
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import ConflictError, RateLimitError
from agentic_society.arena.runner import TournamentRunOutcome
from agentic_society.arena.scheduler import ArenaScheduler
from agentic_society.llm import MockLLMClient


def _make_scheduler(
    tmp_path: Path,
    *,
    scoring_mode: ScoringMode = "mock",
    max_live_matches_per_day: int = 2,
    scheduler_enabled: bool = True,
) -> tuple[ArenaDatabase, ArenaConfig, ArenaScheduler]:
    config_dir = tmp_path / "config"
    agents_dir = config_dir / "agents"
    agents_dir.mkdir(parents=True)
    (config_dir / "goal.md").write_text("Maximize your balance.", encoding="utf-8")
    roster_items = []
    for idx, name in enumerate(["Alice", "Bob", "Carol", "Dave", "Eve", "Frank"], start=1):
        rel = f"agents/agent_{idx}.md"
        (config_dir / rel).write_text(f"Strategy {name}", encoding="utf-8")
        roster_items.append(
            f'  {{ "id": "agent_{idx}", "short_name": "{name}", "prompt_file": "{rel}" }}'
        )
    (config_dir / "roster.json").write_text(
        "[\n" + ",\n".join(roster_items) + "\n]\n",
        encoding="utf-8",
    )

    cfg = ArenaConfig(
        base_dir=tmp_path,
        config_dir=config_dir,
        db_path=tmp_path / "state" / "arena.db",
        scoring_mode=scoring_mode,
        scheduler_enabled=scheduler_enabled,
        tournament_interval_minutes=30,
        max_live_matches_per_day=max_live_matches_per_day,
        agents_per_tournament=4,
        num_rounds=1,
        interactions_per_encounter=2,
        interaction_delay_sec=0.0,
    )
    db = ArenaDatabase(cfg.db_path)
    db.initialize()
    db.seed_house_agents(config_dir)
    scheduler = ArenaScheduler(db, cfg)
    return db, cfg, scheduler


def test_pause_resume_and_status_persistence(tmp_path: Path) -> None:
    db, cfg, scheduler = _make_scheduler(tmp_path)

    initial = scheduler.get_status()
    assert initial.enabled is True
    assert initial.paused is False
    assert initial.pause_reason is None
    assert initial.interval_minutes == 30

    paused = scheduler.pause("Maintenance window")
    assert paused.paused is True
    assert paused.pause_reason == "Maintenance window"

    # Re-instantiating scheduler reads persisted paused state from SQLite
    reloaded = ArenaScheduler(db, cfg).get_status()
    assert reloaded.paused is True
    assert reloaded.pause_reason == "Maintenance window"

    resumed = scheduler.resume()
    assert resumed.paused is False
    assert resumed.pause_reason is None


def test_spending_cap_429_auto_pauses_scheduler(tmp_path: Path) -> None:
    _, _, scheduler = _make_scheduler(tmp_path, scoring_mode="mock")

    def fake_spending_cap_runner(**_kwargs) -> TournamentRunOutcome:
        return TournamentRunOutcome(
            tournament_id="trn_cap",
            status="failed",
            seed=1,
            error_message="429 monthly spending cap exceeded",
            is_spending_cap=True,
        )

    outcome = scheduler.run_single_tournament_sync(
        runner_fn=fake_spending_cap_runner,
    )
    assert outcome.status == "failed"
    assert outcome.is_spending_cap is True

    status = scheduler.get_status()
    assert status.paused is True
    assert "spending cap" in (status.pause_reason or "").lower()


def test_daily_live_cost_fuse_blocks_when_exhausted(tmp_path: Path) -> None:
    _, _, scheduler = _make_scheduler(
        tmp_path,
        scoring_mode="live",
        max_live_matches_per_day=1,
    )

    # First live run succeeds (using injected MockLLMClient so $0 cost in test)
    first = scheduler.run_single_tournament_sync(llm_client=MockLLMClient(), seed=7)
    assert first.status == "completed"
    assert scheduler.get_status().live_matches_today == 1

    # Second live run same UTC day hits the daily cost fuse (429)
    with pytest.raises(RateLimitError, match="Daily live tournament limit"):
        scheduler.run_single_tournament_sync(llm_client=MockLLMClient(), seed=8)


def test_concurrent_execution_is_blocked_with_conflict(tmp_path: Path) -> None:
    _, _, scheduler = _make_scheduler(tmp_path, scoring_mode="mock")
    started = threading.Event()
    release = threading.Event()

    def slow_runner(**_kwargs) -> TournamentRunOutcome:
        started.set()
        release.wait(timeout=5.0)
        return TournamentRunOutcome(tournament_id="trn_slow", status="completed", seed=1)

    worker = threading.Thread(
        target=scheduler.run_single_tournament_sync,
        kwargs={"runner_fn": slow_runner},
    )
    worker.start()
    assert started.wait(timeout=2.0)

    try:
        with pytest.raises(ConflictError, match="already running"):
            scheduler.run_single_tournament_sync(runner_fn=slow_runner)
    finally:
        release.set()
        worker.join(timeout=5.0)


def test_scheduler_status_reports_live_running_progress_and_none_when_idle(
    tmp_path: Path,
) -> None:
    db, _, scheduler = _make_scheduler(tmp_path, scoring_mode="mock")
    assert scheduler.get_status().running_progress is None

    # Insert a running 4-agent, 1-round x 2-step tournament (6 encounters, 12 steps)
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO tournaments (
                id, mode, status, seed, doubler_agent_id, config_json, started_at
            )
            VALUES (
                'trn_live_prog', 'mock', 'running', 9, NULL,
                '{"num_rounds": 1, "interactions_per_encounter": 2}',
                '2026-12-30T00:00:00Z'
            )
            """
        )
        for idx in range(4):
            aid = f"agent_{idx + 1}"
            ver_id = conn.execute(
                "SELECT current_version_id FROM agents WHERE id = ?", (aid,)
            ).fetchone()[0]
            conn.execute(
                """
                INSERT INTO tournament_participants (
                    tournament_id, seat_index, agent_id, agent_version_id,
                    version_number, role, initial_balance
                )
                VALUES ('trn_live_prog', ?, ?, ?, 1, 'regular', '1000.00')
                """,
                (idx, aid, ver_id),
            )
        # 2 completed encounters + 1 active encounter
        encounters = [
            (1, 1, "agent_1", "agent_2", "2026-12-30T00:00:01Z", "2026-12-30T00:00:10Z"),
            (1, 2, "agent_3", "agent_4", "2026-12-30T00:00:11Z", "2026-12-30T00:00:20Z"),
            (1, 3, "agent_1", "agent_3", "2026-12-30T00:00:21Z", None),
        ]
        for rnd, enc, op, resp, st, done in encounters:
            conn.execute(
                """
                INSERT INTO tournament_encounters (
                    tournament_id, round_num, encounter_num,
                    opener_agent_id, responder_agent_id, started_at, completed_at
                )
                VALUES ('trn_live_prog', ?, ?, ?, ?, ?, ?)
                """,
                (rnd, enc, op, resp, st, done),
            )
        # 5 completed steps logged so far
        steps = [
            (1, 1, 1, "agent_1", "agent_2"),
            (1, 1, 2, "agent_2", "agent_1"),
            (1, 2, 1, "agent_3", "agent_4"),
            (1, 2, 2, "agent_4", "agent_3"),
            (1, 3, 1, "agent_1", "agent_3"),
        ]
        for rnd, enc, stp, spk, ctr in steps:
            conn.execute(
                """
                INSERT INTO tournament_steps (
                    tournament_id, round_num, encounter_num, step,
                    speaker_agent_id, counterparty_agent_id,
                    private_thought, public_message, transfer_status, created_at
                )
                VALUES (
                    'trn_live_prog', ?, ?, ?, ?, ?,
                    'thought', 'msg', 'none', '2026-12-30T00:00:25Z'
                )
                """,
                (rnd, enc, stp, spk, ctr),
            )

    scheduler._running_tournament_id = "trn_live_prog"
    try:
        status = scheduler.get_status()
        assert status.running_tournament_id == "trn_live_prog"
        assert status.running_progress is not None
        assert status.running_progress.completed_steps == 5
        assert status.running_progress.total_steps == 12
        assert status.running_progress.completed_encounters == 2
        assert status.running_progress.total_encounters == 6
        assert status.running_progress.started_at == "2026-12-30T00:00:00Z"
    finally:
        scheduler._running_tournament_id = None

    assert scheduler.get_status().running_progress is None
