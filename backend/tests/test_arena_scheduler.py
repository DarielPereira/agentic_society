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
