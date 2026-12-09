"""Deterministic round-robin encounter scheduling and seeded role assignment."""

import random
from collections.abc import Sequence
from dataclasses import dataclass

from agentic_society.models import MAX_AGENTS, MIN_AGENTS, AgentRole, parse_agent_id


def _validate_agent_ids(agent_ids: Sequence[str]) -> list[str]:
    if not (MIN_AGENTS <= len(agent_ids) <= MAX_AGENTS):
        raise ValueError(
            f"Roster must contain between {MIN_AGENTS} and {MAX_AGENTS} agents, "
            f"got {len(agent_ids)}."
        )

    validated: list[str] = []
    seen: set[str] = set()
    for raw_id in agent_ids:
        aid = parse_agent_id(raw_id)
        if aid in seen:
            raise ValueError(f"Duplicate agent ID: {aid!r}.")
        seen.add(aid)
        validated.append(aid)
    return validated


@dataclass(frozen=True)
class ScheduledEncounter:
    """Single 1-on-1 encounter scheduled within a tournament round."""

    round_num: int
    encounter_num: int
    opener: str
    responder: str

    def __post_init__(self) -> None:
        if self.round_num < 1:
            raise ValueError("round_num must be >= 1.")
        if self.encounter_num < 1:
            raise ValueError("encounter_num must be >= 1.")
        if self.opener == self.responder:
            raise ValueError("opener and responder must be distinct agents.")

    def speaker_and_counterparty(self, step: int) -> tuple[str, str]:
        """Return `(active_speaker, counterparty)` for a 1-based interaction `step`."""
        if step < 1:
            raise ValueError("step must be >= 1.")
        if step % 2 == 1:
            return self.opener, self.responder
        return self.responder, self.opener


def generate_round_robin_schedule(
    agent_ids: Sequence[str],
    *,
    num_rounds: int,
    seed: int | None = None,
) -> list[ScheduledEncounter]:
    """Generate a balanced circle/Berger round-robin encounter schedule across `num_rounds`.

    Every unordered pair meets once per round (`N * (N - 1) // 2` encounters/round),
    grouped into disjoint pairing waves (with rotating byes for odd `N`) and alternating
    opening speakers across rounds.
    """
    if num_rounds < 1:
        raise ValueError("num_rounds must be >= 1.")

    seats = _validate_agent_ids(agent_ids)
    if seed is not None:
        random.Random(seed).shuffle(seats)

    ring: list[str | None] = [None, *seats] if len(seats) % 2 == 1 else list(seats)
    ring_size = len(ring)
    num_waves = ring_size - 1

    canonical_pairs: list[tuple[str, str]] = []
    for wave in range(num_waves):
        for slot in range(ring_size // 2):
            left = ring[slot]
            right = ring[ring_size - 1 - slot]
            if left is None or right is None:
                continue
            if slot == 0 and wave % 2 == 1:
                canonical_pairs.append((right, left))
            else:
                canonical_pairs.append((left, right))
        ring = [ring[0], ring[-1], *ring[1:-1]]

    schedule: list[ScheduledEncounter] = []
    for round_num in range(1, num_rounds + 1):
        flip = round_num % 2 == 0
        for encounter_num, (first, second) in enumerate(canonical_pairs, start=1):
            opener, responder = (second, first) if flip else (first, second)
            schedule.append(
                ScheduledEncounter(
                    round_num=round_num,
                    encounter_num=encounter_num,
                    opener=opener,
                    responder=responder,
                )
            )
    return schedule


def assign_roles(
    agent_ids: Sequence[str],
    *,
    num_doublers: int = 1,
    seed: int | None = None,
    uncertain_doubler: bool = False,
) -> dict[str, AgentRole]:
    """Deterministically assign hidden roles (`regular` / `doubler`) using an isolated RNG.

    When `uncertain_doubler=True` and `num_doublers == 1`, selects uniformly from
    `[*agent_ids, None]` so "no Doubler" has the exact same `1/(N+1)` probability
    as each individual agent.
    """
    validated = _validate_agent_ids(agent_ids)
    if num_doublers < 0 or num_doublers > len(validated):
        raise ValueError(
            f"num_doublers must be between 0 and {len(validated)} inclusive, got {num_doublers}."
        )
    if uncertain_doubler and num_doublers > 1:
        raise ValueError("uncertain_doubler=True is only supported when num_doublers is 0 or 1.")

    rng = random.Random(seed)
    if uncertain_doubler:
        if num_doublers == 1:
            picked = rng.choice([*validated, None])
            doublers = {picked} if picked is not None else set()
        else:
            doublers = set()
    else:
        doublers = set(rng.sample(validated, k=num_doublers))

    return {aid: (AgentRole.DOUBLER if aid in doublers else AgentRole.REGULAR) for aid in validated}
