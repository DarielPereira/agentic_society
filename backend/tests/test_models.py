import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from agentic_society.models import (
    AccountBalance,
    AgentSpeech,
    AuditEvent,
    BankState,
    InteractionAuditEvent,
    MatchConfig,
    MatchSummaryAuditEvent,
    MemoryAuditEvent,
    ToolEvent,
    TransferRecord,
    TransferResult,
    TurnInteraction,
    counterparty_of,
    parse_money,
    parse_non_negative_money,
    parse_positive_money,
)


class TestMoneyParsing:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (0, Decimal("0.00")),
            (50, Decimal("50.00")),
            (50.5, Decimal("50.50")),
            (0.01, Decimal("0.01")),
            ("1000", Decimal("1000.00")),
            ("1000.00", Decimal("1000.00")),
            ("0.10", Decimal("0.10")),
            (" 42.5 ", Decimal("42.50")),
            (Decimal("33.33"), Decimal("33.33")),
            (Decimal("10.100"), Decimal("10.10")),
        ],
    )
    def test_parse_money_valid(self, raw: object, expected: Decimal) -> None:
        assert parse_money(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        [
            True,
            False,
            None,
            "",
            "   ",
            "abc",
            float("nan"),
            float("inf"),
            float("-inf"),
            Decimal("NaN"),
            Decimal("Infinity"),
            Decimal("-Infinity"),
            1e-6,
            0.001,
            "0.001",
            "10.125",
            12.345,
        ],
    )
    def test_parse_money_invalid(self, raw: object) -> None:
        with pytest.raises(ValueError):
            parse_money(raw)

    def test_parse_positive_money_enforces_minimum_cent(self) -> None:
        assert parse_positive_money("0.01") == Decimal("0.01")
        for invalid in (0, "0.00", -1, "-0.01"):
            with pytest.raises(ValueError):
                parse_positive_money(invalid)

    def test_parse_non_negative_money_allows_zero_but_rejects_negative(self) -> None:
        assert parse_non_negative_money(0) == Decimal("0.00")
        assert parse_non_negative_money("0.00") == Decimal("0.00")
        with pytest.raises(ValueError):
            parse_non_negative_money("-0.01")


def test_counterparty_of() -> None:
    assert counterparty_of("agent_a") == "agent_b"
    assert counterparty_of("agent_b") == "agent_a"


class TestBankModels:
    def test_account_balance_total_and_json_string_serialization(self) -> None:
        balance = AccountBalance(initial=Decimal("950"), received=Decimal("50.5"))
        assert balance.initial == Decimal("950.00")
        assert balance.received == Decimal("50.50")
        assert balance.total == Decimal("1000.50")

        dumped = json.loads(balance.model_dump_json())
        assert dumped == {"initial": "950.00", "received": "50.50"}

    def test_account_balance_rejects_negative_and_extra_fields(self) -> None:
        with pytest.raises(ValidationError):
            AccountBalance(initial=Decimal("-1.00"), received=Decimal("0.00"))
        with pytest.raises(ValidationError):
            AccountBalance.model_validate({"initial": "10.00", "received": "0.00", "bonus": "5.00"})

    def test_transfer_record_rejects_self_transfer_and_non_positive(self) -> None:
        tx = TransferRecord(
            tx_id=1,
            turn=1,
            step=2,
            sender="agent_a",
            recipient="agent_b",
            amount=Decimal("50.00"),
        )
        assert json.loads(tx.model_dump_json())["amount"] == "50.00"

        with pytest.raises(ValidationError):
            TransferRecord(
                tx_id=1,
                turn=1,
                step=2,
                sender="agent_a",
                recipient="agent_a",
                amount=Decimal("10.00"),
            )

        with pytest.raises(ValidationError):
            TransferRecord(
                tx_id=1,
                turn=1,
                step=2,
                sender="agent_a",
                recipient="agent_b",
                amount=Decimal("0.00"),
            )

    def test_bank_state_json_roundtrip_accepts_strings_and_numbers(self) -> None:
        state = BankState(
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
        assert state.total_money == Decimal("2000.00")

        raw_json = state.model_dump_json()
        parsed = json.loads(raw_json)
        assert parsed["accounts"]["agent_a"] == {"initial": "950.00", "received": "0.00"}
        assert parsed["transfers"][0]["amount"] == "50.00"
        assert BankState.model_validate_json(raw_json) == state

        numeric_json = json.dumps(
            {
                "accounts": {
                    "agent_a": {"initial": 950.0, "received": 0.0},
                    "agent_b": {"initial": 1000, "received": 50.0},
                },
                "transfers": [
                    {
                        "tx_id": 1,
                        "turn": 1,
                        "step": 1,
                        "sender": "agent_a",
                        "recipient": "agent_b",
                        "amount": 50.0,
                    }
                ],
            }
        )
        assert BankState.model_validate_json(numeric_json) == state

    def test_bank_state_requires_exact_two_agents(self) -> None:
        with pytest.raises(ValidationError):
            BankState.model_validate(
                {
                    "accounts": {"agent_a": {"initial": "1000.00", "received": "0.00"}},
                    "transfers": [],
                }
            )
        with pytest.raises(ValidationError):
            BankState.model_validate(
                {
                    "accounts": {
                        "agent_a": {"initial": "1000.00", "received": "0.00"},
                        "agent_b": {"initial": "1000.00", "received": "0.00"},
                        "agent_c": {"initial": "1000.00", "received": "0.00"},
                    },
                    "transfers": [],
                }
            )


class TestResultAndInteractionModels:
    def test_transfer_result_invariants(self) -> None:
        tx = TransferRecord(
            tx_id=1,
            turn=1,
            step=1,
            sender="agent_a",
            recipient="agent_b",
            amount=Decimal("25.00"),
        )
        ok = TransferResult(
            status="succeeded",
            transfer=tx,
            sender_initial=Decimal("975.00"),
            sender_received=Decimal("0.00"),
            sender_total=Decimal("975.00"),
        )
        assert ok.status == "succeeded"

        rej = TransferResult(status="rejected", reason="Insufficient funds.")
        assert rej.status == "rejected"

        with pytest.raises(ValidationError):
            TransferResult(status="succeeded", reason="should fail")
        with pytest.raises(ValidationError):
            TransferResult(status="rejected", transfer=tx, reason="should fail")
        with pytest.raises(ValidationError):
            TransferResult(status="rejected")

    def test_tool_event_allows_unparsed_amount_on_rejection(self) -> None:
        ev = ToolEvent(
            status="rejected",
            sender="agent_a",
            recipient="agent_b",
            amount="-50",
            reason="Amount must be positive.",
        )
        assert ev.tool == "send_money"
        assert ev.tx_id is None

    def test_agent_speech_strips_and_rejects_blank(self) -> None:
        speech = AgentSpeech(
            private_thought="  I should test trust.  ",
            public_message="  Let's cooperate!  ",
        )
        assert speech.private_thought == "I should test trust."
        assert speech.public_message == "Let's cooperate!"

        with pytest.raises(ValidationError):
            AgentSpeech(private_thought="   ", public_message="Hi")
        with pytest.raises(ValidationError):
            AgentSpeech(private_thought="Thinking", public_message="")

    def test_match_config_defaults_and_validation(self) -> None:
        cfg = MatchConfig()
        assert cfg.num_turns == 4
        assert cfg.interactions_per_turn == 4
        assert cfg.initial_balance == Decimal("1000.00")
        assert cfg.interaction_delay_sec == 3.0
        assert cfg.gemini_model == "gemini-3.5-flash-lite"
        assert cfg.config_dir == Path("config")
        assert cfg.state_dir == Path("state")

        with pytest.raises(ValidationError):
            MatchConfig(num_turns=0)
        with pytest.raises(ValidationError):
            MatchConfig(interactions_per_turn=0)
        with pytest.raises(ValidationError):
            MatchConfig(initial_balance=Decimal("0.00"))
        with pytest.raises(ValidationError):
            MatchConfig(initial_balance=Decimal("10.125"))
        with pytest.raises(ValidationError):
            MatchConfig(interaction_delay_sec=-0.1)
        with pytest.raises(ValidationError):
            MatchConfig(gemini_model="   ")

    def test_audit_event_discriminated_union_roundtrip(self) -> None:
        adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)

        interaction_event = InteractionAuditEvent(
            interaction=TurnInteraction(
                turn=1,
                step=1,
                speaker="agent_a",
                tool_event=None,
                private_thought="Plan A",
                public_message="Hello B",
            ),
            prompt_sent="sanitized prompt",
            fallback_reason="Model omitted speak tool call.",
        )
        memory_event = MemoryAuditEvent(
            turn=1,
            agent="agent_a",
            memory_text="B seems cautious.",
            truncated=False,
            fallback_reason="Empty reflection; kept previous memory.",
        )
        summary_event = MatchSummaryAuditEvent(
            accounts={
                "agent_a": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
                "agent_b": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
            },
            total_transfers=0,
        )

        for event in (interaction_event, memory_event, summary_event):
            raw = adapter.dump_json(event)
            assert adapter.validate_json(raw) == event
