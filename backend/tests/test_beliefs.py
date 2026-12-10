import json
from decimal import Decimal

import pytest
from pydantic import ValidationError

from agentic_society.beliefs import (
    AgentBeliefGraph,
    AttributedClaim,
    BeliefGraphPatch,
    BeliefLimits,
    ClaimKind,
    ClaimStance,
    ClaimStanceUpdate,
    NewClaimInput,
    OpponentBelief,
    OpponentBeliefUpdate,
    SuspectedRole,
    TrustLevel,
    VerifiedCounterpartyStats,
    belief_limits_for_roster,
    initialize_belief_graph,
    refresh_verified_layer,
)
from agentic_society.models import (
    AccountBalance,
    AgentRole,
    BankState,
    TransferRecord,
)


def test_belief_graph_models_validate_and_roundtrip_json() -> None:
    stats = VerifiedCounterpartyStats(
        encounters_met=2,
        sent_count=2,
        total_sent=Decimal("100.00"),
        received_count=1,
        total_received=Decimal("47.50"),
        net_flow=Decimal("-52.50"),
        last_round_met=2,
    )
    dumped = json.loads(stats.model_dump_json())
    assert dumped["total_sent"] == "100.00"
    assert dumped["total_received"] == "47.50"
    assert dumped["net_flow"] == "-52.50"
    assert VerifiedCounterpartyStats.model_validate_json(stats.model_dump_json()) == stats

    # Mismatched net_flow rejected
    with pytest.raises(ValidationError, match="net_flow"):
        VerifiedCounterpartyStats(
            encounters_met=1,
            sent_count=1,
            total_sent=Decimal("50.00"),
            received_count=0,
            total_received=Decimal("0.00"),
            net_flow=Decimal("0.00"),
            last_round_met=1,
        )

    # Extra fields forbidden
    with pytest.raises(ValidationError):
        OpponentBelief(trust=TrustLevel.HIGH, suspected_role=SuspectedRole.REGULAR, extra_key=1)  # type: ignore[call-arg]

    # Claim accepts valid AgentId or literal "tournament" as subject, rejects invalid IDs
    c1 = AttributedClaim(
        claim_id=1,
        source="agent_3",
        subject="agent_5",
        kind=ClaimKind.CLAIMED_DOUBLER,
        summary="Eve told Carol she is the Doubler.",
        round=1,
        stance=ClaimStance.UNVERIFIED,
    )
    c2 = AttributedClaim(
        claim_id=2,
        source="agent_3",
        subject="tournament",
        kind=ClaimKind.OTHER,
        summary="Carol suspects no Doubler exists this match.",
        round=2,
        stance=ClaimStance.BELIEVED,
    )
    with pytest.raises(ValidationError):
        AttributedClaim(
            claim_id=3,
            source="agent_3",
            subject="INVALID SUBJECT!",
            kind=ClaimKind.OTHER,
            summary="Bad subject.",
            round=1,
            stance=ClaimStance.UNVERIFIED,
        )

    graph = AgentBeliefGraph(
        agent_id="agent_1",
        verified={"agent_2": stats},
        beliefs={
            "agent_2": OpponentBelief(
                trust=TrustLevel.MEDIUM,
                suspected_role=SuspectedRole.POSSIBLE_DOUBLER,
                note="Returned extra on test probe.",
            )
        },
        claims=[c1, c2],
        strategic_plan="Scale up with Bob in Round 2.",
        next_claim_id=3,
    )
    assert AgentBeliefGraph.model_validate_json(graph.model_dump_json()) == graph

    # BeliefGraphPatch validates structured delta updates cleanly
    patch = BeliefGraphPatch(
        belief_updates=[
            OpponentBeliefUpdate(
                agent_id="agent_2",
                trust=TrustLevel.HIGH,
                suspected_role=SuspectedRole.LIKELY_DOUBLER,
                note="Confirmed high payout.",
            )
        ],
        new_claims=[
            NewClaimInput(
                source="agent_2",
                subject="agent_2",
                kind=ClaimKind.CLAIMED_DOUBLER,
                summary="Bob claimed to hold the Doubler role.",
                stance=ClaimStance.BELIEVED,
            )
        ],
        claim_stance_updates=[ClaimStanceUpdate(claim_id=1, stance=ClaimStance.DOUBTED)],
        strategic_plan="Funnel initial funds through Bob.",
    )
    assert len(patch.belief_updates) == 1
    assert len(patch.new_claims) == 1
    assert len(patch.claim_stance_updates) == 1


def test_belief_limits_scale_linearly_with_roster_size() -> None:
    lim2 = belief_limits_for_roster(2)
    lim6 = belief_limits_for_roster(6)
    lim10 = belief_limits_for_roster(10)

    assert isinstance(lim6, BeliefLimits)
    assert lim2.max_claims == 8
    assert lim6.max_claims == 14
    assert lim10.max_claims == 22
    assert lim6.max_note_words == 25
    assert lim6.max_claim_words == 20
    assert lim2.max_plan_words == 75
    assert lim6.max_plan_words == 135
    assert lim10.max_plan_words == 195
    assert lim6.max_plan_chars == lim6.max_plan_words * 8 + 100

    with pytest.raises(ValueError):
        belief_limits_for_roster(1)
    with pytest.raises(ValueError):
        belief_limits_for_roster(11)


def test_initialize_belief_graph_excludes_self_and_validates_membership() -> None:
    roster = ["agent_1", "agent_2", "agent_3"]
    graph = initialize_belief_graph("agent_1", roster)

    assert graph.agent_id == "agent_1"
    assert set(graph.verified.keys()) == {"agent_2", "agent_3"}
    assert set(graph.beliefs.keys()) == {"agent_2", "agent_3"}
    assert "agent_1" not in graph.verified
    assert "agent_1" not in graph.beliefs
    for aid in ("agent_2", "agent_3"):
        assert graph.verified[aid].encounters_met == 0
        assert graph.verified[aid].net_flow == Decimal("0.00")
        assert graph.verified[aid].last_round_met is None
        assert graph.beliefs[aid].trust == TrustLevel.UNKNOWN
        assert graph.beliefs[aid].suspected_role == SuspectedRole.UNKNOWN
        assert graph.beliefs[aid].note == ""
    assert graph.claims == []
    assert graph.strategic_plan == ""
    assert graph.next_claim_id == 1

    with pytest.raises(ValueError, match="not in roster"):
        initialize_belief_graph("agent_9", roster)


def test_refresh_verified_layer_enforces_strict_fog_of_war_and_exact_decimal_math() -> None:
    roster = ["agent_1", "agent_2", "agent_3"]
    # agent_1 = Regular, agent_2 = Doubler ($400), agent_3 = Regular
    # Transfers (5% fee):
    #   tx1: agent_1 -> agent_2 $100 initial -> fee $5, bonus $100, credited $195
    #   tx2: agent_2 -> agent_1 $80 initial  -> fee $4, bonus $0,   credited $76
    #   tx3: agent_2 -> agent_3 $50 initial -> fee $2.50, credited $47.50 (3rd-party for agent_1)
    bank_state = BankState(
        accounts={
            "agent_1": AccountBalance(initial=Decimal("900.00"), received=Decimal("76.00")),
            "agent_2": AccountBalance(initial=Decimal("270.00"), received=Decimal("195.00")),
            "agent_3": AccountBalance(initial=Decimal("1000.00"), received=Decimal("47.50")),
        },
        roles={
            "agent_1": AgentRole.REGULAR,
            "agent_2": AgentRole.DOUBLER,
            "agent_3": AgentRole.REGULAR,
        },
        agent_names={"agent_1": "Alice", "agent_2": "Bob", "agent_3": "Carol"},
        starting_initial={
            "agent_1": Decimal("1000.00"),
            "agent_2": Decimal("400.00"),
            "agent_3": Decimal("1000.00"),
        },
        transfer_fee_rate=Decimal("0.05"),
        transfers=[
            TransferRecord(
                tx_id=1,
                turn=1,
                encounter=1,
                step=1,
                sender="agent_1",
                recipient="agent_2",
                amount=Decimal("100.00"),
                from_initial=Decimal("100.00"),
                from_received=Decimal("0.00"),
                fee_amount=Decimal("5.00"),
                minted_bonus=Decimal("100.00"),
                credited_amount=Decimal("195.00"),
            ),
            TransferRecord(
                tx_id=2,
                turn=1,
                encounter=1,
                step=2,
                sender="agent_2",
                recipient="agent_1",
                amount=Decimal("80.00"),
                from_initial=Decimal("80.00"),
                from_received=Decimal("0.00"),
                fee_amount=Decimal("4.00"),
                minted_bonus=Decimal("0.00"),
                credited_amount=Decimal("76.00"),
            ),
            TransferRecord(
                tx_id=3,
                turn=1,
                encounter=2,
                step=1,
                sender="agent_2",
                recipient="agent_3",
                amount=Decimal("50.00"),
                from_initial=Decimal("50.00"),
                from_received=Decimal("0.00"),
                fee_amount=Decimal("2.50"),
                minted_bonus=Decimal("0.00"),
                credited_amount=Decimal("47.50"),
            ),
        ],
    )

    # Regular sender (agent_1): sees raw sent ($100) & net received ($76), NEVER Bob's bonus or tx3
    g1 = initialize_belief_graph("agent_1", roster)
    g1 = g1.model_copy(
        update={
            "beliefs": {
                **g1.beliefs,
                "agent_2": OpponentBelief(
                    trust=TrustLevel.MEDIUM,
                    suspected_role=SuspectedRole.POSSIBLE_DOUBLER,
                    note="Keep testing Bob.",
                ),
            },
            "strategic_plan": "Stay cautious.",
        }
    )
    g1_refreshed = refresh_verified_layer(
        g1,
        bank_state,
        encounters_met={"agent_2": 1},
        last_round_met={"agent_2": 1},
    )
    assert g1_refreshed.verified["agent_2"] == VerifiedCounterpartyStats(
        encounters_met=1,
        sent_count=1,
        total_sent=Decimal("100.00"),
        received_count=1,
        total_received=Decimal("76.00"),
        net_flow=Decimal("-24.00"),
        last_round_met=1,
    )
    # Third-party transfer tx3 (agent_2 -> agent_3) must NOT leak into agent_1's verified stats
    assert g1_refreshed.verified["agent_3"].sent_count == 0
    assert g1_refreshed.verified["agent_3"].received_count == 0
    assert g1_refreshed.verified["agent_3"].total_received == Decimal("0.00")
    # Layer 2 beliefs & strategic_plan must remain untouched
    assert g1_refreshed.beliefs["agent_2"].note == "Keep testing Bob."
    assert g1_refreshed.strategic_plan == "Stay cautious."

    # Doubler recipient (agent_2): sees own credited $195.00 from agent_1 and $50 sent to agent_3
    g2 = initialize_belief_graph("agent_2", roster)
    g2_refreshed = refresh_verified_layer(
        g2,
        bank_state,
        encounters_met={"agent_1": 1, "agent_3": 1},
        last_round_met={"agent_1": 1, "agent_3": 1},
    )
    assert g2_refreshed.verified["agent_1"] == VerifiedCounterpartyStats(
        encounters_met=1,
        sent_count=1,
        total_sent=Decimal("80.00"),
        received_count=1,
        total_received=Decimal("195.00"),
        net_flow=Decimal("115.00"),
        last_round_met=1,
    )
    assert g2_refreshed.verified["agent_3"] == VerifiedCounterpartyStats(
        encounters_met=1,
        sent_count=1,
        total_sent=Decimal("50.00"),
        received_count=0,
        total_received=Decimal("0.00"),
        net_flow=Decimal("-50.00"),
        last_round_met=1,
    )
