from decimal import Decimal
from pathlib import Path

import pytest

from agentic_society.engine import (
    MatchObserver,
    MatchPrompts,
    MatchResult,
    NullMatchObserver,
    load_match_prompts,
    opening_speaker_for_turn,
    speaker_for_step,
)
from agentic_society.models import AccountBalance, BankState, MatchConfig, TurnInteraction
from agentic_society.state import StatePaths


def _write_config_dir(
    config_dir: Path,
    *,
    goal: str = "Maximize your balance.",
    agent_a: str = "Persuade carefully.",
    agent_b: str = "Verify every promise.",
) -> Path:
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "goal.md").write_text(goal, encoding="utf-8")
    (config_dir / "agent_a.md").write_text(agent_a, encoding="utf-8")
    (config_dir / "agent_b.md").write_text(agent_b, encoding="utf-8")
    return config_dir


def test_load_match_prompts_success_and_strategy_lookup(tmp_path: Path) -> None:
    cfg_dir = _write_config_dir(
        tmp_path / "config",
        goal="  Win the match.  ",
        agent_a="  Strategy A  ",
        agent_b="  Strategy B  ",
    )
    prompts = load_match_prompts(cfg_dir)
    assert isinstance(prompts, MatchPrompts)
    assert prompts.goal == "Win the match."
    assert prompts.strategy_for("agent_a") == "Strategy A"
    assert prompts.strategy_for("agent_b") == "Strategy B"


@pytest.mark.parametrize("missing_file", ["goal.md", "agent_a.md", "agent_b.md"])
def test_load_match_prompts_missing_file_raises(tmp_path: Path, missing_file: str) -> None:
    cfg_dir = _write_config_dir(tmp_path / "config")
    (cfg_dir / missing_file).unlink()

    with pytest.raises(FileNotFoundError, match=missing_file):
        load_match_prompts(cfg_dir)


@pytest.mark.parametrize("empty_file", ["goal.md", "agent_a.md", "agent_b.md"])
def test_load_match_prompts_blank_file_raises(tmp_path: Path, empty_file: str) -> None:
    cfg_dir = _write_config_dir(tmp_path / "config")
    (cfg_dir / empty_file).write_text("   \n\t  ", encoding="utf-8")

    with pytest.raises(ValueError, match=empty_file):
        load_match_prompts(cfg_dir)


def test_speaker_scheduling_alternates_turns_and_steps() -> None:
    assert opening_speaker_for_turn(1) == "agent_a"
    assert opening_speaker_for_turn(2) == "agent_b"
    assert opening_speaker_for_turn(3) == "agent_a"
    assert opening_speaker_for_turn(4) == "agent_b"

    assert [speaker_for_step(1, s) for s in range(1, 5)] == [
        "agent_a",
        "agent_b",
        "agent_a",
        "agent_b",
    ]
    assert [speaker_for_step(2, s) for s in range(1, 5)] == [
        "agent_b",
        "agent_a",
        "agent_b",
        "agent_a",
    ]

    with pytest.raises(ValueError):
        opening_speaker_for_turn(0)
    with pytest.raises(ValueError):
        speaker_for_step(1, 0)


def test_null_observer_conforms_to_protocol_and_match_result_fields(tmp_path: Path) -> None:
    observer = NullMatchObserver()
    assert isinstance(observer, MatchObserver)

    bank_state = BankState(
        accounts={
            "agent_a": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
            "agent_b": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
        },
        transfers=[],
    )
    interaction = TurnInteraction(
        turn=1,
        step=1,
        speaker="agent_a",
        tool_event=None,
        private_thought="Thinking.",
        public_message="Hello.",
    )
    observer.on_match_start(MatchConfig(), bank_state)
    observer.on_interaction(interaction, None)
    observer.on_memory_updated(1, "agent_a", "Mem", False, None)
    observer.on_turn_complete(1)
    observer.on_match_complete(bank_state)

    result = MatchResult(
        bank_state=bank_state,
        state_paths=StatePaths.from_dir(tmp_path / "state"),
        total_interactions=4,
        final_memories={"agent_a": "Mem A", "agent_b": "Mem B"},
    )
    assert result.total_interactions == 4
    assert result.final_memories["agent_a"] == "Mem A"
