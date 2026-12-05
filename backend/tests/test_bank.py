import os
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from agentic_society.bank import BankEngine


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
