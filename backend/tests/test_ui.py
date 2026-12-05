from decimal import Decimal

from rich.console import Console

from agentic_society.engine import MatchObserver
from agentic_society.models import (
    AccountBalance,
    BankState,
    MatchConfig,
    ToolEvent,
    TransferRecord,
    TurnInteraction,
)
from agentic_society.ui import RichMatchObserver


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
