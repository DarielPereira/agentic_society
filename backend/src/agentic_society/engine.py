"""Headless synchronous match orchestration engine for Agentic Society."""

import inspect
import secrets
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from pydantic import TypeAdapter

from agentic_society.bank import BankEngine
from agentic_society.beliefs import (
    apply_belief_patch,
    refresh_verified_layer,
    render_belief_graph_for_prompt,
)
from agentic_society.llm import LLMClient
from agentic_society.models import (
    ALL_AGENTS,
    AgentBeliefGraph,
    AgentId,
    AgentProfile,
    AgentRole,
    AuditEvent,
    BankState,
    BeliefUpdateAuditEvent,
    InteractionAuditEvent,
    MatchConfig,
    MatchSummaryAuditEvent,
    MemoryAuditEvent,
    MemoryMode,
    TokenUsage,
    TournamentConfig,
    TournamentSetupAuditEvent,
    TurnInteraction,
    counterparty_of,
)
from agentic_society.prompts import (
    build_belief_reflection_prompt,
    build_interaction_prompt,
    build_reflection_prompt,
    memory_limits_for_roster,
)
from agentic_society.scheduler import (
    ScheduledEncounter,
    assign_roles,
    generate_round_robin_schedule,
)
from agentic_society.state import (
    StatePaths,
    atomic_write_text,
    initialize_match_state,
    load_belief_graph,
    load_roster,
    normalize_agent_profiles,
    save_belief_graph,
)

_TURN_LIST_ADAPTER: TypeAdapter[list[TurnInteraction]] = TypeAdapter(list[TurnInteraction])
_AUDIT_EVENT_ADAPTER: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)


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


def _append_audit_event(path: Path, event: AuditEvent) -> None:
    line = _AUDIT_EVENT_ADAPTER.dump_json(event).decode("utf-8") + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()


def run_match(
    config: MatchConfig,
    llm_client: LLMClient,
    *,
    observer: MatchObserver | None = None,
    audit_prompts: bool = True,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> MatchResult:
    """Execute a complete synchronous 2-agent match according to `config`."""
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
            _append_audit_event(
                state_paths.audit_file,
                InteractionAuditEvent(
                    interaction=interaction,
                    prompt_sent=interaction_prompt.full_text if audit_prompts else None,
                    fallback_reason=step_result.fallback_reason,
                ),
            )
            total_interactions += 1

            active_observer.on_interaction(interaction, step_result.fallback_reason)
            _maybe_sleep(config.interaction_delay_sec, sleep_fn)

        for agent_idx, agent in enumerate(ALL_AGENTS):
            mem_path = state_paths.memory_file_for(agent)
            previous_memory = mem_path.read_text(encoding="utf-8")
            reflection_prompt = build_reflection_prompt(
                active_agent=agent,
                turn=turn,
                previous_memory=previous_memory,
                bank_report=bank.render_agent_report(agent),
                user_strategy=prompts.strategy_for(agent),
                completed_turn=current_turn,
            )
            reflection_result = llm_client.reflect_memory(
                reflection_prompt,
                previous_memory=previous_memory,
            )
            atomic_write_text(mem_path, reflection_result.memory_text)
            _append_audit_event(
                state_paths.audit_file,
                MemoryAuditEvent(
                    turn=turn,
                    agent=agent,
                    memory_text=reflection_result.memory_text,
                    truncated=reflection_result.truncated,
                    prompt_sent=reflection_prompt.full_text if audit_prompts else None,
                    fallback_reason=reflection_result.fallback_reason,
                ),
            )
            active_observer.on_memory_updated(
                turn,
                agent,
                reflection_result.memory_text,
                reflection_result.truncated,
                reflection_result.fallback_reason,
            )

            is_very_last_call = turn == config.num_turns and agent_idx == len(ALL_AGENTS) - 1
            if not is_very_last_call:
                _maybe_sleep(config.interaction_delay_sec, sleep_fn)

        _save_current_turn(state_paths.current_turn_file, [])
        active_observer.on_turn_complete(turn)

    final_state = bank.state
    _append_audit_event(
        state_paths.audit_file,
        MatchSummaryAuditEvent(
            accounts=final_state.accounts,
            total_transfers=len(final_state.transfers),
        ),
    )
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


@dataclass(frozen=True)
class TournamentPrompts:
    """Validated goal prompt, selected agent roster, and per-agent strategy texts."""

    goal: str
    roster: list[AgentProfile]
    strategies: dict[str, str]

    def strategy_for(self, agent: AgentId) -> str:
        return self.strategies[agent]

    @property
    def agent_names(self) -> dict[str, str]:
        return {profile.id: profile.short_name for profile in self.roster}


def load_tournament_prompts(
    config_dir: Path,
    *,
    num_agents: int | None = None,
    agent_ids: Sequence[str] | None = None,
) -> TournamentPrompts:
    """Load and validate goal.md, roster.json, and all selected agent strategy files."""
    if num_agents is not None and agent_ids is not None:
        raise ValueError("Cannot specify both num_agents and agent_ids.")

    goal = _read_non_empty_prompt(config_dir / "goal.md")
    full_roster = load_roster(config_dir / "roster.json")

    if num_agents is not None:
        if num_agents > len(full_roster):
            raise ValueError(
                f"Requested num_agents={num_agents} exceeds roster size ({len(full_roster)})."
            )
        selected = normalize_agent_profiles(full_roster[:num_agents])
    elif agent_ids is not None:
        by_id = {profile.id: profile for profile in full_roster}
        picked: list[AgentProfile] = []
        for aid in agent_ids:
            if aid not in by_id:
                raise ValueError(f"Unknown agent ID in roster selection: {aid!r}.")
            picked.append(by_id[aid])
        selected = normalize_agent_profiles(picked)
    else:
        selected = full_roster

    resolved_config_dir = config_dir.resolve()
    strategies: dict[str, str] = {}
    for profile in selected:
        prompt_path = (config_dir / profile.resolved_prompt_file).resolve()
        if not prompt_path.is_relative_to(resolved_config_dir):
            raise ValueError(
                f"Agent prompt path escapes config_dir: {profile.resolved_prompt_file!r}."
            )
        strategies[profile.id] = _read_non_empty_prompt(prompt_path)

    return TournamentPrompts(goal=goal, roster=selected, strategies=strategies)


@runtime_checkable
class TournamentObserver(Protocol):
    """Typed lifecycle hooks for multi-agent tournament observability."""

    def on_tournament_start(
        self,
        config: TournamentConfig,
        bank_state: BankState,
        seed: int,
        encounters_per_round: int,
    ) -> None: ...

    def on_encounter_start(
        self,
        encounter: ScheduledEncounter,
        encounters_per_round: int,
        agent_names: Mapping[str, str],
    ) -> None: ...

    def on_interaction(
        self,
        interaction: TurnInteraction,
        counterparty: AgentId,
        fallback_reason: str | None,
        agent_names: Mapping[str, str],
    ) -> None: ...

    def on_memory_updated(
        self,
        round_num: int,
        encounter_num: int,
        agent: AgentId,
        memory_text: str,
        truncated: bool,
        fallback_reason: str | None,
        agent_names: Mapping[str, str],
    ) -> None: ...

    def on_encounter_complete(
        self,
        encounter: ScheduledEncounter,
        agent_names: Mapping[str, str],
    ) -> None: ...

    def on_round_complete(self, round_num: int, num_rounds: int) -> None: ...

    def on_tournament_complete(
        self,
        bank_state: BankState,
        seed: int,
        belief_graphs: Mapping[AgentId, AgentBeliefGraph] | None = None,
        token_usage: TokenUsage | None = None,
    ) -> None: ...


class NullTournamentObserver:
    """Default no-op tournament observer for headless runs and unit tests."""

    def on_tournament_start(
        self,
        config: TournamentConfig,
        bank_state: BankState,
        seed: int,
        encounters_per_round: int,
    ) -> None:
        return None

    def on_encounter_start(
        self,
        encounter: ScheduledEncounter,
        encounters_per_round: int,
        agent_names: Mapping[str, str],
    ) -> None:
        return None

    def on_interaction(
        self,
        interaction: TurnInteraction,
        counterparty: AgentId,
        fallback_reason: str | None,
        agent_names: Mapping[str, str],
    ) -> None:
        return None

    def on_memory_updated(
        self,
        round_num: int,
        encounter_num: int,
        agent: AgentId,
        memory_text: str,
        truncated: bool,
        fallback_reason: str | None,
        agent_names: Mapping[str, str],
    ) -> None:
        return None

    def on_belief_graph_updated(
        self,
        round_num: int,
        encounter_num: int,
        agent: AgentId,
        belief_graph: AgentBeliefGraph,
        truncated: bool,
        fallback_reason: str | None,
    ) -> None:
        return None

    def on_encounter_complete(
        self,
        encounter: ScheduledEncounter,
        agent_names: Mapping[str, str],
    ) -> None:
        return None

    def on_round_complete(self, round_num: int, num_rounds: int) -> None:
        return None

    def on_tournament_complete(
        self,
        bank_state: BankState,
        seed: int,
        belief_graphs: Mapping[AgentId, AgentBeliefGraph] | None = None,
        token_usage: TokenUsage | None = None,
    ) -> None:
        return None


@dataclass(frozen=True)
class TournamentResult:
    """Final typed outcome returned by `run_tournament`."""

    bank_state: BankState
    state_paths: StatePaths
    seed: int
    roster: list[AgentProfile]
    roles: dict[AgentId, AgentRole]
    total_encounters: int
    total_interactions: int
    final_memories: dict[AgentId, str]
    final_belief_graphs: dict[AgentId, AgentBeliefGraph] | None = None
    token_usage: TokenUsage = field(default_factory=TokenUsage)


def run_tournament(
    config: TournamentConfig,
    llm_client: LLMClient,
    *,
    observer: TournamentObserver | None = None,
    audit_prompts: bool = True,
    sleep_fn: Callable[[float], None] = time.sleep,
    prompts: TournamentPrompts | None = None,
) -> TournamentResult:
    """Execute a complete synchronous 2-to-10-agent round-robin tournament."""
    resolved_prompts = (
        prompts
        if prompts is not None
        else load_tournament_prompts(
            config.config_dir,
            num_agents=config.num_agents,
            agent_ids=config.agent_ids,
        )
    )
    prompts = resolved_prompts
    roster_ids = [profile.id for profile in prompts.roster]
    num_agents = len(roster_ids)
    if config.num_doublers > num_agents:
        raise ValueError(
            f"num_doublers ({config.num_doublers}) cannot exceed selected agent count "
            f"({num_agents})."
        )

    seed = config.seed if config.seed is not None else secrets.randbelow(2**31)
    roles = assign_roles(
        roster_ids,
        num_doublers=config.num_doublers,
        seed=seed,
        uncertain_doubler=config.uncertain_doubler,
    )
    schedule = generate_round_robin_schedule(
        roster_ids,
        num_rounds=config.num_rounds,
        seed=seed,
    )
    encounters_per_round = num_agents * (num_agents - 1) // 2
    memory_limits = memory_limits_for_roster(num_agents)
    agent_names = prompts.agent_names
    active_observer: TournamentObserver = (
        observer if observer is not None else NullTournamentObserver()
    )

    state_paths = initialize_match_state(
        config.state_dir,
        config.initial_balance,
        agents=prompts.roster,
        roles=roles,
        doubler_initial_balance=config.doubler_initial_balance,
        transfer_fee_rate=config.transfer_fee_rate,
    )
    bank = BankEngine.load(state_paths.bank_file)

    _append_audit_event(
        state_paths.audit_file,
        TournamentSetupAuditEvent(
            seed=seed,
            roster=prompts.roster,
            roles=roles,
            num_rounds=config.num_rounds,
            interactions_per_encounter=config.interactions_per_encounter,
            initial_balance=config.initial_balance,
            doubler_initial_balance=config.doubler_initial_balance,
            transfer_fee_rate=config.transfer_fee_rate,
            idle_decay_rate=config.idle_decay_rate,
            num_doublers=config.num_doublers,
            uncertain_doubler=config.uncertain_doubler,
            loser_redistribution=config.loser_redistribution,
            memory_mode=config.memory_mode,
        ),
    )
    active_observer.on_tournament_start(config, bank.state, seed, encounters_per_round)

    use_graph_memory = config.memory_mode == MemoryMode.GRAPH
    encounters_met_by_agent: dict[AgentId, dict[AgentId, int]] = {
        aid: {other: 0 for other in roster_ids if other != aid} for aid in roster_ids
    }
    last_round_by_agent: dict[AgentId, dict[AgentId, int]] = {aid: {} for aid in roster_ids}

    total_interactions = 0
    total_encounters = len(schedule)
    total_usage = TokenUsage()

    for enc_idx, enc in enumerate(schedule):
        active_observer.on_encounter_start(enc, encounters_per_round, agent_names)
        current_encounter: list[TurnInteraction] = []

        for step in range(1, config.interactions_per_encounter + 1):
            active_agent, counterparty = enc.speaker_and_counterparty(step)
            if use_graph_memory:
                live_graph = refresh_verified_layer(
                    load_belief_graph(state_paths.belief_file_for(active_agent)),
                    bank.state,
                    encounters_met=encounters_met_by_agent[active_agent],
                    last_round_met=last_round_by_agent[active_agent],
                )
                memory_text = render_belief_graph_for_prompt(live_graph, agent_names=agent_names)
            else:
                memory_text = state_paths.memory_file_for(active_agent).read_text(encoding="utf-8")

            interaction_prompt = build_interaction_prompt(
                goal_text=prompts.goal,
                active_agent=active_agent,
                counterparty=counterparty,
                turn=enc.round_num,
                num_turns=config.num_rounds,
                encounter=enc.encounter_num,
                encounters_per_round=encounters_per_round,
                step=step,
                interactions_per_turn=config.interactions_per_encounter,
                bank_report=bank.render_agent_report(
                    active_agent,
                    decay_rate=config.idle_decay_rate,
                ),
                memory_text=memory_text,
                user_strategy=prompts.strategy_for(active_agent),
                current_turn=current_encounter,
                agent_names=agent_names,
                roster=roster_ids,
                agent_role=roles[active_agent],
                num_doublers=config.num_doublers,
                uncertain_doubler=config.uncertain_doubler,
                doubler_initial_balance=config.doubler_initial_balance,
                transfer_fee_rate=config.transfer_fee_rate,
                idle_decay_rate=config.idle_decay_rate,
                loser_redistribution=config.loser_redistribution,
            )

            def _execute_transfer(
                amount: object,
                *,
                s: str = active_agent,
                r: str = counterparty,
                rn: int = enc.round_num,
                en: int = enc.encounter_num,
                st: int = step,
            ):
                return bank.send_money(s, r, amount, turn=rn, encounter=en, step=st)

            step_result = llm_client.run_interaction_step(
                interaction_prompt,
                sender=active_agent,
                recipient=counterparty,
                transfer_executor=_execute_transfer,
            )
            if step_result.usage is not None:
                total_usage = total_usage + step_result.usage

            interaction = TurnInteraction(
                turn=enc.round_num,
                encounter=enc.encounter_num,
                step=step,
                speaker=active_agent,
                tool_event=step_result.tool_event,
                private_thought=step_result.speech.private_thought,
                public_message=step_result.speech.public_message,
            )
            current_encounter.append(interaction)
            _save_current_turn(state_paths.current_encounter_file, current_encounter)
            _append_audit_event(
                state_paths.audit_file,
                InteractionAuditEvent(
                    interaction=interaction,
                    prompt_sent=interaction_prompt.full_text if audit_prompts else None,
                    fallback_reason=step_result.fallback_reason,
                ),
            )
            total_interactions += 1

            active_observer.on_interaction(
                interaction,
                counterparty,
                step_result.fallback_reason,
                agent_names,
            )
            _maybe_sleep(config.interaction_delay_sec, sleep_fn)

        participants = (enc.opener, enc.responder)
        for p_idx, agent in enumerate(participants):
            other = enc.responder if agent == enc.opener else enc.opener
            encounters_met_by_agent[agent][other] += 1
            last_round_by_agent[agent][other] = enc.round_num

            if use_graph_memory:
                belief_path = state_paths.belief_file_for(agent)
                refreshed_graph = refresh_verified_layer(
                    load_belief_graph(belief_path),
                    bank.state,
                    encounters_met=encounters_met_by_agent[agent],
                    last_round_met=last_round_by_agent[agent],
                )
                rendered_before = render_belief_graph_for_prompt(
                    refreshed_graph, agent_names=agent_names
                )
                belief_prompt = build_belief_reflection_prompt(
                    active_agent=agent,
                    counterparty=other,
                    turn=enc.round_num,
                    encounter=enc.encounter_num,
                    rendered_belief_graph=rendered_before,
                    bank_report=bank.render_agent_report(agent, decay_rate=config.idle_decay_rate),
                    user_strategy=prompts.strategy_for(agent),
                    completed_encounter=current_encounter,
                    agent_names=agent_names,
                    roster=roster_ids,
                    agent_role=roles[agent],
                    num_doublers=config.num_doublers,
                    uncertain_doubler=config.uncertain_doubler,
                    doubler_initial_balance=config.doubler_initial_balance,
                )
                belief_result = llm_client.reflect_belief_graph(belief_prompt)
                if belief_result.usage is not None:
                    total_usage = total_usage + belief_result.usage
                if belief_result.patch is not None:
                    updated_graph, truncated = apply_belief_patch(
                        refreshed_graph,
                        belief_result.patch,
                        current_round=enc.round_num,
                        roster=roster_ids,
                    )
                else:
                    updated_graph, truncated = refreshed_graph, False
                save_belief_graph(belief_path, updated_graph)
                _append_audit_event(
                    state_paths.audit_file,
                    BeliefUpdateAuditEvent(
                        turn=enc.round_num,
                        encounter=enc.encounter_num,
                        agent=agent,
                        belief_graph=updated_graph,
                        truncated=truncated,
                        prompt_sent=belief_prompt.full_text if audit_prompts else None,
                        fallback_reason=belief_result.fallback_reason,
                    ),
                )
                rendered_after = render_belief_graph_for_prompt(
                    updated_graph, agent_names=agent_names
                )
                belief_hook = getattr(active_observer, "on_belief_graph_updated", None)
                if callable(belief_hook):
                    belief_hook(
                        enc.round_num,
                        enc.encounter_num,
                        agent,
                        updated_graph,
                        truncated,
                        belief_result.fallback_reason,
                    )
                active_observer.on_memory_updated(
                    enc.round_num,
                    enc.encounter_num,
                    agent,
                    rendered_after,
                    truncated,
                    belief_result.fallback_reason,
                    agent_names,
                )
            else:
                mem_path = state_paths.memory_file_for(agent)
                previous_memory = mem_path.read_text(encoding="utf-8")
                reflection_prompt = build_reflection_prompt(
                    active_agent=agent,
                    counterparty=other,
                    turn=enc.round_num,
                    encounter=enc.encounter_num,
                    previous_memory=previous_memory,
                    bank_report=bank.render_agent_report(agent, decay_rate=config.idle_decay_rate),
                    user_strategy=prompts.strategy_for(agent),
                    completed_turn=current_encounter,
                    agent_names=agent_names,
                    num_agents=num_agents,
                    agent_role=roles[agent],
                    num_doublers=config.num_doublers,
                    uncertain_doubler=config.uncertain_doubler,
                    doubler_initial_balance=config.doubler_initial_balance,
                )
                reflection_result = llm_client.reflect_memory(
                    reflection_prompt,
                    previous_memory=previous_memory,
                    max_words=memory_limits.max_words,
                    max_chars=memory_limits.max_chars,
                )
                if reflection_result.usage is not None:
                    total_usage = total_usage + reflection_result.usage
                atomic_write_text(mem_path, reflection_result.memory_text)
                _append_audit_event(
                    state_paths.audit_file,
                    MemoryAuditEvent(
                        turn=enc.round_num,
                        encounter=enc.encounter_num,
                        agent=agent,
                        memory_text=reflection_result.memory_text,
                        truncated=reflection_result.truncated,
                        prompt_sent=reflection_prompt.full_text if audit_prompts else None,
                        fallback_reason=reflection_result.fallback_reason,
                    ),
                )
                active_observer.on_memory_updated(
                    enc.round_num,
                    enc.encounter_num,
                    agent,
                    reflection_result.memory_text,
                    reflection_result.truncated,
                    reflection_result.fallback_reason,
                    agent_names,
                )

            is_very_last_call = enc_idx == total_encounters - 1 and p_idx == len(participants) - 1
            if not is_very_last_call:
                _maybe_sleep(config.interaction_delay_sec, sleep_fn)

        _save_current_turn(state_paths.current_encounter_file, [])
        active_observer.on_encounter_complete(enc, agent_names)

        if enc.encounter_num == encounters_per_round:
            active_observer.on_round_complete(enc.round_num, config.num_rounds)

    bank.apply_idle_decay(
        config.idle_decay_rate,
        redistribute_losers=config.loser_redistribution,
    )
    final_state = bank.state
    reported_usage = total_usage if total_usage.calls > 0 else None
    _append_audit_event(
        state_paths.audit_file,
        MatchSummaryAuditEvent(
            accounts=final_state.accounts,
            total_transfers=len(final_state.transfers),
            roles=final_state.roles,
            settlement=final_state.settlement,
            seed=seed,
            token_usage=reported_usage,
        ),
    )

    final_belief_graphs: dict[AgentId, AgentBeliefGraph] | None = (
        {aid: load_belief_graph(state_paths.belief_file_for(aid)) for aid in roster_ids}
        if use_graph_memory
        else None
    )
    complete_params = inspect.signature(active_observer.on_tournament_complete).parameters
    if "token_usage" in complete_params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in complete_params.values()
    ):
        active_observer.on_tournament_complete(
            final_state,
            seed,
            belief_graphs=final_belief_graphs,
            token_usage=reported_usage,
        )
    else:
        active_observer.on_tournament_complete(
            final_state,
            seed,
            belief_graphs=final_belief_graphs,
        )

    final_memories: dict[AgentId, str] = {
        aid: state_paths.memory_file_for(aid).read_text(encoding="utf-8") for aid in roster_ids
    }
    return TournamentResult(
        bank_state=final_state,
        state_paths=state_paths,
        seed=seed,
        roster=prompts.roster,
        roles=roles,
        total_encounters=total_encounters,
        total_interactions=total_interactions,
        final_memories=final_memories,
        final_belief_graphs=final_belief_graphs,
        token_usage=total_usage,
    )
