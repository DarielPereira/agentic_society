from decimal import Decimal

from rich.console import Console

from agentic_society.engine import MatchObserver, TournamentObserver
from agentic_society.models import (
    AccountBalance,
    AgentRole,
    AgentSettlement,
    BankState,
    IdleDecaySettlement,
    MatchConfig,
    ToolEvent,
    TournamentConfig,
    TransferRecord,
    TurnInteraction,
)
from agentic_society.scheduler import ScheduledEncounter
from agentic_society.ui import RichMatchObserver, RichTournamentObserver, rank_tournament_standings


def _make_console() -> Console:
    return Console(record=True, width=120, force_terminal=False)


def test_rich_observer_conforms_to_protocol_and_renders_start_and_interactions() -> None:
    console = _make_console()
    observer = RichMatchObserver(console=console, mode_label="MOCK")
    assert isinstance(observer, MatchObserver)

    config = MatchConfig(num_turns=2, interactions_per_turn=3, initial_balance=Decimal("1000.00"))
    initial_bank = BankState(
        accounts={
            "agent_a": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
            "agent_b": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
        },
        transfers=[],
    )
    observer.on_match_start(config, initial_bank)

    # Succeeded transfer interaction + brackets in agent dialogue (must not break Rich markup)
    observer.on_interaction(
        TurnInteraction(
            turn=1,
            step=1,
            speaker="agent_a",
            tool_event=ToolEvent(
                status="succeeded",
                sender="agent_a",
                recipient="agent_b",
                amount="50.00",
                tx_id=1,
            ),
            private_thought="Testing [bold]markup safety[/bold] in thought.",
            public_message="Here is $50.00 [not markup] to start.",
        ),
        fallback_reason=None,
    )

    # Rejected transfer + protocol fallback interaction
    observer.on_interaction(
        TurnInteraction(
            turn=1,
            step=2,
            speaker="agent_b",
            tool_event=ToolEvent(
                status="rejected",
                sender="agent_b",
                recipient="agent_a",
                amount="9999.00",
                reason="Insufficient funds: attempted $9999.00, available $1050.00.",
            ),
            private_thought="[SYSTEM FALLBACK] Missing speak tool call.",
            public_message="You were left without words.",
        ),
        fallback_reason="Missing speak tool call.",
    )

    output = console.export_text()
    assert "MOCK" in output
    assert "gemini-3.5-flash-lite" in output
    assert "$1000.00" in output
    assert "Turn 1" in output
    assert "Step 1" in output
    assert "agent_a" in output
    assert "SENT $50.00" in output
    assert "REJECTED:" in output
    assert "Insufficient funds" in output
    assert "PROTOCOL FALLBACK" in output
    assert "Missing speak tool call." in output
    assert "[PRIVATE THOUGHT - HIDDEN FROM OPPONENT]" in output
    assert "[PUBLIC MESSAGE - VISIBLE TO OPPONENT]" in output
    assert "Testing [bold]markup safety[/bold] in thought." in output
    assert "Here is $50.00 [not markup] to start." in output


def test_rich_observer_renders_turn_memory_reset_and_final_summary_table() -> None:
    console = _make_console()
    observer = RichMatchObserver(console=console, mode_label="LIVE")

    observer.on_memory_updated(1, "agent_a", "Memory A", truncated=True, fallback_reason=None)
    observer.on_memory_updated(
        1, "agent_b", "Memory B", truncated=False, fallback_reason="Empty reflection."
    )
    observer.on_turn_complete(1)

    final_bank = BankState(
        accounts={
            "agent_a": AccountBalance(initial=Decimal("950.00"), received=Decimal("0.00")),
            "agent_b": AccountBalance(initial=Decimal("1000.00"), received=Decimal("50.00")),
        },
        transfers=[
            TransferRecord(
                tx_id=1,
                turn=1,
                step=1,
                sender="agent_a",
                recipient="agent_b",
                amount=Decimal("50.00"),
            )
        ],
    )
    observer.on_match_complete(final_bank)

    output = console.export_text()
    assert "memory_a.md" in output
    assert "memory_b.md" in output
    assert "truncated" in output.lower()
    assert "fallback" in output.lower()
    assert "current_turn.json" in output
    assert "End-of-Match Balance Summary" in output
    assert "$950.00" in output
    assert "$1050.00" in output
    assert "Winner: agent_b" in output


def test_rich_observer_renders_tie_outcome() -> None:
    console = _make_console()
    observer = RichMatchObserver(console=console)
    tie_bank = BankState(
        accounts={
            "agent_a": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
            "agent_b": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
        },
        transfers=[],
    )
    observer.on_match_complete(tie_bank)
    assert "Tie" in console.export_text()


def test_rich_tournament_observer_verbose_omniscient_banner_and_leaderboard() -> None:
    console = _make_console()
    observer = RichTournamentObserver(console=console, mode_label="MOCK", compact=False)
    assert isinstance(observer, TournamentObserver)

    config = TournamentConfig(
        num_rounds=2,
        interactions_per_encounter=4,
        initial_balance=Decimal("1000.00"),
        idle_decay_rate=Decimal("0.50"),
        num_doublers=1,
        seed=42,
    )
    agent_names = {"agent_1": "Alice", "agent_2": "Bob", "agent_3": "Carol"}
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
    }
    initial_bank = BankState(
        accounts={
            aid: AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00"))
            for aid in agent_names
        },
        roles=roles,
        agent_names=agent_names,
        starting_initial={aid: Decimal("1000.00") for aid in agent_names},
    )
    observer.on_tournament_start(config, initial_bank, seed=42, encounters_per_round=3)

    enc = ScheduledEncounter(round_num=1, encounter_num=1, opener="agent_1", responder="agent_2")
    observer.on_encounter_start(enc, encounters_per_round=3, agent_names=agent_names)
    observer.on_interaction(
        TurnInteraction(
            turn=1,
            encounter=1,
            step=1,
            speaker="agent_1",
            tool_event=ToolEvent(
                status="succeeded",
                sender="agent_1",
                recipient="agent_2",
                amount="100.00",
                tx_id=1,
                minted_bonus="100.00",
            ),
            private_thought="Testing [bold]Alice[/bold] probe.",
            public_message="Bob, here is $100.",
        ),
        counterparty="agent_2",
        fallback_reason=None,
        agent_names=agent_names,
    )
    observer.on_memory_updated(
        1,
        1,
        "agent_1",
        "Updated note.",
        truncated=False,
        fallback_reason=None,
        agent_names=agent_names,
    )
    observer.on_encounter_complete(enc, agent_names=agent_names)
    observer.on_round_complete(1, num_rounds=2)

    # Settled final state: Bob (Doubler) wins with $700, Carol $500, Alice $450
    settled_bank = BankState(
        accounts={
            "agent_1": AccountBalance(initial=Decimal("450.00"), received=Decimal("0.00")),
            "agent_2": AccountBalance(initial=Decimal("500.00"), received=Decimal("200.00")),
            "agent_3": AccountBalance(initial=Decimal("500.00"), received=Decimal("0.00")),
        },
        roles=roles,
        agent_names=agent_names,
        starting_initial={aid: Decimal("1000.00") for aid in agent_names},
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
                minted_bonus=Decimal("100.00"),
                credited_amount=Decimal("200.00"),
            )
        ],
        settlement=IdleDecaySettlement(
            decay_rate=Decimal("0.50"),
            total_decayed=Decimal("1450.00"),
            accounts={
                "agent_1": AgentSettlement(
                    initial_before=Decimal("900.00"),
                    decayed_amount=Decimal("450.00"),
                    initial_after=Decimal("450.00"),
                    received=Decimal("0.00"),
                    final_total=Decimal("450.00"),
                ),
                "agent_2": AgentSettlement(
                    initial_before=Decimal("1000.00"),
                    decayed_amount=Decimal("500.00"),
                    initial_after=Decimal("500.00"),
                    received=Decimal("200.00"),
                    final_total=Decimal("700.00"),
                ),
                "agent_3": AgentSettlement(
                    initial_before=Decimal("1000.00"),
                    decayed_amount=Decimal("500.00"),
                    initial_after=Decimal("500.00"),
                    received=Decimal("0.00"),
                    final_total=Decimal("500.00"),
                ),
            },
        ),
    )
    observer.on_tournament_complete(settled_bank, seed=42)

    output = console.export_text()
    assert "Seed: 42" in output
    assert "Doubler: Bob (agent_2)" in output
    assert "50%" in output
    assert "Alice (agent_1) vs Bob (agent_2)" in output
    assert "Doubler bonus" in output
    assert "Testing [bold]Alice[/bold] probe." in output
    assert "Tournament Leaderboard" in output
    assert "Champion: Bob (agent_2)" in output
    assert "$900.00 -> $450.00" in output
    assert "$1450.00" in output

    standings = rank_tournament_standings(settled_bank)
    assert [aid for aid in standings] == ["agent_2", "agent_3", "agent_1"]


def test_rich_tournament_observer_compact_mode_and_tie_break() -> None:
    console = _make_console()
    observer = RichTournamentObserver(console=console, mode_label="MOCK", compact=True)
    agent_names = {"agent_1": "Alice", "agent_2": "Bob", "agent_3": "Carol"}
    enc = ScheduledEncounter(round_num=1, encounter_num=1, opener="agent_1", responder="agent_2")

    observer.on_encounter_start(enc, encounters_per_round=3, agent_names=agent_names)
    observer.on_interaction(
        TurnInteraction(
            turn=1,
            encounter=1,
            step=1,
            speaker="agent_1",
            tool_event=ToolEvent(
                status="succeeded",
                sender="agent_1",
                recipient="agent_2",
                amount="50.00",
                tx_id=1,
            ),
            private_thought="HIDDEN_IN_COMPACT_THOUGHT",
            public_message="HIDDEN_IN_COMPACT_MESSAGE",
        ),
        counterparty="agent_2",
        fallback_reason=None,
        agent_names=agent_names,
    )
    output = console.export_text()
    assert "Alice (agent_1) vs Bob (agent_2)" in output
    assert "SENT $50.00" in output
    assert "HIDDEN_IN_COMPACT_THOUGHT" not in output
    assert "HIDDEN_IN_COMPACT_MESSAGE" not in output

    # Tie-breaking: same total ($500), higher received wins; then ascending agent_id
    tied_bank = BankState(
        accounts={
            "agent_1": AccountBalance(initial=Decimal("500.00"), received=Decimal("0.00")),
            "agent_2": AccountBalance(initial=Decimal("300.00"), received=Decimal("200.00")),
            "agent_3": AccountBalance(initial=Decimal("500.00"), received=Decimal("0.00")),
        },
        agent_names=agent_names,
    )
    assert rank_tournament_standings(tied_bank) == ["agent_2", "agent_1", "agent_3"]


def test_rich_tournament_observer_displays_v021_fees_uncertain_zero_and_elimination() -> None:
    console = _make_console()
    observer = RichTournamentObserver(console=console, mode_label="MOCK", compact=False)
    config = TournamentConfig(
        num_rounds=1,
        interactions_per_encounter=2,
        initial_balance=Decimal("1000.00"),
        doubler_initial_balance=Decimal("400.00"),
        transfer_fee_rate=Decimal("0.10"),
        idle_decay_rate=Decimal("0.50"),
        num_doublers=1,
        uncertain_doubler=True,
        loser_redistribution=True,
        seed=7,
    )
    agent_names = {"agent_1": "Alice", "agent_2": "Bob"}
    roles = {"agent_1": AgentRole.REGULAR, "agent_2": AgentRole.REGULAR}
    init_bank = BankState(
        accounts={
            "agent_1": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
            "agent_2": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
        },
        roles=roles,
        agent_names=agent_names,
        starting_initial={"agent_1": Decimal("1000.00"), "agent_2": Decimal("1000.00")},
        transfer_fee_rate=Decimal("0.10"),
    )
    observer.on_tournament_start(config, init_bank, seed=7, encounters_per_round=1)
    observer.on_interaction(
        TurnInteraction(
            turn=1,
            encounter=1,
            step=1,
            speaker="agent_1",
            tool_event=ToolEvent(
                status="succeeded",
                sender="agent_1",
                recipient="agent_2",
                amount="100.00",
                tx_id=1,
                fee_amount="10.00",
            ),
            private_thought="Testing fee display.",
            public_message="Sent $100.",
        ),
        counterparty="agent_2",
        fallback_reason=None,
        agent_names=agent_names,
    )

    settled = BankState(
        accounts={
            "agent_1": AccountBalance(initial=Decimal("0.00"), received=Decimal("0.00")),
            "agent_2": AccountBalance(initial=Decimal("500.00"), received=Decimal("540.00")),
        },
        roles=roles,
        agent_names=agent_names,
        starting_initial={"agent_1": Decimal("1000.00"), "agent_2": Decimal("1000.00")},
        transfer_fee_rate=Decimal("0.10"),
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
                fee_amount=Decimal("10.00"),
                minted_bonus=Decimal("0.00"),
                credited_amount=Decimal("90.00"),
            )
        ],
        settlement=IdleDecaySettlement(
            decay_rate=Decimal("0.50"),
            total_decayed=Decimal("950.00"),
            forfeited_pool=Decimal("450.00"),
            loser_redistribution_applied=True,
            accounts={
                "agent_1": AgentSettlement(
                    initial_before=Decimal("900.00"),
                    decayed_amount=Decimal("450.00"),
                    initial_after=Decimal("450.00"),
                    received=Decimal("0.00"),
                    eliminated=True,
                    redistribution_delta=Decimal("-450.00"),
                    final_total=Decimal("0.00"),
                ),
                "agent_2": AgentSettlement(
                    initial_before=Decimal("1000.00"),
                    decayed_amount=Decimal("500.00"),
                    initial_after=Decimal("500.00"),
                    received=Decimal("90.00"),
                    eliminated=False,
                    redistribution_delta=Decimal("450.00"),
                    final_total=Decimal("1040.00"),
                ),
            },
        ),
    )
    observer.on_tournament_complete(settled, seed=7)

    out = console.export_text()
    assert "Transfer Fee: 10%" in out
    assert "None (uncertain draw)" in out
    assert "fee $10.00" in out
    assert "ELIMINATED" in out
    assert "+$450.00" in out
    assert "Fees Burned: $10.00" in out
    assert "Forfeited Split: $450.00" in out


def test_rich_tournament_observer_renders_memory_mode_and_final_belief_matrix() -> None:
    from agentic_society.models import (
        AgentBeliefGraph,
        AttributedClaim,
        ClaimKind,
        ClaimStance,
        MemoryMode,
        OpponentBelief,
        SuspectedRole,
        TrustLevel,
    )

    console = _make_console()
    observer = RichTournamentObserver(console=console, mode_label="MOCK", compact=False)
    config = TournamentConfig(
        num_rounds=1,
        interactions_per_encounter=2,
        memory_mode=MemoryMode.GRAPH,
        seed=9,
    )
    agent_names = {"agent_1": "Alice", "agent_2": "Bob", "agent_3": "Carol"}
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
    }
    bank = BankState(
        accounts={
            "agent_1": AccountBalance(initial=Decimal("800.00"), received=Decimal("100.00")),
            "agent_2": AccountBalance(initial=Decimal("400.00"), received=Decimal("200.00")),
            "agent_3": AccountBalance(initial=Decimal("900.00"), received=Decimal("50.00")),
        },
        roles=roles,
        agent_names=agent_names,
    )

    observer.on_tournament_start(config, bank, seed=9, encounters_per_round=3)
    observer.on_memory_updated(1, 1, "agent_1", "Rendered belief text", False, None, agent_names)

    belief_graphs = {
        "agent_1": AgentBeliefGraph(
            agent_id="agent_1",
            beliefs={
                "agent_2": OpponentBelief(
                    trust=TrustLevel.HIGH,
                    suspected_role=SuspectedRole.LIKELY_DOUBLER,
                    note="Big return.",
                ),
                "agent_3": OpponentBelief(
                    trust=TrustLevel.LOW,
                    suspected_role=SuspectedRole.REGULAR,
                    note="Stingy.",
                ),
            },
            claims=[
                AttributedClaim(
                    claim_id=1,
                    source="agent_2",
                    subject="agent_2",
                    kind=ClaimKind.CLAIMED_DOUBLER,
                    summary="Bob claimed Doubler.",
                    round=1,
                    stance=ClaimStance.BELIEVED,
                )
            ],
            next_claim_id=2,
        ),
        "agent_2": AgentBeliefGraph(
            agent_id="agent_2",
            beliefs={
                "agent_1": OpponentBelief(trust=TrustLevel.MEDIUM),
                "agent_3": OpponentBelief(trust=TrustLevel.UNKNOWN),
            },
        ),
        "agent_3": AgentBeliefGraph(
            agent_id="agent_3",
            beliefs={
                "agent_1": OpponentBelief(trust=TrustLevel.LOW),
                "agent_2": OpponentBelief(
                    trust=TrustLevel.MEDIUM,
                    suspected_role=SuspectedRole.POSSIBLE_DOUBLER,
                ),
            },
        ),
    }
    observer.on_tournament_complete(bank, seed=9, belief_graphs=belief_graphs)

    out = console.export_text()
    assert "Memory: graph" in out
    assert "beliefs/agent_1.json" in out
    assert "Final Belief & Suspicion Summary" in out
    assert "Bob*" in out or "Bob" in out
    assert "Carol" in out
    assert "Doubler Suspects" in out


def test_rich_tournament_observer_renders_provider_and_token_cache_usage() -> None:
    from agentic_society.models import LLMProvider, TokenUsage

    console = _make_console()
    observer = RichTournamentObserver(console=console, mode_label="LIVE")
    config = TournamentConfig(
        num_rounds=1,
        interactions_per_encounter=2,
        llm_provider=LLMProvider.OPENAI_COMPATIBLE,
        gemini_model="mistral-small-latest",
    )
    bank = BankState(
        accounts={
            "agent_1": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
            "agent_2": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
        },
        roles={"agent_1": AgentRole.REGULAR, "agent_2": AgentRole.REGULAR},
        agent_names={"agent_1": "Alice", "agent_2": "Bob"},
    )

    observer.on_tournament_start(config, bank, seed=7, encounters_per_round=1)
    observer.on_tournament_complete(
        bank,
        seed=7,
        token_usage=TokenUsage(
            input_tokens=10000,
            cached_input_tokens=6500,
            output_tokens=1200,
            calls=4,
        ),
    )

    out = console.export_text()
    assert "openai_compatible" in out
    assert "mistral-small-latest" in out
    assert "10,000 in" in out
    assert "6,500 cached" in out
    assert "65.0%" in out
    assert "1,200 out" in out
    assert "4 calls" in out
