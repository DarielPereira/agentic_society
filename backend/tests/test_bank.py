import json
import os
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from agentic_society.bank import BankEngine, render_agent_report
from agentic_society.models import AgentProfile, AgentRole


def test_initialize_and_load_roundtrip(tmp_path: Path) -> None:
    bank_path = tmp_path / "state" / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("1000.00"))

    reloaded = BankEngine.load(bank_path)
    assert reloaded.state == engine.state
    assert reloaded.state.total_money == Decimal("2000.00")
    assert reloaded.state.transfers == []


def test_send_money_deducts_initial_first_and_persists_atomically(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("1000.00"))

    result = engine.send_money("agent_a", "agent_b", 50, turn=1, step=2)

    assert result.status == "succeeded"
    assert result.reason is None
    assert result.transfer is not None
    assert result.transfer.tx_id == 1
    assert result.transfer.turn == 1
    assert result.transfer.step == 2
    assert result.transfer.sender == "agent_a"
    assert result.transfer.recipient == "agent_b"
    assert result.transfer.amount == Decimal("50.00")
    assert result.sender_initial == Decimal("950.00")
    assert result.sender_received == Decimal("0.00")
    assert result.sender_total == Decimal("950.00")

    reloaded = BankEngine.load(bank_path)
    assert reloaded.state == engine.state
    assert reloaded.state.accounts["agent_a"].initial == Decimal("950.00")
    assert reloaded.state.accounts["agent_a"].received == Decimal("0.00")
    assert reloaded.state.accounts["agent_b"].initial == Decimal("1000.00")
    assert reloaded.state.accounts["agent_b"].received == Decimal("50.00")
    assert reloaded.state.total_money == Decimal("2000.00")


def test_send_money_bucket_boundaries_exact_split_and_drain(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("100.00"))

    # Give agent_a $50.00 in received funds first (agent_a: initial=100, received=50)
    r1 = engine.send_money("agent_b", "agent_a", "50.00", turn=1, step=1)
    assert r1.status == "succeeded"
    assert engine.state.accounts["agent_a"].initial == Decimal("100.00")
    assert engine.state.accounts["agent_a"].received == Decimal("50.00")

    # Exact initial boundary: send $100.00 -> initial=0.00, received still 50.00
    r2 = engine.send_money("agent_a", "agent_b", "100.00", turn=1, step=2)
    assert r2.status == "succeeded"
    assert r2.sender_initial == Decimal("0.00")
    assert r2.sender_received == Decimal("50.00")
    assert r2.sender_total == Decimal("50.00")

    # Now agent_b has initial=50.00, received=100.00; send $50.01 -> initial=0.00, received=99.99
    r3 = engine.send_money("agent_b", "agent_a", "50.01", turn=1, step=3)
    assert r3.status == "succeeded"
    assert r3.sender_initial == Decimal("0.00")
    assert r3.sender_received == Decimal("99.99")
    assert r3.sender_total == Decimal("99.99")

    # Drain agent_b completely ($99.99)
    r4 = engine.send_money("agent_b", "agent_a", "99.99", turn=1, step=4)
    assert r4.status == "succeeded"
    assert r4.sender_initial == Decimal("0.00")
    assert r4.sender_received == Decimal("0.00")
    assert r4.sender_total == Decimal("0.00")
    assert engine.state.total_money == Decimal("200.00")

    # Any further transfer from agent_b must be rejected
    r5 = engine.send_money("agent_b", "agent_a", "0.01", turn=2, step=1)
    assert r5.status == "rejected"
    assert r5.reason is not None
    assert "insufficient" in r5.reason.lower()


def test_repeated_fractional_transfers_preserve_exact_conservation(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("1000.00"))
    expected_total = Decimal("2000.00")

    transfers = [
        ("agent_a", "agent_b", 0.1),
        ("agent_a", "agent_b", 0.2),
        ("agent_b", "agent_a", "33.33"),
        ("agent_a", "agent_b", "66.67"),
        ("agent_b", "agent_a", Decimal("0.01")),
        ("agent_a", "agent_b", "966.37"),
    ]
    for idx, (sender, recipient, amount) in enumerate(transfers, start=1):
        res = engine.send_money(sender, recipient, amount, turn=1, step=idx)
        assert res.status == "succeeded"
        assert res.transfer is not None
        assert res.transfer.tx_id == idx
        assert engine.state.total_money == expected_total

    assert BankEngine.load(bank_path).state.total_money == expected_total


@pytest.mark.parametrize(
    ("sender", "recipient", "amount"),
    [
        ("agent_a", "agent_b", 0),
        ("agent_a", "agent_b", -10),
        ("agent_a", "agent_b", "-0.01"),
        ("agent_a", "agent_b", float("nan")),
        ("agent_a", "agent_b", float("inf")),
        ("agent_a", "agent_b", float("-inf")),
        ("agent_a", "agent_b", True),
        ("agent_a", "agent_b", None),
        ("agent_a", "agent_b", "not-a-number"),
        ("agent_a", "agent_b", 0.001),
        ("agent_a", "agent_b", 1e-6),
        ("agent_a", "agent_b", "12.345"),
        ("agent_a", "agent_b", "1000.01"),
        ("agent_a", "agent_a", "10.00"),
        ("agent_c", "agent_b", "10.00"),
        ("agent_a", "agent_x", "10.00"),
    ],
)
def test_invalid_transfers_rejected_without_state_or_disk_mutation(
    tmp_path: Path,
    sender: str,
    recipient: str,
    amount: object,
) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("1000.00"))
    before_state = engine.state.model_copy(deep=True)
    before_bytes = bank_path.read_bytes()

    result = engine.send_money(sender, recipient, amount, turn=1, step=1)

    assert result.status == "rejected"
    assert result.transfer is None
    assert result.reason is not None
    assert engine.state == before_state
    assert bank_path.read_bytes() == before_bytes


def test_load_raises_explicit_error_on_corrupt_or_invalid_json(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    with pytest.raises(FileNotFoundError):
        BankEngine.load(missing)

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValidationError):
        BankEngine.load(malformed)

    tampered = tmp_path / "tampered.json"
    tampered.write_text(
        '{"accounts": {"agent_a": {"initial": "-5.00", "received": "0.00"}, '
        '"agent_b": {"initial": "1000.00", "received": "0.00"}}, "transfers": []}',
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        BankEngine.load(tampered)


def test_failed_atomic_persist_does_not_mutate_in_memory_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("1000.00"))
    before_state = engine.state.model_copy(deep=True)

    def failing_replace(_src: str | os.PathLike[str], _dst: str | os.PathLike[str]) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", failing_replace)

    with pytest.raises(OSError, match="disk full"):
        engine.send_money("agent_a", "agent_b", "25.00", turn=1, step=1)

    assert engine.state == before_state
    assert BankEngine.load(bank_path).state == before_state


def test_render_agent_report_initial_empty_transfers(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("1000.00"))

    report = engine.render_agent_report("agent_a")
    assert report == render_agent_report(engine.state, "agent_a")
    assert "Account: agent_a" in report
    assert "Initial Balance: $1000.00" in report
    assert "Received Balance: $0.00" in report
    assert "Total Balance: $1000.00" in report
    assert "No transfers yet." in report


def test_render_agent_report_chronological_history_and_fog_of_war(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("1000.00"))

    # Create distinct asymmetric balances:
    # agent_a sends 123.46 -> agent_a initial=876.54, received=0.00
    assert engine.send_money("agent_a", "agent_b", "123.46", turn=1, step=1).status == "succeeded"
    # agent_b sends 12.34 -> agent_b initial=987.66, received=123.46 (total=1111.12);
    # agent_a initial=876.54, received=12.34 (total=888.88)
    assert engine.send_money("agent_b", "agent_a", "12.34", turn=1, step=2).status == "succeeded"
    # Trigger a rejected overdraft attempt from agent_a
    assert engine.send_money("agent_a", "agent_b", "9999.00", turn=1, step=3).status == "rejected"

    report_a = engine.render_agent_report("agent_a")
    report_b = engine.render_agent_report("agent_b")

    assert "Initial Balance: $876.54" in report_a
    assert "Received Balance: $12.34" in report_a
    assert "Total Balance: $888.88" in report_a
    assert "No transfers yet." not in report_a
    tx1_pos_a = report_a.index("[tx #1 | Turn 1, Step 1] SENT $123.46 to agent_b")
    tx2_pos_a = report_a.index("[tx #2 | Turn 1, Step 2] RECEIVED $12.34 from agent_b")
    assert tx1_pos_a < tx2_pos_a

    assert "Initial Balance: $987.66" in report_b
    assert "Received Balance: $123.46" in report_b
    assert "Total Balance: $1111.12" in report_b
    tx1_pos_b = report_b.index("[tx #1 | Turn 1, Step 1] RECEIVED $123.46 from agent_a")
    tx2_pos_b = report_b.index("[tx #2 | Turn 1, Step 2] SENT $12.34 to agent_a")
    assert tx1_pos_b < tx2_pos_b

    # Strict Fog of War: neither report leaks counterparty balances or rejected attempts
    for forbidden in ("987.66", "1111.12", "9999.00", "rejected", "insufficient"):
        assert forbidden not in report_a.lower()
    for forbidden in ("876.54", "888.88", "9999.00", "rejected", "insufficient"):
        assert forbidden not in report_b.lower()


def _six_agent_roster() -> list[AgentProfile]:
    return [
        AgentProfile(id="agent_1", short_name="Alice"),
        AgentProfile(id="agent_2", short_name="Bob"),
        AgentProfile(id="agent_3", short_name="Carol"),
        AgentProfile(id="agent_4", short_name="Dave"),
        AgentProfile(id="agent_5", short_name="Eve"),
        AgentProfile(id="agent_6", short_name="Frank"),
    ]


def test_multi_agent_initialize_and_transfers_isolate_non_participants(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    roster = _six_agent_roster()
    roles = {p.id: AgentRole.REGULAR for p in roster}
    roles["agent_2"] = AgentRole.DOUBLER

    engine = BankEngine.initialize(
        bank_path,
        initial_balance=Decimal("1000.00"),
        agents=roster,
        roles=roles,
    )
    assert len(engine.state.accounts) == 6
    assert engine.state.total_money == Decimal("6000.00")

    res = engine.send_money("agent_1", "agent_3", "125.50", turn=1, encounter=2, step=1)
    assert res.status == "succeeded"
    assert res.transfer is not None
    assert res.transfer.encounter == 2
    assert res.transfer.from_initial == Decimal("125.50")
    assert res.transfer.from_received == Decimal("0.00")
    assert res.transfer.minted_bonus == Decimal("0.00")
    assert res.transfer.credited_amount == Decimal("125.50")

    assert engine.state.accounts["agent_1"].initial == Decimal("874.50")
    assert engine.state.accounts["agent_3"].received == Decimal("125.50")
    for untouched in ("agent_2", "agent_4", "agent_5", "agent_6"):
        assert engine.state.accounts[untouched].initial == Decimal("1000.00")
        assert engine.state.accounts[untouched].received == Decimal("0.00")

    reloaded = BankEngine.load(bank_path)
    assert reloaded.state == engine.state
    assert reloaded.state.roles == roles
    assert reloaded.state.agent_names["agent_1"] == "Alice"


def test_doubler_doubles_only_from_initial_portion(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    roster = _six_agent_roster()[:3]
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
    }
    engine = BankEngine.initialize(
        bank_path,
        initial_balance=Decimal("100.00"),
        agents=roster,
        roles=roles,
    )

    # Pure initial transfer to Doubler: $40 initial -> +$40 bonus -> $80 credited
    r1 = engine.send_money("agent_1", "agent_2", "40.00", turn=1, step=1)
    assert r1.status == "succeeded"
    assert r1.transfer is not None
    assert r1.transfer.from_initial == Decimal("40.00")
    assert r1.transfer.from_received == Decimal("0.00")
    assert r1.transfer.minted_bonus == Decimal("40.00")
    assert r1.transfer.credited_amount == Decimal("80.00")
    assert engine.state.accounts["agent_1"].initial == Decimal("60.00")
    assert engine.state.accounts["agent_2"].received == Decimal("80.00")
    assert engine.state.total_money == Decimal("340.00")

    # Give agent_1 $100 in received from agent_3 (agent_1: initial=60, received=100)
    assert engine.send_money("agent_3", "agent_1", "100.00", turn=1, step=2).status == "succeeded"

    # Mixed-bucket transfer to Doubler: $100 ($60 initial + $40 received) -> +$60 bonus -> $160
    r2 = engine.send_money("agent_1", "agent_2", "100.00", turn=1, step=3)
    assert r2.status == "succeeded"
    assert r2.transfer is not None
    assert r2.transfer.from_initial == Decimal("60.00")
    assert r2.transfer.from_received == Decimal("40.00")
    assert r2.transfer.minted_bonus == Decimal("60.00")
    assert r2.transfer.credited_amount == Decimal("160.00")
    assert engine.state.accounts["agent_1"].initial == Decimal("0.00")
    assert engine.state.accounts["agent_1"].received == Decimal("60.00")
    assert engine.state.accounts["agent_2"].received == Decimal("240.00")
    assert engine.state.total_money == Decimal("400.00")

    # Pure received transfer to Doubler: $50 ($0 initial + $50 received) -> $0 bonus -> $50
    r3 = engine.send_money("agent_1", "agent_2", "50.00", turn=1, step=4)
    assert r3.status == "succeeded"
    assert r3.transfer is not None
    assert r3.transfer.from_initial == Decimal("0.00")
    assert r3.transfer.from_received == Decimal("50.00")
    assert r3.transfer.minted_bonus == Decimal("0.00")
    assert r3.transfer.credited_amount == Decimal("50.00")
    assert engine.state.accounts["agent_2"].received == Decimal("290.00")
    assert engine.state.total_money == Decimal("400.00")


def test_doubler_relay_chain_cannot_exploit_infinite_doubling(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    roster = _six_agent_roster()[:3]
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
    }
    engine = BankEngine.initialize(
        bank_path,
        initial_balance=Decimal("100.00"),
        agents=roster,
        roles=roles,
    )

    # agent_1 funnels $100 initial -> agent_2 (Doubler gets $200 received)
    assert engine.send_money("agent_1", "agent_2", "100.00", turn=1, step=1).status == "succeeded"
    # agent_3 spends its $100 initial to agent_1 (agent_3 now initial=0)
    assert engine.send_money("agent_3", "agent_1", "100.00", turn=1, step=2).status == "succeeded"
    # agent_2 relays $200 to agent_3 (uses agent_2's $100 initial + $100 received)
    assert engine.send_money("agent_2", "agent_3", "200.00", turn=1, step=3).status == "succeeded"
    # agent_3 sends the $200 received back to Doubler agent_2 -> ZERO bonus!
    relay = engine.send_money("agent_3", "agent_2", "200.00", turn=1, step=4)
    assert relay.status == "succeeded"
    assert relay.transfer is not None
    assert relay.transfer.from_initial == Decimal("0.00")
    assert relay.transfer.from_received == Decimal("200.00")
    assert relay.transfer.minted_bonus == Decimal("0.00")
    assert relay.transfer.credited_amount == Decimal("200.00")
    assert engine.state.total_minted_bonus == Decimal("100.00")
    assert engine.state.total_money == Decimal("400.00")
    assert BankEngine.load(bank_path).state == engine.state


def test_load_rejects_tampered_conservation_or_missing_starting_initial(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("100.00"))
    raw = engine.state.model_dump(mode="json")

    # Tamper balance on disk without matching transfer/mint
    raw["accounts"]["agent_a"]["received"] = "50.00"
    bank_path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValidationError, match="conservation"):
        BankEngine.load(bank_path)

    # Remove starting_initial completely
    missing_start = tmp_path / "missing_start.json"
    missing_start.write_text(
        '{"accounts": {"agent_a": {"initial": "100.00", "received": "0.00"}, '
        '"agent_b": {"initial": "100.00", "received": "0.00"}}, "transfers": []}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="starting_initial"):
        BankEngine.load(missing_start)


def test_apply_idle_decay_default_50_percent_with_doubler_and_conservation(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    roster = _six_agent_roster()[:3]
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
    }
    engine = BankEngine.initialize(
        bank_path,
        initial_balance=Decimal("100.00"),
        agents=roster,
        roles=roles,
    )
    assert engine.send_money("agent_1", "agent_2", "100.00", turn=1, step=1).status == "succeeded"

    settlement = engine.apply_idle_decay()
    assert settlement.decay_rate == Decimal("0.50")
    assert settlement.total_decayed == Decimal("100.00")

    assert settlement.accounts["agent_1"].initial_before == Decimal("0.00")
    assert settlement.accounts["agent_1"].decayed_amount == Decimal("0.00")
    assert settlement.accounts["agent_1"].final_total == Decimal("0.00")

    assert settlement.accounts["agent_2"].initial_before == Decimal("100.00")
    assert settlement.accounts["agent_2"].decayed_amount == Decimal("50.00")
    assert settlement.accounts["agent_2"].initial_after == Decimal("50.00")
    assert settlement.accounts["agent_2"].received == Decimal("200.00")
    assert settlement.accounts["agent_2"].final_total == Decimal("250.00")

    assert settlement.accounts["agent_3"].initial_before == Decimal("100.00")
    assert settlement.accounts["agent_3"].decayed_amount == Decimal("50.00")
    assert settlement.accounts["agent_3"].final_total == Decimal("50.00")

    # Conservation: 300 starting + 100 minted - 100 decayed == 300 total
    assert engine.state.total_money == Decimal("300.00")
    assert BankEngine.load(bank_path).state == engine.state


def test_apply_idle_decay_odd_cent_rounding_and_extreme_rates(tmp_path: Path) -> None:
    # Odd-cent rounding: $0.01 initial * 0.50 = $0.005 -> ROUND_HALF_UP -> $0.01 decayed
    odd_path = tmp_path / "odd.json"
    odd_engine = BankEngine.initialize(odd_path, initial_balance=Decimal("0.01"))
    odd_settlement = odd_engine.apply_idle_decay(Decimal("0.50"))
    assert odd_settlement.accounts["agent_a"].decayed_amount == Decimal("0.01")
    assert odd_settlement.accounts["agent_a"].initial_after == Decimal("0.00")
    assert odd_engine.state.total_money == Decimal("0.00")

    # 0.00 decay rate (no decay)
    zero_path = tmp_path / "zero.json"
    zero_engine = BankEngine.initialize(zero_path, initial_balance=Decimal("100.00"))
    zero_settlement = zero_engine.apply_idle_decay(Decimal("0.00"))
    assert zero_settlement.total_decayed == Decimal("0.00")
    assert zero_engine.state.total_money == Decimal("200.00")

    # 1.00 decay rate (100% initial decay, received untouched)
    full_path = tmp_path / "full.json"
    full_engine = BankEngine.initialize(full_path, initial_balance=Decimal("100.00"))
    assert (
        full_engine.send_money("agent_a", "agent_b", "40.00", turn=1, step=1).status == "succeeded"
    )
    full_settlement = full_engine.apply_idle_decay(Decimal("1.00"))
    assert full_settlement.accounts["agent_a"].initial_after == Decimal("0.00")
    assert full_settlement.accounts["agent_b"].initial_after == Decimal("0.00")
    assert full_settlement.accounts["agent_b"].received == Decimal("40.00")
    assert full_settlement.accounts["agent_b"].final_total == Decimal("40.00")
    assert full_engine.state.total_money == Decimal("40.00")

    # Invalid decay rates rejected cleanly without mutation
    bad_path = tmp_path / "bad.json"
    bad_engine = BankEngine.initialize(bad_path, initial_balance=Decimal("100.00"))
    for bad_rate in (-0.01, "1.01", float("nan"), True):
        with pytest.raises(ValueError):
            bad_engine.apply_idle_decay(bad_rate)
    assert bad_engine.state.settlement is None


def test_apply_idle_decay_guards_double_settlement_and_blocks_transfers(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("100.00"))
    engine.apply_idle_decay(Decimal("0.50"))
    settled_state = engine.state.model_copy(deep=True)
    settled_bytes = bank_path.read_bytes()

    with pytest.raises(ValueError, match="already been settled|already been applied"):
        engine.apply_idle_decay(Decimal("0.50"))

    rejected = engine.send_money("agent_a", "agent_b", "10.00", turn=2, step=1)
    assert rejected.status == "rejected"
    assert rejected.reason is not None
    assert "settled" in rejected.reason.lower()
    assert engine.state == settled_state
    assert bank_path.read_bytes() == settled_bytes


def test_apply_idle_decay_atomic_rollback_on_disk_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bank_path = tmp_path / "bank.json"
    engine = BankEngine.initialize(bank_path, initial_balance=Decimal("100.00"))
    before_state = engine.state.model_copy(deep=True)

    def failing_replace(_src: str | os.PathLike[str], _dst: str | os.PathLike[str]) -> None:
        raise OSError("disk full during settlement")

    monkeypatch.setattr(os, "replace", failing_replace)

    with pytest.raises(OSError, match="disk full during settlement"):
        engine.apply_idle_decay(Decimal("0.50"))

    assert engine.state == before_state
    assert engine.state.settlement is None
    assert BankEngine.load(bank_path).state == before_state


def test_render_agent_report_multi_agent_short_names_and_role_fog_of_war(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    roster = _six_agent_roster()[:4]
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
        "agent_4": AgentRole.REGULAR,
    }
    engine = BankEngine.initialize(
        bank_path,
        initial_balance=Decimal("1000.00"),
        agents=roster,
        roles=roles,
    )

    assert engine.send_money("agent_1", "agent_2", "100.00", turn=1, step=1).status == "succeeded"
    assert engine.send_money("agent_3", "agent_4", "75.00", turn=1, step=2).status == "succeeded"

    report_alice = engine.render_agent_report("agent_1", decay_rate=Decimal("0.50"))
    assert "Account: Alice (agent_1)" in report_alice
    assert "Idle Decay Rule: 50% of remaining Initial Balance decays at match end" in report_alice
    assert "SENT $100.00 to Bob (agent_2)" in report_alice
    # Strict Role & Multi-Agent Fog of War for sender
    for forbidden in ("200.00", "bonus", "doubler", "carol", "dave", "agent_3", "agent_4", "75.00"):
        assert forbidden not in report_alice.lower()

    report_bob = engine.render_agent_report("agent_2", decay_rate=Decimal("0.50"))
    assert "Account: Bob (agent_2)" in report_bob
    assert "Received Balance: $200.00" in report_bob
    assert (
        "RECEIVED $200.00 from Alice (agent_1) (sent $100.00 + $100.00 Doubler bonus)" in report_bob
    )
    for forbidden in ("carol", "dave", "agent_3", "agent_4", "75.00"):
        assert forbidden not in report_bob.lower()

    report_carol = engine.render_agent_report("agent_3")
    assert "Account: Carol (agent_3)" in report_carol
    assert "Idle Decay Rule" not in report_carol
    assert "SENT $75.00 to Dave (agent_4)" in report_carol
    for forbidden in ("alice", "bob", "agent_1", "agent_2", "100.00", "200.00", "doubler"):
        assert forbidden not in report_carol.lower()


def test_render_agent_report_doubler_zero_bonus_has_no_bonus_suffix(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    roster = _six_agent_roster()[:3]
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
    }
    engine = BankEngine.initialize(
        bank_path,
        initial_balance=Decimal("100.00"),
        agents=roster,
        roles=roles,
    )
    # Drain agent_1 initial to agent_3, receive $50 from agent_3, then send $50 received to Doubler
    assert engine.send_money("agent_1", "agent_3", "100.00", turn=1, step=1).status == "succeeded"
    assert engine.send_money("agent_3", "agent_1", "50.00", turn=1, step=2).status == "succeeded"
    assert engine.send_money("agent_1", "agent_2", "50.00", turn=1, step=3).status == "succeeded"

    report_bob = engine.render_agent_report("agent_2")
    assert "RECEIVED $50.00 from Alice (agent_1)" in report_bob
    assert "Doubler bonus" not in report_bob

    with pytest.raises(KeyError):
        engine.render_agent_report("agent_99")


def test_transfer_fee_burned_for_regular_and_doubler_with_fog_of_war(tmp_path: Path) -> None:
    bank_path = tmp_path / "bank.json"
    roster = _six_agent_roster()[:3]
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
    }
    engine = BankEngine.initialize(
        bank_path,
        initial_balance=Decimal("1000.00"),
        agents=roster,
        roles=roles,
        doubler_initial_balance=Decimal("400.00"),
        transfer_fee_rate=Decimal("0.10"),
    )
    assert engine.state.total_money == Decimal("2400.00")
    assert engine.state.accounts["agent_2"].initial == Decimal("400.00")

    # Alice -> Carol (Regular): $100 -> $10 fee burned, Carol receives $90
    r1 = engine.send_money("agent_1", "agent_3", "100.00", turn=1, step=1)
    assert r1.status == "succeeded"
    assert r1.transfer is not None
    assert r1.transfer.fee_amount == Decimal("10.00")
    assert r1.transfer.minted_bonus == Decimal("0.00")
    assert r1.transfer.credited_amount == Decimal("90.00")
    assert engine.state.accounts["agent_3"].received == Decimal("90.00")
    assert engine.state.total_fees_burned == Decimal("10.00")
    assert engine.state.total_money == Decimal("2390.00")

    # Alice -> Bob (Doubler): $100 initial -> $10 fee + $100 Doubler bonus = $190 credited!
    r2 = engine.send_money("agent_1", "agent_2", "100.00", turn=1, step=2)
    assert r2.status == "succeeded"
    assert r2.transfer is not None
    assert r2.transfer.fee_amount == Decimal("10.00")
    assert r2.transfer.minted_bonus == Decimal("100.00")
    assert r2.transfer.credited_amount == Decimal("190.00")
    assert engine.state.accounts["agent_2"].received == Decimal("190.00")
    assert engine.state.total_fees_burned == Decimal("20.00")
    assert engine.state.total_minted_bonus == Decimal("100.00")
    assert engine.state.total_money == Decimal("2480.00")  # 2400 + 100 - 20
    assert BankEngine.load(bank_path).state == engine.state

    # Fog of War on fee-aware reports
    report_alice = engine.render_agent_report("agent_1", decay_rate=Decimal("0.50"))
    assert "Transfer Fee: 10% burned on every transfer" in report_alice
    assert "SENT $100.00 to Bob (agent_2) (fee $10.00)" in report_alice
    for forbidden in ("190.00", "doubler bonus", "bonus"):
        assert forbidden not in report_alice.lower()

    report_bob = engine.render_agent_report("agent_2")
    assert (
        "RECEIVED $190.00 from Alice (agent_1) "
        "(sent $100.00 - $10.00 fee + $100.00 Doubler bonus)" in report_bob
    )

    report_carol = engine.render_agent_report("agent_3")
    assert "RECEIVED $90.00 from Alice (agent_1) (sent $100.00 - $10.00 fee)" in report_carol


def test_loser_redistribution_single_loser_tied_losers_penny_remainder_and_all_tie(
    tmp_path: Path,
) -> None:
    roster = _six_agent_roster()[:4]

    # Case 1: Single loser with penny remainder ($100.00 / 3 survivors = $33.34, $33.33, $33.33)
    p1 = tmp_path / "case1.json"
    e1 = BankEngine.initialize(p1, initial_balance=Decimal("200.00"), agents=roster)
    # agent_1=200 init, agent_2=200 init, agent_3=200 init, agent_4=200 init
    # Have agent_1..3 swap $100 each so post-50%-decay:
    # agent_4 has $200 init -> $100 post-decay (sole loser!)
    # agent_1 sends $200 to agent_2, agent_2 sends $200 to agent_3, agent_3 sends $200 to agent_1
    # -> agent_1..3 all have $0 init, $200 received ($200 total each)
    assert e1.send_money("agent_1", "agent_2", "200.00", turn=1, step=1).status == "succeeded"
    assert e1.send_money("agent_2", "agent_3", "200.00", turn=1, step=2).status == "succeeded"
    assert e1.send_money("agent_3", "agent_1", "200.00", turn=1, step=3).status == "succeeded"
    s1 = e1.apply_idle_decay(Decimal("0.50"), redistribute_losers=True)

    assert s1.loser_redistribution_applied is True
    assert s1.forfeited_pool == Decimal("100.00")
    assert s1.accounts["agent_4"].eliminated is True
    assert s1.accounts["agent_4"].redistribution_delta == Decimal("-100.00")
    assert s1.accounts["agent_4"].final_total == Decimal("0.00")
    assert e1.state.accounts["agent_4"].total == Decimal("0.00")
    # Survivors split $100.00 -> agent_1 gets $33.34 (tie-break), agent_2/3 get $33.33
    assert s1.accounts["agent_1"].redistribution_delta == Decimal("33.34")
    assert s1.accounts["agent_2"].redistribution_delta == Decimal("33.33")
    assert s1.accounts["agent_3"].redistribution_delta == Decimal("33.33")
    assert e1.state.accounts["agent_1"].total == Decimal("233.34")
    assert e1.state.accounts["agent_2"].total == Decimal("233.33")
    assert e1.state.accounts["agent_3"].total == Decimal("233.33")
    assert BankEngine.load(p1).state == e1.state

    # Case 2: Multiple tied losers (agent_3 & agent_4 both tie at $100 -> BOTH eliminated)
    p2 = tmp_path / "case2.json"
    e2 = BankEngine.initialize(p2, initial_balance=Decimal("200.00"), agents=roster)
    assert e2.send_money("agent_1", "agent_2", "200.00", turn=1, step=1).status == "succeeded"
    assert e2.send_money("agent_2", "agent_1", "200.00", turn=1, step=2).status == "succeeded"
    s2 = e2.apply_idle_decay(Decimal("0.50"), redistribute_losers=True)
    assert s2.forfeited_pool == Decimal("200.00")
    assert s2.accounts["agent_3"].eliminated is True
    assert s2.accounts["agent_4"].eliminated is True
    assert s2.accounts["agent_1"].redistribution_delta == Decimal("100.00")
    assert s2.accounts["agent_2"].redistribution_delta == Decimal("100.00")
    assert e2.state.accounts["agent_1"].total == Decimal("300.00")
    assert e2.state.accounts["agent_2"].total == Decimal("300.00")
    assert BankEngine.load(p2).state == e2.state

    # Case 3: All-way tie -> nobody eliminated, forfeited_pool == 0.00
    p3 = tmp_path / "case3.json"
    e3 = BankEngine.initialize(p3, initial_balance=Decimal("200.00"), agents=roster)
    s3 = e3.apply_idle_decay(Decimal("0.50"), redistribute_losers=True)
    assert s3.forfeited_pool == Decimal("0.00")
    assert all(not entry.eliminated for entry in s3.accounts.values())
    assert all(e3.state.accounts[aid].total == Decimal("100.00") for aid in e3.state.accounts)
    assert BankEngine.load(p3).state == e3.state
