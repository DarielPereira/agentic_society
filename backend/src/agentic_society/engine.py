"""Headless synchronous match orchestration engine for Agentic Society."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from agentic_society.models import (
    AgentId,
    BankState,
    MatchConfig,
    TurnInteraction,
    counterparty_of,
)
from agentic_society.state import StatePaths


@dataclass(frozen=True)
class MatchPrompts:
    """Validated static match goal and strategy prompts loaded from config/."""

    goal: str
    agent_a: str
    agent_b: str

    def strategy_for(self, agent: AgentId) -> str:
        return self.agent_a if agent == "agent_a" else self.agent_b


def _read_non_empty_prompt(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Required prompt file not found: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"Required prompt file is empty: {path}")
    return text


def load_match_prompts(config_dir: Path) -> MatchPrompts:
    """Load and validate goal.md, agent_a.md, and agent_b.md before mutating runtime state."""
    return MatchPrompts(
        goal=_read_non_empty_prompt(config_dir / "goal.md"),
        agent_a=_read_non_empty_prompt(config_dir / "agent_a.md"),
        agent_b=_read_non_empty_prompt(config_dir / "agent_b.md"),
    )


def opening_speaker_for_turn(turn: int) -> AgentId:
    """Return the opening speaker for `turn` (agent_a on odd turns, agent_b on even turns)."""
    if turn < 1:
        raise ValueError("turn must be >= 1.")
    return "agent_a" if turn % 2 == 1 else "agent_b"


def speaker_for_step(turn: int, step: int) -> AgentId:
    """Return the active speaker for `(turn, step)` alternating from the turn opener."""
    if step < 1:
        raise ValueError("step must be >= 1.")
    opener = opening_speaker_for_turn(turn)
    return opener if step % 2 == 1 else counterparty_of(opener)


@runtime_checkable
class MatchObserver(Protocol):
    """Typed lifecycle hooks for decoupling match execution from terminal/web rendering."""

    def on_match_start(self, config: MatchConfig, bank_state: BankState) -> None: ...

    def on_interaction(self, interaction: TurnInteraction, fallback_reason: str | None) -> None: ...

    def on_memory_updated(
        self,
        turn: int,
        agent: AgentId,
        memory_text: str,
        truncated: bool,
        fallback_reason: str | None,
    ) -> None: ...

    def on_turn_complete(self, turn: int) -> None: ...

    def on_match_complete(self, bank_state: BankState) -> None: ...


class NullMatchObserver:
    """Default no-op observer used for silent/headless runs."""

    def on_match_start(self, config: MatchConfig, bank_state: BankState) -> None:
        return None

    def on_interaction(self, interaction: TurnInteraction, fallback_reason: str | None) -> None:
        return None

    def on_memory_updated(
        self,
        turn: int,
        agent: AgentId,
        memory_text: str,
        truncated: bool,
        fallback_reason: str | None,
    ) -> None:
        return None

    def on_turn_complete(self, turn: int) -> None:
        return None

    def on_match_complete(self, bank_state: BankState) -> None:
        return None


@dataclass(frozen=True)
class MatchResult:
    """Final typed outcome returned by `run_match`."""

    bank_state: BankState
    state_paths: StatePaths
    total_interactions: int
    final_memories: dict[AgentId, str]
