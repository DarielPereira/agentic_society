"""Headless synchronous match orchestration engine for Agentic Society."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from pydantic import TypeAdapter

from agentic_society.bank import BankEngine
from agentic_society.llm import LLMClient
from agentic_society.models import (
    ALL_AGENTS,
    AgentId,
    BankState,
    MatchConfig,
    TurnInteraction,
    counterparty_of,
)
from agentic_society.prompts import build_interaction_prompt
from agentic_society.state import StatePaths, atomic_write_text, initialize_match_state

_TURN_LIST_ADAPTER: TypeAdapter[list[TurnInteraction]] = TypeAdapter(list[TurnInteraction])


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


def _save_current_turn(path: Path, interactions: list[TurnInteraction]) -> None:
    if not interactions:
        atomic_write_text(path, "[]\n")
        return
    serialized = _TURN_LIST_ADAPTER.dump_json(interactions, indent=2).decode("utf-8") + "\n"
    atomic_write_text(path, serialized)


def _maybe_sleep(delay_sec: float, sleep_fn: Callable[[float], None]) -> None:
    if delay_sec > 0:
        sleep_fn(delay_sec)


def run_match(
    config: MatchConfig,
    llm_client: LLMClient,
    *,
    observer: MatchObserver | None = None,
    audit_prompts: bool = True,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> MatchResult:
    """Execute a complete synchronous 2-agent match according to `config`."""
    _ = audit_prompts  # Wired into match_audit.jsonl in T3
    prompts = load_match_prompts(config.config_dir)
    active_observer: MatchObserver = observer if observer is not None else NullMatchObserver()

    state_paths = initialize_match_state(config.state_dir, config.initial_balance)
    bank = BankEngine.load(state_paths.bank_file)
    active_observer.on_match_start(config, bank.state)

    total_interactions = 0
    for turn in range(1, config.num_turns + 1):
        current_turn: list[TurnInteraction] = []
        for step in range(1, config.interactions_per_turn + 1):
            active_agent = speaker_for_step(turn, step)
            counterparty = counterparty_of(active_agent)
            memory_text = state_paths.memory_file_for(active_agent).read_text(encoding="utf-8")

            interaction_prompt = build_interaction_prompt(
                goal_text=prompts.goal,
                active_agent=active_agent,
                turn=turn,
                num_turns=config.num_turns,
                step=step,
                interactions_per_turn=config.interactions_per_turn,
                bank_report=bank.render_agent_report(active_agent),
                memory_text=memory_text,
                user_strategy=prompts.strategy_for(active_agent),
                current_turn=current_turn,
            )

            step_result = llm_client.run_interaction_step(
                interaction_prompt,
                sender=active_agent,
                recipient=counterparty,
                transfer_executor=lambda amount, s=active_agent, r=counterparty, t=turn, st=step: (
                    bank.send_money(s, r, amount, turn=t, step=st)
                ),
            )

            interaction = TurnInteraction(
                turn=turn,
                step=step,
                speaker=active_agent,
                tool_event=step_result.tool_event,
                private_thought=step_result.speech.private_thought,
                public_message=step_result.speech.public_message,
            )
            current_turn.append(interaction)
            _save_current_turn(state_paths.current_turn_file, current_turn)
            total_interactions += 1

            active_observer.on_interaction(interaction, step_result.fallback_reason)
            _maybe_sleep(config.interaction_delay_sec, sleep_fn)

        _save_current_turn(state_paths.current_turn_file, [])
        active_observer.on_turn_complete(turn)

    final_state = bank.state
    active_observer.on_match_complete(final_state)
    final_memories: dict[AgentId, str] = {
        agent: state_paths.memory_file_for(agent).read_text(encoding="utf-8")
        for agent in ALL_AGENTS
    }
    return MatchResult(
        bank_state=final_state,
        state_paths=state_paths,
        total_interactions=total_interactions,
        final_memories=final_memories,
    )
