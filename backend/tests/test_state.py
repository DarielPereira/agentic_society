import json
import os
from decimal import Decimal
from pathlib import Path

import pytest

from agentic_society.models import BankState
from agentic_society.state import StatePaths, atomic_write_text, initialize_match_state


def test_state_paths_resolution(tmp_path: Path) -> None:
    paths = StatePaths.from_dir(tmp_path / "state")
    assert paths.bank_file == tmp_path / "state" / "bank.json"
    assert paths.current_turn_file == tmp_path / "state" / "current_turn.json"
    assert paths.memory_a_file == tmp_path / "state" / "memory_a.md"
    assert paths.memory_b_file == tmp_path / "state" / "memory_b.md"
    assert paths.audit_file == tmp_path / "state" / "match_audit.jsonl"
    assert paths.memory_file_for("agent_a") == paths.memory_a_file
    assert paths.memory_file_for("agent_b") == paths.memory_b_file


def test_initialize_match_state_creates_nested_dir_and_files(tmp_path: Path) -> None:
    state_dir = tmp_path / "nested" / "run" / "state"
    paths = initialize_match_state(state_dir, initial_balance=Decimal("1000.00"))

    bank = BankState.model_validate_json(paths.bank_file.read_text(encoding="utf-8"))
    assert bank.accounts["agent_a"].initial == Decimal("1000.00")
    assert bank.accounts["agent_a"].received == Decimal("0.00")
    assert bank.accounts["agent_b"].initial == Decimal("1000.00")
    assert bank.accounts["agent_b"].received == Decimal("0.00")
    assert bank.transfers == []

    assert json.loads(paths.current_turn_file.read_text(encoding="utf-8")) == []
    assert paths.memory_a_file.read_text(encoding="utf-8") == ""
    assert paths.memory_b_file.read_text(encoding="utf-8") == ""
    assert paths.audit_file.read_text(encoding="utf-8") == ""


def test_initialize_match_state_resets_existing_files(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    paths = initialize_match_state(state_dir, initial_balance=Decimal("500.00"))

    paths.current_turn_file.write_text('[{"turn": 1}]', encoding="utf-8")
    paths.memory_a_file.write_text("Old memory A", encoding="utf-8")
    paths.memory_b_file.write_text("Old memory B", encoding="utf-8")
    paths.audit_file.write_text('{"event_type": "old"}\n', encoding="utf-8")

    initialize_match_state(state_dir, initial_balance=Decimal("750.25"))

    bank = BankState.model_validate_json(paths.bank_file.read_text(encoding="utf-8"))
    assert bank.accounts["agent_a"].initial == Decimal("750.25")
    assert bank.accounts["agent_b"].initial == Decimal("750.25")
    assert json.loads(paths.current_turn_file.read_text(encoding="utf-8")) == []
    assert paths.memory_a_file.read_text(encoding="utf-8") == ""
    assert paths.memory_b_file.read_text(encoding="utf-8") == ""
    assert paths.audit_file.read_text(encoding="utf-8") == ""


def test_initialize_match_state_rejects_invalid_initial_balance(tmp_path: Path) -> None:
    state_dir = tmp_path / "invalid_state"
    for bad in (Decimal("0.00"), Decimal("-10.00"), Decimal("10.125")):
        with pytest.raises(ValueError):
            initialize_match_state(state_dir, initial_balance=bad)
    assert not state_dir.exists()


def test_atomic_write_text_leaves_no_temp_files(tmp_path: Path) -> None:
    target = tmp_path / "sub" / "data.json"
    atomic_write_text(target, '{"ok": true}\n')

    assert target.read_text(encoding="utf-8") == '{"ok": true}\n'
    assert [p.name for p in target.parent.iterdir()] == ["data.json"]


def test_atomic_write_text_preserves_original_and_cleans_temp_on_replace_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "bank.json"
    target.write_text("ORIGINAL", encoding="utf-8")

    def failing_replace(_src: str | os.PathLike[str], _dst: str | os.PathLike[str]) -> None:
        raise OSError("Simulated disk replace failure")

    monkeypatch.setattr(os, "replace", failing_replace)

    with pytest.raises(OSError, match="Simulated disk replace failure"):
        atomic_write_text(target, "CORRUPT_NEW")

    assert target.read_text(encoding="utf-8") == "ORIGINAL"
    assert [p.name for p in tmp_path.iterdir()] == ["bank.json"]
