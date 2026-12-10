import json
import os
from decimal import Decimal
from pathlib import Path

import pytest

from agentic_society.models import AgentProfile, AgentRole, BankState
from agentic_society.state import (
    StatePaths,
    atomic_write_text,
    initialize_match_state,
    load_belief_graph,
    load_roster,
    save_belief_graph,
)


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


def test_load_roster_valid_manifest(tmp_path: Path) -> None:
    roster_path = tmp_path / "roster.json"
    entries = [
        {"id": "agent_1", "short_name": "Alice"},
        {"id": "agent_2", "short_name": "Bob", "prompt_file": "custom/bob.md"},
        {"id": "agent_3", "short_name": "Carol"},
        {"id": "agent_4", "short_name": "Dave"},
        {"id": "agent_5", "short_name": "Eve"},
        {"id": "agent_6", "short_name": "Frank"},
    ]
    roster_path.write_text(json.dumps(entries), encoding="utf-8")

    roster = load_roster(roster_path)
    assert len(roster) == 6
    assert roster[0] == AgentProfile(id="agent_1", short_name="Alice")
    assert roster[0].resolved_prompt_file == "agents/agent_1.md"
    assert roster[1].resolved_prompt_file == "custom/bob.md"


@pytest.mark.parametrize(
    "payload",
    [
        "{not json",
        '{"id": "agent_1"}',
        json.dumps([{"id": "agent_1", "short_name": "Alice"}]),
        json.dumps([{"id": f"agent_{i}", "short_name": f"Agent{i}"} for i in range(1, 12)]),
        json.dumps(
            [
                {"id": "agent_1", "short_name": "Alice"},
                {"id": "agent_1", "short_name": "Bob"},
            ]
        ),
        json.dumps(
            [
                {"id": "agent_1", "short_name": "Alice"},
                {"id": "agent_2", "short_name": "alice"},
            ]
        ),
        json.dumps(
            [
                {"id": "../bad", "short_name": "Alice"},
                {"id": "agent_2", "short_name": "Bob"},
            ]
        ),
    ],
)
def test_load_roster_rejects_invalid_manifests(tmp_path: Path, payload: str) -> None:
    roster_path = tmp_path / "roster.json"
    roster_path.write_text(payload, encoding="utf-8")
    with pytest.raises(ValueError):
        load_roster(roster_path)


def test_load_roster_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_roster(tmp_path / "missing.json")


def test_multi_agent_state_paths_and_initialize_with_stale_cleanup(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    roster = [
        AgentProfile(id="agent_1", short_name="Alice"),
        AgentProfile(id="agent_2", short_name="Bob"),
        AgentProfile(id="agent_3", short_name="Carol"),
        AgentProfile(id="agent_4", short_name="Dave"),
    ]
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
        "agent_4": AgentRole.REGULAR,
    }
    paths = initialize_match_state(
        state_dir,
        initial_balance=Decimal("1000.00"),
        agents=roster,
        roles=roles,
    )

    assert paths.memories_dir == state_dir / "memories"
    assert paths.current_encounter_file == state_dir / "current_encounter.json"
    assert json.loads(paths.current_encounter_file.read_text(encoding="utf-8")) == []
    assert paths.audit_file.read_text(encoding="utf-8") == ""

    bank = BankState.model_validate_json(paths.bank_file.read_text(encoding="utf-8"))
    assert list(bank.accounts.keys()) == ["agent_1", "agent_2", "agent_3", "agent_4"]
    assert bank.roles == roles
    assert bank.agent_names == {
        "agent_1": "Alice",
        "agent_2": "Bob",
        "agent_3": "Carol",
        "agent_4": "Dave",
    }
    assert bank.starting_initial == {
        "agent_1": Decimal("1000.00"),
        "agent_2": Decimal("1000.00"),
        "agent_3": Decimal("1000.00"),
        "agent_4": Decimal("1000.00"),
    }

    for agent in roster:
        mem_file = paths.memory_file_for(agent.id)
        assert mem_file == state_dir / "memories" / f"{agent.id}.md"
        assert mem_file.read_text(encoding="utf-8") == ""

    with pytest.raises(KeyError):
        paths.memory_file_for("unknown_agent")

    # Populate old memories, then re-initialize with a smaller 2-agent roster
    paths.memory_file_for("agent_1").write_text("stale 1", encoding="utf-8")
    paths.memory_file_for("agent_4").write_text("stale 4", encoding="utf-8")

    smaller_paths = initialize_match_state(
        state_dir,
        initial_balance=Decimal("500.00"),
        agents=roster[:2],
    )
    assert smaller_paths.memory_file_for("agent_1").read_text(encoding="utf-8") == ""
    assert smaller_paths.memory_file_for("agent_2").read_text(encoding="utf-8") == ""
    assert sorted(p.name for p in smaller_paths.memories_dir.iterdir()) == [
        "agent_1.md",
        "agent_2.md",
    ]


def test_initialize_multi_agent_validates_before_creating_state_dir(tmp_path: Path) -> None:
    state_dir = tmp_path / "never_created"
    roster = [
        AgentProfile(id="agent_1", short_name="Alice"),
        AgentProfile(id="agent_2", short_name="Bob"),
    ]
    with pytest.raises(ValueError):
        initialize_match_state(
            state_dir,
            initial_balance=Decimal("1000.00"),
            agents=roster,
            roles={"agent_1": AgentRole.DOUBLER},
        )
    assert not state_dir.exists()


def test_initialize_match_state_role_based_doubler_capital_and_fee_rate(tmp_path: Path) -> None:
    state_dir = tmp_path / "state_v021"
    roster = [
        AgentProfile(id="agent_1", short_name="Alice"),
        AgentProfile(id="agent_2", short_name="Bob"),
        AgentProfile(id="agent_3", short_name="Carol"),
    ]
    roles = {
        "agent_1": AgentRole.REGULAR,
        "agent_2": AgentRole.DOUBLER,
        "agent_3": AgentRole.REGULAR,
    }
    paths = initialize_match_state(
        state_dir,
        initial_balance=Decimal("1000.00"),
        agents=roster,
        roles=roles,
        doubler_initial_balance=Decimal("400.00"),
        transfer_fee_rate=Decimal("0.10"),
    )
    bank = BankState.model_validate_json(paths.bank_file.read_text(encoding="utf-8"))
    assert bank.accounts["agent_1"].initial == Decimal("1000.00")
    assert bank.accounts["agent_2"].initial == Decimal("400.00")
    assert bank.accounts["agent_3"].initial == Decimal("1000.00")
    assert bank.starting_initial == {
        "agent_1": Decimal("1000.00"),
        "agent_2": Decimal("400.00"),
        "agent_3": Decimal("1000.00"),
    }
    assert bank.transfer_fee_rate == Decimal("0.10")
    assert bank.total_money == Decimal("2400.00")


def test_belief_graph_state_paths_atomic_persistence_and_stale_cleanup(tmp_path: Path) -> None:
    from agentic_society.beliefs import OpponentBelief, SuspectedRole, TrustLevel

    # Legacy 2-agent StatePaths also exposes beliefs_dir and belief_files cleanly
    legacy = StatePaths.from_dir(tmp_path / "legacy")
    assert legacy.beliefs_dir == tmp_path / "legacy" / "beliefs"
    assert legacy.belief_file_for("agent_a") == tmp_path / "legacy" / "beliefs" / "agent_a.json"
    assert legacy.belief_file_for("agent_b") == tmp_path / "legacy" / "beliefs" / "agent_b.json"

    state_dir = tmp_path / "multi"
    roster = [
        AgentProfile(id="agent_1", short_name="Alice"),
        AgentProfile(id="agent_2", short_name="Bob"),
        AgentProfile(id="agent_3", short_name="Carol"),
    ]
    paths = initialize_match_state(state_dir, initial_balance=Decimal("1000.00"), agents=roster)
    assert paths.beliefs_dir == state_dir / "beliefs"
    assert sorted(p.name for p in paths.beliefs_dir.iterdir()) == [
        "agent_1.json",
        "agent_2.json",
        "agent_3.json",
    ]
    with pytest.raises(KeyError):
        paths.belief_file_for("unknown")

    g1 = load_belief_graph(paths.belief_file_for("agent_1"))
    assert g1.agent_id == "agent_1"
    assert set(g1.verified.keys()) == {"agent_2", "agent_3"}

    # Mutate & save atomically, then reload
    updated = g1.model_copy(
        update={
            "beliefs": {
                **g1.beliefs,
                "agent_2": OpponentBelief(
                    trust=TrustLevel.HIGH,
                    suspected_role=SuspectedRole.LIKELY_DOUBLER,
                    note="Verified payout.",
                ),
            },
            "strategic_plan": "Partner with Bob.",
        }
    )
    save_belief_graph(paths.belief_file_for("agent_1"), updated)
    assert load_belief_graph(paths.belief_file_for("agent_1")) == updated

    # Re-initializing with smaller roster resets agent_1/agent_2 and removes stale agent_3.json
    smaller = initialize_match_state(
        state_dir,
        initial_balance=Decimal("1000.00"),
        agents=roster[:2],
    )
    assert sorted(p.name for p in smaller.beliefs_dir.iterdir()) == [
        "agent_1.json",
        "agent_2.json",
    ]
    reset_g1 = load_belief_graph(smaller.belief_file_for("agent_1"))
    assert reset_g1.strategic_plan == ""
    assert set(reset_g1.beliefs.keys()) == {"agent_2"}

    # Corrupt belief JSON rejected cleanly
    bad_file = tmp_path / "corrupt.json"
    bad_file.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError):
        load_belief_graph(bad_file)
