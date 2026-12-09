import random
from collections import Counter

import pytest

from agentic_society.models import AgentRole
from agentic_society.scheduler import (
    ScheduledEncounter,
    assign_roles,
    generate_round_robin_schedule,
)


class TestRoundRobinScheduler:
    @pytest.mark.parametrize("num_agents", range(2, 11))
    def test_round_robin_completeness_balanced_waves_and_opener_fairness(
        self, num_agents: int
    ) -> None:
        agents = [f"agent_{i}" for i in range(1, num_agents + 1)]
        schedule = generate_round_robin_schedule(agents, num_rounds=2)

        expected_per_round = num_agents * (num_agents - 1) // 2
        assert len(schedule) == 2 * expected_per_round

        round_1 = [enc for enc in schedule if enc.round_num == 1]
        round_2 = [enc for enc in schedule if enc.round_num == 2]
        assert len(round_1) == expected_per_round
        assert len(round_2) == expected_per_round

        assert [enc.encounter_num for enc in round_1] == list(range(1, expected_per_round + 1))
        assert [enc.encounter_num for enc in round_2] == list(range(1, expected_per_round + 1))

        # Every unordered pair meets exactly once per round, no self-matches
        expected_pairs = {
            frozenset((agents[i], agents[j]))
            for i in range(num_agents)
            for j in range(i + 1, num_agents)
        }
        r1_pairs = [frozenset((enc.opener, enc.responder)) for enc in round_1]
        r2_pairs = [frozenset((enc.opener, enc.responder)) for enc in round_2]
        assert len(set(r1_pairs)) == expected_per_round
        assert set(r1_pairs) == expected_pairs
        assert set(r2_pairs) == expected_pairs
        assert all(enc.opener != enc.responder for enc in schedule)

        # Balanced wave pacing: every contiguous wave slice has disjoint participants
        wave_size = num_agents // 2
        num_waves = num_agents - 1 if num_agents % 2 == 0 else num_agents
        bye_counts: Counter[str] = Counter()
        for w in range(num_waves):
            wave = round_1[w * wave_size : (w + 1) * wave_size]
            participants = [aid for enc in wave for aid in (enc.opener, enc.responder)]
            assert len(participants) == len(set(participants)) == 2 * wave_size
            if num_agents % 2 == 1:
                absent = set(agents) - set(participants)
                assert len(absent) == 1
                bye_counts[next(iter(absent))] += 1
        if num_agents % 2 == 1:
            assert bye_counts == Counter({aid: 1 for aid in agents})

        # Optimal opener balance within Round 1 (within ±1 of half for even N, exact half for odd N)
        r1_openers = Counter(enc.opener for enc in round_1)
        if num_agents % 2 == 1:
            for aid in agents:
                assert r1_openers[aid] == (num_agents - 1) // 2
        else:
            for aid in agents:
                assert r1_openers[aid] in ((num_agents - 2) // 2, num_agents // 2)

        # Round 2 flips every pair's opening speaker from Round 1
        r1_ordered = [(enc.opener, enc.responder) for enc in round_1]
        r2_ordered = [(enc.opener, enc.responder) for enc in round_2]
        assert r2_ordered == [(resp, opener) for opener, resp in r1_ordered]

        # Across 2 rounds, every agent opens exactly (N - 1) times
        total_openers = Counter(enc.opener for enc in schedule)
        assert total_openers == Counter({aid: num_agents - 1 for aid in agents})

    def test_three_rounds_alternates_openers_correctly(self) -> None:
        agents = ["agent_1", "agent_2"]
        schedule = generate_round_robin_schedule(agents, num_rounds=3)
        assert [(e.round_num, e.encounter_num, e.opener, e.responder) for e in schedule] == [
            (1, 1, "agent_1", "agent_2"),
            (2, 1, "agent_2", "agent_1"),
            (3, 1, "agent_1", "agent_2"),
        ]

    def test_seed_reproducibility_and_global_rng_isolation(self) -> None:
        agents = [f"agent_{i}" for i in range(1, 7)]
        random.seed(999)
        expected_next = random.random()

        random.seed(999)
        s1 = generate_round_robin_schedule(agents, num_rounds=2, seed=42)
        s2 = generate_round_robin_schedule(agents, num_rounds=2, seed=42)
        s3 = generate_round_robin_schedule(agents, num_rounds=2, seed=7)
        after_next = random.random()

        assert s1 == s2
        assert s1 != s3
        assert after_next == expected_next

    def test_speaker_and_counterparty_alternation(self) -> None:
        enc = ScheduledEncounter(
            round_num=1,
            encounter_num=2,
            opener="agent_1",
            responder="agent_4",
        )
        assert enc.speaker_and_counterparty(1) == ("agent_1", "agent_4")
        assert enc.speaker_and_counterparty(2) == ("agent_4", "agent_1")
        assert enc.speaker_and_counterparty(3) == ("agent_1", "agent_4")
        assert enc.speaker_and_counterparty(4) == ("agent_4", "agent_1")

        with pytest.raises(ValueError, match="step"):
            enc.speaker_and_counterparty(0)

    @pytest.mark.parametrize(
        ("agents", "num_rounds"),
        [
            (["agent_1"], 1),
            ([f"agent_{i}" for i in range(1, 12)], 1),
            (["agent_1", "agent_1"], 1),
            (["../bad", "agent_2"], 1),
            (["agent_1", "agent_2"], 0),
            (["agent_1", "agent_2"], -1),
        ],
    )
    def test_invalid_schedule_inputs_rejected(
        self,
        agents: list[str],
        num_rounds: int,
    ) -> None:
        with pytest.raises(ValueError):
            generate_round_robin_schedule(agents, num_rounds=num_rounds)


class TestAssignRoles:
    @pytest.mark.parametrize("num_doublers", [0, 1, 2, 6])
    def test_assign_roles_exact_counts_and_roster_order(self, num_doublers: int) -> None:
        agents = [f"agent_{i}" for i in range(1, 7)]
        roles = assign_roles(agents, num_doublers=num_doublers, seed=123)

        assert list(roles.keys()) == agents
        assert sum(1 for r in roles.values() if r == AgentRole.DOUBLER) == num_doublers
        assert sum(1 for r in roles.values() if r == AgentRole.REGULAR) == 6 - num_doublers

    def test_assign_roles_deterministic_with_seed_and_isolated_from_global_rng(self) -> None:
        agents = [f"agent_{i}" for i in range(1, 7)]
        random.seed(555)
        expected_next = random.random()

        random.seed(555)
        r1 = assign_roles(agents, num_doublers=1, seed=42)
        r2 = assign_roles(agents, num_doublers=1, seed=42)
        after_next = random.random()

        assert r1 == r2
        assert after_next == expected_next

        # Different seeds across a small range should not always pick the same agent
        picked = {
            next(
                aid
                for aid, role in assign_roles(agents, num_doublers=1, seed=s).items()
                if role == AgentRole.DOUBLER
            )
            for s in range(20)
        }
        assert len(picked) > 1

    @pytest.mark.parametrize(
        ("agents", "num_doublers"),
        [
            (["agent_1"], 1),
            ([f"agent_{i}" for i in range(1, 12)], 1),
            (["agent_1", "agent_1"], 1),
            (["agent_1", "agent_2"], -1),
            (["agent_1", "agent_2"], 3),
        ],
    )
    def test_assign_roles_rejects_invalid_inputs(
        self,
        agents: list[str],
        num_doublers: int,
    ) -> None:
        with pytest.raises(ValueError):
            assign_roles(agents, num_doublers=num_doublers, seed=1)

    def test_assign_roles_uncertain_doubler_uniform_one_over_n_plus_one(self) -> None:
        agents = [f"agent_{i}" for i in range(1, 7)]
        outcomes: Counter[str | None] = Counter()
        for seed in range(700):
            roles = assign_roles(agents, num_doublers=1, seed=seed, uncertain_doubler=True)
            doublers = [aid for aid, role in roles.items() if role == AgentRole.DOUBLER]
            assert len(doublers) in (0, 1)
            outcomes[doublers[0] if doublers else None] += 1

        # All 7 slots (None + 6 agents) should appear with roughly ~100/700 frequency
        assert None in outcomes
        for aid in agents:
            assert aid in outcomes
        for slot, count in outcomes.items():
            assert 65 <= count <= 145, f"Unexpected frequency for {slot}: {count}/700"

        # num_doublers=0 with uncertain_doubler=True still produces 0 Doublers
        zero_roles = assign_roles(agents, num_doublers=0, seed=1, uncertain_doubler=True)
        assert all(r == AgentRole.REGULAR for r in zero_roles.values())

        # num_doublers > 1 with uncertain_doubler=True rejected cleanly
        with pytest.raises(ValueError, match="uncertain_doubler"):
            assign_roles(agents, num_doublers=2, seed=1, uncertain_doubler=True)
