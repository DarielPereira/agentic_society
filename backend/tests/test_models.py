import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from agentic_society.models import (
    AccountBalance,
    AgentBeliefGraph,
    AgentProfile,
    AgentRole,
    AgentSettlement,
    AgentSpeech,
    AuditEvent,
    BankState,
    BeliefUpdateAuditEvent,
    IdleDecaySettlement,
    InteractionAuditEvent,
    LLMConfig,
    LLMProvider,
    MatchConfig,
    MatchSummaryAuditEvent,
    MemoryAuditEvent,
    MemoryMode,
    OpponentBelief,
    SuspectedRole,
    TokenUsage,
    ToolEvent,
    TournamentConfig,
    TournamentSetupAuditEvent,
    TransferRecord,
    TransferResult,
    TrustLevel,
    TurnInteraction,
    VerifiedCounterpartyStats,
    counterparty_of,
    format_agent_label,
    parse_agent_id,
    parse_decay_rate,
    parse_money,
    parse_non_negative_money,
    parse_positive_money,
    parse_transfer_fee_rate,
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

    def test_bank_state_requires_between_two_and_ten_agents(self) -> None:
        with pytest.raises(ValidationError):
            BankState.model_validate(
                {
                    "accounts": {"agent_a": {"initial": "1000.00", "received": "0.00"}},
                    "transfers": [],
                }
            )

        three_agent_state = BankState.model_validate(
            {
                "accounts": {
                    "agent_1": {"initial": "1000.00", "received": "0.00"},
                    "agent_2": {"initial": "1000.00", "received": "0.00"},
                    "agent_3": {"initial": "1000.00", "received": "0.00"},
                },
                "transfers": [],
            }
        )
        assert len(three_agent_state.accounts) == 3
        assert three_agent_state.roles == {
            "agent_1": AgentRole.REGULAR,
            "agent_2": AgentRole.REGULAR,
            "agent_3": AgentRole.REGULAR,
        }
        assert three_agent_state.agent_names == {
            "agent_1": "agent_1",
            "agent_2": "agent_2",
            "agent_3": "agent_3",
        }

        eleven_accounts = {
            f"agent_{i}": {"initial": "1000.00", "received": "0.00"} for i in range(1, 12)
        }
        with pytest.raises(ValidationError):
            BankState.model_validate({"accounts": eleven_accounts, "transfers": []})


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


class TestMultiAgentRolesAndDecayModels:
    @pytest.mark.parametrize("valid_id", ["a", "agent_a", "agent_1", "alice", "bot-2", "a0_b-9"])
    def test_parse_agent_id_valid(self, valid_id: str) -> None:
        assert parse_agent_id(valid_id) == valid_id

    @pytest.mark.parametrize(
        "invalid_id",
        [
            "",
            "   ",
            "Agent_1",
            "agent 1",
            "../evil",
            "sub/agent",
            "_leading",
            "-leading",
            "a" * 33,
            123,
            None,
        ],
    )
    def test_parse_agent_id_invalid(self, invalid_id: object) -> None:
        with pytest.raises(ValueError):
            parse_agent_id(invalid_id)

    def test_agent_profile_validation_and_labels(self) -> None:
        profile = AgentProfile(id="agent_1", short_name="  Alice  ")
        assert profile.short_name == "Alice"
        assert profile.resolved_prompt_file == "agents/agent_1.md"
        assert profile.display_label == "Alice (agent_1)"

        assert format_agent_label("agent_1", {"agent_1": "Alice"}) == "Alice (agent_1)"
        assert format_agent_label("agent_a", {"agent_a": "agent_a"}) == "agent_a"
        assert format_agent_label("agent_a", {}) == "agent_a"

        custom = AgentProfile(id="agent_2", short_name="Bob", prompt_file="custom/bob.md")
        assert custom.resolved_prompt_file == "custom/bob.md"

        with pytest.raises(ValidationError):
            AgentProfile(id="agent_1", short_name="   ")
        with pytest.raises(ValidationError):
            AgentProfile(id="agent_1", short_name="Alice\nBob")
        with pytest.raises(ValidationError):
            AgentProfile(id="agent_1", short_name="A" * 33)
        for bad_path in ("/etc/passwd", "../secret.md", "agents/../../secret.md", "C:\\x.md", "  "):
            with pytest.raises(ValidationError):
                AgentProfile(id="agent_1", short_name="Alice", prompt_file=bad_path)

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (0, Decimal("0.00")),
            ("0.00", Decimal("0.00")),
            (0.5, Decimal("0.50")),
            ("0.50", Decimal("0.50")),
            (1, Decimal("1.00")),
            (Decimal("0.25"), Decimal("0.25")),
        ],
    )
    def test_parse_decay_rate_valid(self, raw: object, expected: Decimal) -> None:
        assert parse_decay_rate(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        [
            -0.01,
            "-0.01",
            1.01,
            "1.01",
            0.125,
            "0.333",
            True,
            False,
            None,
            float("nan"),
            float("inf"),
        ],
    )
    def test_parse_decay_rate_invalid(self, raw: object) -> None:
        with pytest.raises(ValueError):
            parse_decay_rate(raw)

    def test_transfer_record_bucket_and_bonus_math(self) -> None:
        tx = TransferRecord(
            tx_id=1,
            turn=1,
            encounter=2,
            step=3,
            sender="agent_1",
            recipient="agent_2",
            amount=Decimal("100.00"),
            from_initial=Decimal("60.00"),
            from_received=Decimal("40.00"),
            minted_bonus=Decimal("60.00"),
            credited_amount=Decimal("160.00"),
        )
        dumped = json.loads(tx.model_dump_json())
        assert dumped["from_initial"] == "60.00"
        assert dumped["from_received"] == "40.00"
        assert dumped["minted_bonus"] == "60.00"
        assert dumped["credited_amount"] == "160.00"
        assert TransferRecord.model_validate_json(tx.model_dump_json()) == tx

        # Mismatched bucket split
        with pytest.raises(ValidationError):
            TransferRecord(
                tx_id=1,
                turn=1,
                step=1,
                sender="agent_1",
                recipient="agent_2",
                amount=Decimal("100.00"),
                from_initial=Decimal("50.00"),
                from_received=Decimal("40.00"),
            )

        # Partial bucket split (ambiguous)
        with pytest.raises(ValidationError):
            TransferRecord(
                tx_id=1,
                turn=1,
                step=1,
                sender="agent_1",
                recipient="agent_2",
                amount=Decimal("100.00"),
                from_initial=Decimal("50.00"),
            )

        # Mismatched credited_amount
        with pytest.raises(ValidationError):
            TransferRecord(
                tx_id=1,
                turn=1,
                step=1,
                sender="agent_1",
                recipient="agent_2",
                amount=Decimal("100.00"),
                from_initial=Decimal("100.00"),
                from_received=Decimal("0.00"),
                minted_bonus=Decimal("100.00"),
                credited_amount=Decimal("150.00"),
            )

    def test_settlement_and_bank_state_generalized_conservation(self) -> None:
        settlement = IdleDecaySettlement(
            decay_rate=Decimal("0.50"),
            total_decayed=Decimal("950.00"),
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
            },
        )
        # Starting 2000 + minted 100 - decayed 950 = 1150 == 450 + 700
        state = BankState(
            accounts={
                "agent_1": AccountBalance(initial=Decimal("450.00"), received=Decimal("0.00")),
                "agent_2": AccountBalance(initial=Decimal("500.00"), received=Decimal("200.00")),
            },
            roles={"agent_1": AgentRole.REGULAR, "agent_2": AgentRole.DOUBLER},
            agent_names={"agent_1": "Alice", "agent_2": "Bob"},
            starting_initial={"agent_1": Decimal("1000.00"), "agent_2": Decimal("1000.00")},
            transfers=[
                TransferRecord(
                    tx_id=1,
                    turn=1,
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
            settlement=settlement,
        )
        assert state.total_money == Decimal("1150.00")
        assert state.total_minted_bonus == Decimal("100.00")
        assert state.total_decayed == Decimal("950.00")
        assert BankState.model_validate_json(state.model_dump_json()) == state

        # Conservation violation raises ValidationError
        with pytest.raises(ValidationError, match="conservation"):
            BankState(
                accounts={
                    "agent_1": AccountBalance(initial=Decimal("451.00"), received=Decimal("0.00")),
                    "agent_2": AccountBalance(
                        initial=Decimal("500.00"), received=Decimal("200.00")
                    ),
                },
                roles={"agent_1": AgentRole.REGULAR, "agent_2": AgentRole.DOUBLER},
                agent_names={"agent_1": "Alice", "agent_2": "Bob"},
                starting_initial={"agent_1": Decimal("1000.00"), "agent_2": Decimal("1000.00")},
                transfers=state.transfers,
                settlement=settlement,
            )

        # Mismatched roles keys
        with pytest.raises(ValidationError):
            BankState(
                accounts={
                    "agent_1": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
                    "agent_2": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
                },
                roles={"agent_1": AgentRole.REGULAR},
            )

    def test_match_config_idle_decay_rate_default_and_validation(self) -> None:
        assert MatchConfig().idle_decay_rate == Decimal("0.50")
        assert MatchConfig(idle_decay_rate=Decimal("0.00")).idle_decay_rate == Decimal("0.00")
        assert MatchConfig(idle_decay_rate=Decimal("1.00")).idle_decay_rate == Decimal("1.00")
        with pytest.raises(ValidationError):
            MatchConfig(idle_decay_rate=Decimal("1.50"))

    def test_tournament_config_and_setup_audit_event(self) -> None:
        cfg = TournamentConfig()
        assert cfg.num_rounds == 2
        assert cfg.interactions_per_encounter == 6
        assert cfg.initial_balance == Decimal("1000.00")
        assert cfg.idle_decay_rate == Decimal("0.50")
        assert cfg.num_doublers == 1
        assert cfg.seed is None
        assert cfg.num_agents is None
        assert cfg.agent_ids is None

        # Mutually exclusive num_agents and agent_ids rejected
        with pytest.raises(ValidationError, match="Cannot specify both"):
            TournamentConfig(num_agents=4, agent_ids=["agent_1", "agent_2"])
        with pytest.raises(ValidationError):
            TournamentConfig(num_agents=1)
        with pytest.raises(ValidationError):
            TournamentConfig(num_agents=11)
        with pytest.raises(ValidationError):
            TournamentConfig(agent_ids=["agent_1"])
        with pytest.raises(ValidationError):
            TournamentConfig(agent_ids=["agent_1", "agent_1"])
        with pytest.raises(ValidationError):
            TournamentConfig(num_doublers=-1)

        setup_event = TournamentSetupAuditEvent(
            seed=42,
            roster=[
                AgentProfile(id="agent_1", short_name="Alice"),
                AgentProfile(id="agent_2", short_name="Bob"),
            ],
            roles={"agent_1": AgentRole.REGULAR, "agent_2": AgentRole.DOUBLER},
            num_rounds=2,
            interactions_per_encounter=4,
            initial_balance=Decimal("1000.00"),
            idle_decay_rate=Decimal("0.50"),
            num_doublers=1,
        )
        adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)
        raw = adapter.dump_json(setup_event)
        assert adapter.validate_json(raw) == setup_event

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (0, Decimal("0.00")),
            ("0.10", Decimal("0.10")),
            (0.25, Decimal("0.25")),
            (Decimal("0.50"), Decimal("0.50")),
        ],
    )
    def test_parse_transfer_fee_rate_valid(self, raw: object, expected: Decimal) -> None:
        assert parse_transfer_fee_rate(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        [-0.01, "0.51", 1.0, 0.125, True, None, float("nan")],
    )
    def test_parse_transfer_fee_rate_invalid(self, raw: object) -> None:
        with pytest.raises(ValueError):
            parse_transfer_fee_rate(raw)

    def test_transfer_fee_redistribution_and_v021_conservation(self) -> None:
        # Transfer with 10% fee to Doubler: $100 -> -$10 fee + $100 bonus = $190 credited
        tx = TransferRecord(
            tx_id=1,
            turn=1,
            step=1,
            sender="agent_1",
            recipient="agent_2",
            amount=Decimal("100.00"),
            from_initial=Decimal("100.00"),
            from_received=Decimal("0.00"),
            fee_amount=Decimal("10.00"),
            minted_bonus=Decimal("100.00"),
            credited_amount=Decimal("190.00"),
        )
        assert json.loads(tx.model_dump_json())["fee_amount"] == "10.00"
        assert TransferRecord.model_validate_json(tx.model_dump_json()) == tx

        # Extreme $0.01 with $0.01 fee -> $0.00 credited allowed
        tiny_tx = TransferRecord(
            tx_id=2,
            turn=1,
            step=2,
            sender="agent_1",
            recipient="agent_2",
            amount=Decimal("0.01"),
            from_initial=Decimal("0.01"),
            from_received=Decimal("0.00"),
            fee_amount=Decimal("0.01"),
            minted_bonus=Decimal("0.00"),
            credited_amount=Decimal("0.00"),
        )
        assert tiny_tx.credited_amount == Decimal("0.00")

        # Settlement with loser elimination:
        # starting 1400 (1000+400) + 100 minted - 10 fee - 650 decayed = 840
        # Pre-redistribution: agent_1=450 (eliminated), agent_2=390 -> receives +450 = 840
        settlement = IdleDecaySettlement(
            decay_rate=Decimal("0.50"),
            total_decayed=Decimal("650.00"),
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
                    initial_before=Decimal("400.00"),
                    decayed_amount=Decimal("200.00"),
                    initial_after=Decimal("200.00"),
                    received=Decimal("190.00"),
                    eliminated=False,
                    redistribution_delta=Decimal("450.00"),
                    final_total=Decimal("840.00"),
                ),
            },
        )
        state = BankState(
            accounts={
                "agent_1": AccountBalance(initial=Decimal("0.00"), received=Decimal("0.00")),
                "agent_2": AccountBalance(initial=Decimal("200.00"), received=Decimal("640.00")),
            },
            roles={"agent_1": AgentRole.REGULAR, "agent_2": AgentRole.DOUBLER},
            agent_names={"agent_1": "Alice", "agent_2": "Bob"},
            starting_initial={"agent_1": Decimal("1000.00"), "agent_2": Decimal("400.00")},
            transfer_fee_rate=Decimal("0.10"),
            transfers=[tx],
            settlement=settlement,
        )
        assert state.total_fees_burned == Decimal("10.00")
        assert state.total_money == Decimal("840.00")
        assert BankState.model_validate_json(state.model_dump_json()) == state

        # TournamentConfig v0.2.2 defaults and validation (legacy MatchConfig stays at 4 steps)
        cfg = TournamentConfig()
        assert cfg.transfer_fee_rate == Decimal("0.05")
        assert cfg.interactions_per_encounter == 6
        assert cfg.doubler_initial_balance == Decimal("400.00")
        assert cfg.uncertain_doubler is True
        assert cfg.loser_redistribution is True
        assert MatchConfig().interactions_per_turn == 4

        # Cannot combine uncertain_doubler=True with num_doublers > 1
        with pytest.raises(ValidationError, match="uncertain_doubler"):
            TournamentConfig(num_doublers=2, uncertain_doubler=True)
        assert TournamentConfig(num_doublers=2, uncertain_doubler=False).num_doublers == 2

    def test_memory_mode_and_belief_update_audit_event_roundtrip(self) -> None:
        cfg_default = TournamentConfig()
        assert cfg_default.memory_mode == MemoryMode.GRAPH
        assert TournamentConfig(memory_mode="markdown").memory_mode == MemoryMode.MARKDOWN
        with pytest.raises(ValidationError):
            TournamentConfig(memory_mode="invalid")  # type: ignore[arg-type]

        setup = TournamentSetupAuditEvent(
            seed=12,
            roster=[
                AgentProfile(id="agent_1", short_name="Alice"),
                AgentProfile(id="agent_2", short_name="Bob"),
            ],
            roles={"agent_1": AgentRole.REGULAR, "agent_2": AgentRole.DOUBLER},
            num_rounds=2,
            interactions_per_encounter=6,
            initial_balance=Decimal("1000.00"),
            idle_decay_rate=Decimal("0.50"),
            num_doublers=1,
        )
        assert setup.memory_mode == MemoryMode.GRAPH

        graph = AgentBeliefGraph(
            agent_id="agent_1",
            verified={
                "agent_2": VerifiedCounterpartyStats(
                    encounters_met=1,
                    sent_count=1,
                    total_sent=Decimal("50.00"),
                    received_count=0,
                    total_received=Decimal("0.00"),
                    net_flow=Decimal("-50.00"),
                    last_round_met=1,
                )
            },
            beliefs={
                "agent_2": OpponentBelief(
                    trust=TrustLevel.LOW,
                    suspected_role=SuspectedRole.REGULAR,
                    note="Did not reciprocate.",
                )
            },
            claims=[],
            strategic_plan="Avoid Bob.",
            next_claim_id=1,
        )
        ev = BeliefUpdateAuditEvent(
            turn=1,
            encounter=1,
            agent="agent_1",
            belief_graph=graph,
            truncated=False,
            prompt_sent="reflection prompt",
            fallback_reason=None,
        )
        adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)
        dumped = adapter.dump_json(ev)
        assert adapter.validate_json(dumped) == ev


class TestLLMConfigAndTokenUsage:
    def test_token_usage_totals_cache_hit_rate_and_addition(self) -> None:
        empty = TokenUsage()
        assert empty.total_tokens == 0
        assert empty.cache_hit_rate == 0.0
        assert empty.calls == 0

        a = TokenUsage(input_tokens=1000, cached_input_tokens=600, output_tokens=200, calls=1)
        b = TokenUsage(input_tokens=1500, cached_input_tokens=900, output_tokens=300, calls=2)
        combined = a + b
        assert combined == TokenUsage(
            input_tokens=2500,
            cached_input_tokens=1500,
            output_tokens=500,
            calls=3,
        )
        assert combined.total_tokens == 3000
        assert combined.cache_hit_rate == pytest.approx(0.6)

        with pytest.raises(ValidationError, match="cached_input_tokens"):
            TokenUsage(input_tokens=100, cached_input_tokens=101, output_tokens=10, calls=1)

    def test_llm_config_validation_and_credentials_rules(self) -> None:
        gemini_cfg = LLMConfig()
        assert gemini_cfg.provider == LLMProvider.GEMINI
        assert gemini_cfg.model == "gemini-3.5-flash-lite"
        assert gemini_cfg.timeout_sec == 60.0
        with pytest.raises(ValueError, match="API key"):
            gemini_cfg.validate_credentials()

        with pytest.raises(ValidationError):
            LLMConfig(provider="anthropic")  # type: ignore[arg-type]

        with pytest.raises(ValidationError, match="base_url"):
            LLMConfig(provider=LLMProvider.OPENAI_COMPATIBLE, model="mistral-small-latest")

        with pytest.raises(ValidationError, match="http://"):
            LLMConfig(
                provider=LLMProvider.OPENAI_COMPATIBLE,
                model="mistral-small-latest",
                base_url="ftp://example.com/v1",
            )

        remote_cfg = LLMConfig(
            provider=LLMProvider.OPENAI_COMPATIBLE,
            model="mistral-small-latest",
            base_url="https://api.mistral.ai/v1/",
            api_key="  ",
            prompt_cache_key="  arena-v1  ",
        )
        assert remote_cfg.base_url == "https://api.mistral.ai/v1"
        assert remote_cfg.api_key is None
        assert remote_cfg.prompt_cache_key == "arena-v1"
        assert "secret-token" not in repr(
            LLMConfig(
                provider=LLMProvider.OPENAI_COMPATIBLE,
                model="mistral-small-latest",
                base_url="https://api.mistral.ai/v1",
                api_key="secret-token",
            )
        )
        with pytest.raises(ValueError, match="API key"):
            remote_cfg.validate_credentials()

        local_cfg = LLMConfig(
            provider=LLMProvider.OPENAI_COMPATIBLE,
            model="qwen3:14b",
            base_url="http://127.0.0.1:11434/v1/",
            api_key=None,
        )
        assert local_cfg.base_url == "http://127.0.0.1:11434/v1"
        local_cfg.validate_credentials()  # Loopback allows omitted API key

        localhost_cfg = LLMConfig(
            provider=LLMProvider.OPENAI_COMPATIBLE,
            model="qwen3:14b",
            base_url="http://localhost:8000/v1",
        )
        localhost_cfg.validate_credentials()

    def test_match_summary_and_tournament_config_include_llm_and_usage_fields(self) -> None:
        cfg = TournamentConfig()
        assert cfg.llm_provider == LLMProvider.GEMINI
        assert TournamentConfig(llm_provider="openai_compatible").llm_provider == (
            LLMProvider.OPENAI_COMPATIBLE
        )

        usage = TokenUsage(input_tokens=4000, cached_input_tokens=2000, output_tokens=500, calls=4)
        summary = MatchSummaryAuditEvent(
            accounts={
                "agent_1": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
                "agent_2": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
            },
            total_transfers=0,
            token_usage=usage,
        )
        adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)
        dumped = adapter.dump_json(summary)
        assert adapter.validate_json(dumped) == summary
