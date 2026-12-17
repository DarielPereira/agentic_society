"""Pluggable arena participant selector with anti-collusion owner constraints."""

import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from agentic_society.arena.config import MatchmakingStrategy, ScoringMode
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
    completed_version_matches: int = 0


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


class ColdStartWeightedSelector:
    """Weighted selector prioritizing low-match-count versions while enforcing <= 1 per owner."""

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

        # Deduplicate by agent ID preserving order
        remaining: list[CandidateAgent] = []
        seen_ids: set[str] = set()
        for cand in candidates:
            if cand.id not in seen_ids:
                seen_ids.add(cand.id)
                remaining.append(cand)

        generator = rng if rng is not None else random.Random()
        selected: list[CandidateAgent] = []

        while len(selected) < count:
            weights = [
                1.0 / ((1.0 + max(0, cand.completed_version_matches)) ** 2) for cand in remaining
            ]
            total_weight = sum(weights)
            roll = generator.random() * total_weight
            cumulative = 0.0
            chosen_idx = len(remaining) - 1
            for idx, weight in enumerate(weights):
                cumulative += weight
                if roll <= cumulative:
                    chosen_idx = idx
                    break

            chosen = remaining[chosen_idx]
            selected.append(chosen)
            if chosen.owner_user_id is not None:
                remaining = [
                    cand for cand in remaining if cand.owner_user_id != chosen.owner_user_id
                ]
            else:
                remaining.pop(chosen_idx)

        return selected


def build_participant_selector(strategy: MatchmakingStrategy) -> ParticipantSelector:
    """Instantiate the configured arena participant selector."""
    if strategy == "uniform":
        return UniformRandomSelector()
    return ColdStartWeightedSelector()


def load_active_candidates(
    db: ArenaDatabase,
    *,
    scoring_mode: ScoringMode | None = None,
) -> list[CandidateAgent]:
    """Load all active agents with their current version and completed match count."""
    mode_clause = "AND t.mode = ?" if scoring_mode is not None else ""
    params: tuple[object, ...] = (scoring_mode,) if scoring_mode is not None else ()
    with db.read_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT
                a.id,
                a.name,
                a.icon_id,
                a.tier,
                a.owner_user_id,
                v.id AS current_version_id,
                v.version_number,
                v.strategy_prompt,
                COUNT(t.id) AS completed_version_matches
            FROM agents a
            JOIN agent_versions v ON v.id = a.current_version_id
            LEFT JOIN tournament_participants tp ON tp.agent_version_id = v.id
            LEFT JOIN tournaments t
                ON t.id = tp.tournament_id
                AND t.status = 'completed'
                {mode_clause}
            WHERE a.status = 'active'
            GROUP BY
                a.id, a.name, a.icon_id, a.tier, a.owner_user_id,
                v.id, v.version_number, v.strategy_prompt
            ORDER BY a.id ASC
            """,
            params,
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
            completed_version_matches=int(row["completed_version_matches"]),
        )
        for row in rows
    ]
