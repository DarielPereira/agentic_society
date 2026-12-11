"""Pluggable arena participant selector with anti-collusion owner constraints."""

import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import ConflictError
from agentic_society.arena.models import AgentTier


@dataclass(frozen=True)
class CandidateAgent:
    """Immutable active-agent snapshot eligible for tournament matchmaking."""

    id: str
    name: str
    icon_id: str
    tier: AgentTier
    owner_user_id: str | None
    current_version_id: str
    version_number: int
    strategy_prompt: str


@runtime_checkable
class ParticipantSelector(Protocol):
    """Pluggable matchmaking interface (uniform random now; weighted/biased later)."""

    def select_participants(
        self,
        candidates: Sequence[CandidateAgent],
        *,
        count: int = 6,
        rng: random.Random | None = None,
    ) -> list[CandidateAgent]: ...


def count_eligible_slots(candidates: Sequence[CandidateAgent]) -> int:
    """Count maximum selectable agents respecting <= 1 per registered owner."""
    distinct_owners: set[str] = set()
    unowned = 0
    seen_ids: set[str] = set()
    for candidate in candidates:
        if candidate.id in seen_ids:
            continue
        seen_ids.add(candidate.id)
        if candidate.owner_user_id is None:
            unowned += 1
        else:
            distinct_owners.add(candidate.owner_user_id)
    return unowned + len(distinct_owners)


class UniformRandomSelector:
    """Uniform random participant selector enforcing distinct agents and <= 1 per owner."""

    def select_participants(
        self,
        candidates: Sequence[CandidateAgent],
        *,
        count: int = 6,
        rng: random.Random | None = None,
    ) -> list[CandidateAgent]:
        if count < 2:
            raise ValueError(f"Tournament participant count must be >= 2, got {count}.")

        eligible_slots = count_eligible_slots(candidates)
        if eligible_slots < count:
            raise ConflictError(
                f"Not enough eligible active agents for a {count}-agent tournament "
                f"(only {eligible_slots} distinct-owner slots available)."
            )

        shuffled = list(candidates)
        generator = rng if rng is not None else random.Random()
        generator.shuffle(shuffled)

        selected: list[CandidateAgent] = []
        seen_ids: set[str] = set()
        seen_owners: set[str] = set()

        for candidate in shuffled:
            if candidate.id in seen_ids:
                continue
            if candidate.owner_user_id is not None and candidate.owner_user_id in seen_owners:
                continue
            seen_ids.add(candidate.id)
            if candidate.owner_user_id is not None:
                seen_owners.add(candidate.owner_user_id)
            selected.append(candidate)
            if len(selected) == count:
                break

        return selected


def load_active_candidates(db: ArenaDatabase) -> list[CandidateAgent]:
    """Load all active agents with their current immutable prompt version snapshot."""
    with db.read_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                a.id,
                a.name,
                a.icon_id,
                a.tier,
                a.owner_user_id,
                v.id AS current_version_id,
                v.version_number,
                v.strategy_prompt
            FROM agents a
            JOIN agent_versions v ON v.id = a.current_version_id
            WHERE a.status = 'active'
            ORDER BY a.id ASC
            """
        ).fetchall()

    return [
        CandidateAgent(
            id=row["id"],
            name=row["name"],
            icon_id=row["icon_id"],
            tier=row["tier"],
            owner_user_id=row["owner_user_id"],
            current_version_id=row["current_version_id"],
            version_number=int(row["version_number"]),
            strategy_prompt=row["strategy_prompt"],
        )
        for row in rows
    ]
