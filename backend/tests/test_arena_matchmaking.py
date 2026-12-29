"""TDD tests for pluggable ParticipantSelector and anti-collusion matchmaking."""

import random
from pathlib import Path

import pytest

from agentic_society.arena.auth import AuthService
from agentic_society.arena.config import ArenaConfig
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import ConflictError
from agentic_society.arena.matchmaking import (
    CandidateAgent,
    ColdStartWeightedSelector,
    ParticipantSelector,
    UniformRandomSelector,
    build_participant_selector,
    load_active_candidates,
)
from agentic_society.arena.service import ArenaService


def _candidate(
    idx: int,
    *,
    tier: str = "free",
    owner_user_id: str | None = None,
    completed_version_matches: int = 0,
) -> CandidateAgent:
    return CandidateAgent(
        id=f"agt_{idx}",
        name=f"Agent {idx}",
        icon_id="neon_fox",
        tier=tier,  # type: ignore[arg-type]
        owner_user_id=owner_user_id,
        current_version_id=f"agt_{idx}_v1",
        version_number=1,
        strategy_prompt=f"Prompt {idx}",
        completed_version_matches=completed_version_matches,
    )


def test_uniform_random_selector_enforces_at_most_one_agent_per_owner() -> None:
    selector = UniformRandomSelector()
    assert isinstance(selector, ParticipantSelector)

    # User A has 3 registered agents, User B has 3 registered agents, plus 4 free/system agents.
    # Total distinct owner slots = 1 (A) + 1 (B) + 4 (free/system) = 6 -> every match MUST have
    # at most 1 from A and at most 1 from B!
    pool = [
        _candidate(1, tier="registered", owner_user_id="usr_a"),
        _candidate(2, tier="registered", owner_user_id="usr_a"),
        _candidate(3, tier="registered", owner_user_id="usr_a"),
        _candidate(4, tier="registered", owner_user_id="usr_b"),
        _candidate(5, tier="registered", owner_user_id="usr_b"),
        _candidate(6, tier="registered", owner_user_id="usr_b"),
        _candidate(7, tier="free", owner_user_id=None),
        _candidate(8, tier="free", owner_user_id=None),
        _candidate(9, tier="system", owner_user_id=None),
        _candidate(10, tier="system", owner_user_id=None),
    ]

    for seed in range(25):
        chosen = selector.select_participants(pool, count=6, rng=random.Random(seed))
        assert len(chosen) == 6
        assert len({c.id for c in chosen}) == 6
        owners = [c.owner_user_id for c in chosen if c.owner_user_id is not None]
        assert len(owners) == len(set(owners))


def test_selector_raises_conflict_when_distinct_owner_capacity_is_insufficient() -> None:
    selector = UniformRandomSelector()
    # 7 total agents, but 3 belong to usr_a and 3 belong to usr_b + 1 free -> only 3 eligible slots!
    pool = [
        _candidate(1, tier="registered", owner_user_id="usr_a"),
        _candidate(2, tier="registered", owner_user_id="usr_a"),
        _candidate(3, tier="registered", owner_user_id="usr_a"),
        _candidate(4, tier="registered", owner_user_id="usr_b"),
        _candidate(5, tier="registered", owner_user_id="usr_b"),
        _candidate(6, tier="registered", owner_user_id="usr_b"),
        _candidate(7, tier="free", owner_user_id=None),
    ]
    with pytest.raises(ConflictError, match="eligible"):
        selector.select_participants(pool, count=6, rng=random.Random(1))


def test_load_active_candidates_snapshots_current_version_and_excludes_retired(
    tmp_path: Path,
) -> None:
    cfg = ArenaConfig(
        base_dir=tmp_path,
        config_dir=tmp_path / "config",
        db_path=tmp_path / "arena.db",
    )
    db = ArenaDatabase(cfg.db_path)
    db.initialize()
    auth = AuthService(db)
    service = ArenaService(db, cfg)

    owner, _ = auth.register("neo_owner", "password-1234")
    active = service.create_agent(
        name="Active One", icon_id="neon_fox", strategy_prompt="v1 prompt", actor=owner
    )
    service.create_agent_version(active.id, strategy_prompt="v2 prompt", actor=owner)
    retired = service.create_agent(
        name="Retired One", icon_id="byte_viper", strategy_prompt="old", actor=owner
    )
    service.update_agent_status(retired.id, status="retired", actor=owner)

    candidates = load_active_candidates(db)
    assert len(candidates) == 1
    assert candidates[0].id == active.id
    assert candidates[0].version_number == 2
    assert candidates[0].current_version_id == f"{active.id}_v2"
    assert candidates[0].strategy_prompt == "v2 prompt"
    assert candidates[0].owner_user_id == owner.id
    assert candidates[0].completed_version_matches == 0


def test_cold_start_selector_prioritizes_newcomers_and_preserves_anti_collusion() -> None:
    selector = build_participant_selector("cold_start")
    assert isinstance(selector, ColdStartWeightedSelector)
    assert isinstance(selector, ParticipantSelector)
    assert isinstance(build_participant_selector("uniform"), UniformRandomSelector)

    # 12 veterans (10 matches each) + 2 newcomers (0 matches each), plus 1 owner with 3 newcomers
    pool = [
        *[_candidate(i, completed_version_matches=10) for i in range(1, 13)],
        _candidate(13, completed_version_matches=0),
        _candidate(14, completed_version_matches=0),
        _candidate(15, tier="registered", owner_user_id="usr_spam", completed_version_matches=0),
        _candidate(16, tier="registered", owner_user_id="usr_spam", completed_version_matches=0),
        _candidate(17, tier="registered", owner_user_id="usr_spam", completed_version_matches=0),
    ]

    newcomer_13_hits = 0
    veteran_1_hits = 0
    trials = 100
    for seed in range(trials):
        chosen = selector.select_participants(pool, count=6, rng=random.Random(seed))
        assert len(chosen) == 6
        assert len({c.id for c in chosen}) == 6
        owners = [c.owner_user_id for c in chosen if c.owner_user_id is not None]
        assert len(owners) == len(set(owners))  # Strictly <= 1 agent from usr_spam!
        ids = {c.id for c in chosen}
        if "agt_13" in ids:
            newcomer_13_hits += 1
        if "agt_1" in ids:
            veteran_1_hits += 1

    # 0-match newcomer should be drafted overwhelmingly more often than 10-match veteran
    assert newcomer_13_hits > 85
    assert veteran_1_hits < 50


def test_load_active_candidates_counts_only_completed_matches_in_active_mode(
    tmp_path: Path,
) -> None:
    cfg = ArenaConfig(
        base_dir=tmp_path,
        config_dir=tmp_path / "config",
        db_path=tmp_path / "arena.db",
    )
    db = ArenaDatabase(cfg.db_path)
    db.initialize()
    auth = AuthService(db)
    service = ArenaService(db, cfg)

    owner, _ = auth.register("match_counter", "password-1234")
    agt = service.create_agent(
        name="Counter Agent", icon_id="neon_fox", strategy_prompt="v1", actor=owner
    )
    v1_id = f"{agt.id}_v1"

    with db.transaction() as conn:
        # 1 completed live, 1 failed live, 1 completed mock
        for tid, mode, status in [
            ("t_live_ok", "live", "completed"),
            ("t_live_fail", "live", "failed"),
            ("t_mock_ok", "mock", "completed"),
        ]:
            conn.execute(
                """
                INSERT INTO tournaments (
                    id, mode, status, seed, doubler_agent_id, config_json, started_at, completed_at
                )
                VALUES (?, ?, ?, 1, NULL, '{}', '2026-12-17T00:00:00Z', '2026-12-17T00:05:00Z')
                """,
                (tid, mode, status),
            )
            conn.execute(
                """
                INSERT INTO tournament_participants (
                    tournament_id, seat_index, agent_id, agent_version_id,
                    version_number, role, initial_balance, final_balance, final_rank, eliminated
                )
                VALUES (?, 0, ?, ?, 1, 'regular', '1000.00', '1000.00', 1, 0)
                """,
                (tid, agt.id, v1_id),
            )

    live_candidates = load_active_candidates(db, scoring_mode="live")
    assert live_candidates[0].completed_version_matches == 1

    mock_candidates = load_active_candidates(db, scoring_mode="mock")
    assert mock_candidates[0].completed_version_matches == 1

    # Updating to v2 resets completed_version_matches to 0 so edited strategy gets cold-start boost!
    service.create_agent_version(agt.id, strategy_prompt="v2 improved", actor=owner)
    v2_candidates = load_active_candidates(db, scoring_mode="live")
    assert v2_candidates[0].version_number == 2
    assert v2_candidates[0].completed_version_matches == 0
