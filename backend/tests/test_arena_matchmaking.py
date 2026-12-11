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
    ParticipantSelector,
    UniformRandomSelector,
    load_active_candidates,
)
from agentic_society.arena.service import ArenaService


def _candidate(
    idx: int,
    *,
    tier: str = "free",
    owner_user_id: str | None = None,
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
