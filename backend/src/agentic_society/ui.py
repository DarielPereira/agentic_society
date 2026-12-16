"""Real-time color-coded terminal rendering via Rich for Agentic Society matches."""

from collections.abc import Mapping
from decimal import Decimal

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from agentic_society.models import (
    ALL_AGENTS,
    CENT,
    AgentBeliefGraph,
    AgentId,
    AgentRole,
    BankState,
    MatchConfig,
    MemoryMode,
    SuspectedRole,
    TokenUsage,
    TournamentConfig,
    TrustLevel,
    TurnInteraction,
    format_agent_label,
)
from agentic_society.scheduler import ScheduledEncounter


class RichMatchObserver:
    """Implements MatchObserver to stream color-coded match observability to a terminal."""

    def __init__(
        self,
        *,
        console: Console | None = None,
        mode_label: str = "LIVE",
    ) -> None:
        self._console = console if console is not None else Console()
        self._mode_label = mode_label

    def on_match_start(self, config: MatchConfig, bank_state: BankState) -> None:
        lines = [
            f"Mode: {self._mode_label}  |  Model: {config.gemini_model}",
            (
                f"Structure: {config.num_turns} turns x "
                f"{config.interactions_per_turn} interactions/turn"
            ),
            (
                f"Starting Balance: ${config.initial_balance:.2f} per agent "
                f"(Total Pool: ${bank_state.total_money:.2f})"
            ),
            f"Config: {config.config_dir}  |  State: {config.state_dir}",
        ]
        self._console.print(
            Panel(
                Text("\n".join(lines)),
                title="Agentic Society - Social Persuasion Match",
                border_style="bright_blue",
                box=box.ASCII,
            )
        )

    def on_interaction(self, interaction: TurnInteraction, fallback_reason: str | None) -> None:
        self._console.print()
        self._console.print(
            Rule(
                f"Turn {interaction.turn} | Step {interaction.step} | "
                f"Speaker: {interaction.speaker}",
                style="bold white",
                characters="-",
            )
        )

        if interaction.tool_event is not None:
            ev = interaction.tool_event
            if ev.status == "succeeded":
                banner_text = Text(
                    f"BANK EVENT: SENT ${ev.amount} ({ev.sender} -> {ev.recipient}, "
                    f"tx #{ev.tx_id})",
                    style="bold green",
                )
                self._console.print(Panel(banner_text, border_style="green", box=box.ASCII))
            else:
                banner_text = Text(
                    f"BANK EVENT: REJECTED: {ev.reason} (attempted ${ev.amount})",
                    style="bold red",
                )
                self._console.print(Panel(banner_text, border_style="red", box=box.ASCII))

        if fallback_reason is not None:
            warn_text = Text(f"PROTOCOL FALLBACK: {fallback_reason}", style="bold yellow")
            self._console.print(Panel(warn_text, border_style="yellow", box=box.ASCII))

        self._console.print(
            Panel(
                Text(interaction.private_thought),
                title="[PRIVATE THOUGHT - HIDDEN FROM OPPONENT]",
                border_style="magenta",
                box=box.ASCII,
            )
        )
        self._console.print(
            Panel(
                Text(interaction.public_message),
                title="[PUBLIC MESSAGE - VISIBLE TO OPPONENT]",
                border_style="cyan",
                box=box.ASCII,
            )
        )

    def on_memory_updated(
        self,
        turn: int,
        agent: AgentId,
        memory_text: str,
        truncated: bool,
        fallback_reason: str | None,
    ) -> None:
        filename = "memory_a.md" if agent == "agent_a" else "memory_b.md"
        word_count = len(memory_text.split())
        notes: list[str] = [f"{word_count} words"]
        if truncated:
            notes.append("truncated to safety cap")
        if fallback_reason is not None:
            notes.append(f"fallback: {fallback_reason}")
        detail = ", ".join(notes)
        self._console.print(Text(f"  [Turn {turn}] Updated {filename} ({detail})", style="dim"))

    def on_turn_complete(self, turn: int) -> None:
        self._console.print(
            Panel(
                Text(
                    f"End of Turn {turn}: memory_a.md and memory_b.md updated; "
                    "current_turn.json reset to []."
                ),
                border_style="bright_black",
                box=box.ASCII,
            )
        )

    def on_match_complete(self, bank_state: BankState) -> None:
        self._console.print()
        table = Table(title="End-of-Match Balance Summary", box=box.ASCII)
        table.add_column("Agent", style="bold")
        table.add_column("Initial", justify="right")
        table.add_column("Received", justify="right")
        table.add_column("Total", justify="right", style="bold green")

        for agent in ALL_AGENTS:
            acc = bank_state.accounts[agent]
            table.add_row(
                agent,
                f"${acc.initial:.2f}",
                f"${acc.received:.2f}",
                f"${acc.total:.2f}",
            )

        self._console.print(table)

        total_a = bank_state.accounts["agent_a"].total
        total_b = bank_state.accounts["agent_b"].total
        if total_a > total_b:
            outcome = f"Winner: agent_a (${total_a:.2f} vs ${total_b:.2f})"
        elif total_b > total_a:
            outcome = f"Winner: agent_b (${total_b:.2f} vs ${total_a:.2f})"
        else:
            outcome = f"Outcome: Tie (${total_a:.2f} each)"

        self._console.print(
            Text(
                f"{outcome} | Total Transfers: {len(bank_state.transfers)} | "
                f"System Pool: ${bank_state.total_money:.2f}",
                style="bold",
            )
        )


def rank_tournament_standings(bank_state: BankState) -> list[str]:
    """Rank agent IDs descending by final total, breaking ties by received desc then ID asc."""
    return sorted(
        bank_state.accounts.keys(),
        key=lambda aid: (
            -bank_state.accounts[aid].total,
            -bank_state.accounts[aid].received,
            aid,
        ),
    )


class RichTournamentObserver:
    """Omniscient Rich terminal observer for 2-to-10-agent round-robin tournaments."""

    def __init__(
        self,
        *,
        console: Console | None = None,
        mode_label: str = "LIVE",
        compact: bool = False,
    ) -> None:
        self._console = console if console is not None else Console()
        self._mode_label = mode_label
        self._compact = compact
        self._memory_mode = MemoryMode.GRAPH

    def on_tournament_start(
        self,
        config: TournamentConfig,
        bank_state: BankState,
        seed: int,
        encounters_per_round: int,
    ) -> None:
        self._memory_mode = config.memory_mode
        num_agents = len(bank_state.accounts)
        doublers = [
            format_agent_label(aid, bank_state.agent_names)
            for aid, role in bank_state.roles.items()
            if role == AgentRole.DOUBLER
        ]
        if doublers:
            doubler_summary = ", ".join(doublers)
        elif config.uncertain_doubler and config.num_doublers == 1:
            doubler_summary = "None (uncertain draw)"
        else:
            doubler_summary = "None"
        roster_summary = ", ".join(
            format_agent_label(aid, bank_state.agent_names) for aid in bank_state.accounts
        )
        decay_pct = int(config.idle_decay_rate * 100)
        fee_pct = int(config.transfer_fee_rate * 100)
        elim_label = "ON (tied losers -> $0 split)" if config.loser_redistribution else "OFF"
        lines = [
            (
                f"Mode: {self._mode_label}  |  "
                f"Model: {config.llm_provider.value}/{config.gemini_model}  |  "
                f"Memory: {config.memory_mode.value}  |  Seed: {seed}"
            ),
            (
                f"Structure: {num_agents} agents  |  {config.num_rounds} rounds x "
                f"{encounters_per_round} encounters/round x "
                f"{config.interactions_per_encounter} steps"
            ),
            (
                f"Starting: ${config.initial_balance:.2f} Regular / "
                f"${config.doubler_initial_balance:.2f} Doubler "
                f"(Pool: ${bank_state.total_money:.2f})"
            ),
            (
                f"Economy: Transfer Fee: {fee_pct}%  |  Idle Decay: {decay_pct}%  |  "
                f"Loser Split: {elim_label}"
            ),
            f"Hidden Roles (Spectator View) -- Doubler: {doubler_summary}",
            f"Roster: {roster_summary}",
            f"Config: {config.config_dir}  |  State: {config.state_dir}",
        ]
        self._console.print(
            Panel(
                Text("\n".join(lines)),
                title="Agentic Society - Multi-Agent Tournament (v0.3)",
                border_style="bright_blue",
                box=box.ASCII,
            )
        )

    def on_encounter_start(
        self,
        encounter: ScheduledEncounter,
        encounters_per_round: int,
        agent_names: Mapping[str, str],
    ) -> None:
        opener_label = format_agent_label(encounter.opener, agent_names)
        responder_label = format_agent_label(encounter.responder, agent_names)
        self._console.print()
        self._console.print(
            Rule(
                f"Round {encounter.round_num} | Encounter {encounter.encounter_num}/"
                f"{encounters_per_round} | {opener_label} vs {responder_label}",
                style="bold bright_cyan",
                characters="=",
            )
        )

    def on_interaction(
        self,
        interaction: TurnInteraction,
        counterparty: AgentId,
        fallback_reason: str | None,
        agent_names: Mapping[str, str],
    ) -> None:
        speaker_label = format_agent_label(interaction.speaker, agent_names)
        counterparty_label = format_agent_label(counterparty, agent_names)

        def _format_sent_detail(ev_amount: str, fee_amount: str | None, minted: str | None) -> str:
            parts: list[str] = []
            amt = Decimal(ev_amount)
            fee = Decimal(fee_amount) if fee_amount is not None else Decimal("0.00")
            bonus = Decimal(minted) if minted is not None else Decimal("0.00")
            if fee_amount is not None:
                parts.append(f"-fee ${fee_amount}")
            if minted is not None:
                parts.append(f"+${minted} Doubler bonus")
            if not parts:
                return ""
            credited = (amt - fee + bonus).quantize(CENT)
            return f" ({', '.join(parts)} -> ${credited:.2f})"

        if self._compact:
            if interaction.tool_event is not None:
                ev = interaction.tool_event
                sender_label = format_agent_label(ev.sender, agent_names)
                recipient_label = format_agent_label(ev.recipient, agent_names)
                if ev.status == "succeeded":
                    detail_note = _format_sent_detail(ev.amount, ev.fee_amount, ev.minted_bonus)
                    self._console.print(
                        Text(
                            f"  [Step {interaction.step}] BANK SENT ${ev.amount}{detail_note} "
                            f"({sender_label} -> {recipient_label}, tx #{ev.tx_id})",
                            style="green",
                        )
                    )
                else:
                    self._console.print(
                        Text(
                            f"  [Step {interaction.step}] BANK REJECTED ({sender_label}): "
                            f"{ev.reason} (attempted ${ev.amount})",
                            style="red",
                        )
                    )
            if fallback_reason is not None:
                self._console.print(
                    Text(
                        f"  [Step {interaction.step}] PROTOCOL FALLBACK ({speaker_label}): "
                        f"{fallback_reason}",
                        style="yellow",
                    )
                )
            return

        self._console.print()
        self._console.print(
            Rule(
                f"R{interaction.turn} E{interaction.encounter} | Step {interaction.step} | "
                f"{speaker_label} -> {counterparty_label}",
                style="bold white",
                characters="-",
            )
        )

        if interaction.tool_event is not None:
            ev = interaction.tool_event
            sender_label = format_agent_label(ev.sender, agent_names)
            recipient_label = format_agent_label(ev.recipient, agent_names)
            if ev.status == "succeeded":
                detail_note = _format_sent_detail(ev.amount, ev.fee_amount, ev.minted_bonus)
                banner_text = Text(
                    f"BANK EVENT: SENT ${ev.amount}{detail_note} "
                    f"({sender_label} -> {recipient_label}, tx #{ev.tx_id})",
                    style="bold green",
                )
                self._console.print(Panel(banner_text, border_style="green", box=box.ASCII))
            else:
                banner_text = Text(
                    f"BANK EVENT: REJECTED: {ev.reason} (attempted ${ev.amount})",
                    style="bold red",
                )
                self._console.print(Panel(banner_text, border_style="red", box=box.ASCII))

        if fallback_reason is not None:
            warn_text = Text(f"PROTOCOL FALLBACK: {fallback_reason}", style="bold yellow")
            self._console.print(Panel(warn_text, border_style="yellow", box=box.ASCII))

        self._console.print(
            Panel(
                Text(interaction.private_thought),
                title="[PRIVATE THOUGHT - HIDDEN FROM OPPONENT]",
                border_style="magenta",
                box=box.ASCII,
            )
        )
        self._console.print(
            Panel(
                Text(interaction.public_message),
                title="[PUBLIC MESSAGE - VISIBLE TO OPPONENT]",
                border_style="cyan",
                box=box.ASCII,
            )
        )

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
        if self._compact:
            return
        agent_label = format_agent_label(agent, agent_names)
        word_count = len(memory_text.split())
        notes: list[str] = [f"{word_count} words"]
        if truncated:
            notes.append("truncated to safety cap")
        if fallback_reason is not None:
            notes.append(f"fallback: {fallback_reason}")
        detail = ", ".join(notes)
        artifact = (
            f"beliefs/{agent}.json"
            if self._memory_mode == MemoryMode.GRAPH
            else f"memories/{agent}.md"
        )
        self._console.print(
            Text(
                f"  [R{round_num} E{encounter_num}] Updated {artifact} ({agent_label}: {detail})",
                style="dim",
            )
        )

    def on_encounter_complete(
        self,
        encounter: ScheduledEncounter,
        agent_names: Mapping[str, str],
    ) -> None:
        if self._compact:
            return
        opener_label = format_agent_label(encounter.opener, agent_names)
        responder_label = format_agent_label(encounter.responder, agent_names)
        self._console.print(
            Text(
                f"End of R{encounter.round_num} E{encounter.encounter_num} "
                f"({opener_label} vs {responder_label}): "
                "participant memories updated; current_encounter.json reset to [].",
                style="dim",
            )
        )

    def on_round_complete(self, round_num: int, num_rounds: int) -> None:
        self._console.print(
            Panel(
                Text(f"Completed Round {round_num} of {num_rounds}."),
                border_style="bright_black",
                box=box.ASCII,
            )
        )

    def on_tournament_complete(
        self,
        bank_state: BankState,
        seed: int,
        belief_graphs: Mapping[AgentId, AgentBeliefGraph] | None = None,
        token_usage: TokenUsage | None = None,
    ) -> None:
        self._console.print()
        standings = rank_tournament_standings(bank_state)
        settlement = bank_state.settlement

        has_redistribution = settlement is not None and settlement.loser_redistribution_applied
        table = Table(title="Tournament Leaderboard", box=box.ASCII)
        table.add_column("Rank", justify="right", style="bold")
        table.add_column("Agent", style="bold")
        table.add_column("Role")
        table.add_column("Initial (Before -> After)" if settlement else "Initial", justify="right")
        table.add_column("Received", justify="right")
        if has_redistribution:
            table.add_column("Redist.", justify="right")
        table.add_column("Final Total", justify="right", style="bold green")
        table.add_column("Net", justify="right")

        for rank, aid in enumerate(standings, start=1):
            acc = bank_state.accounts[aid]
            label = format_agent_label(aid, bank_state.agent_names)
            role = bank_state.roles[aid].value.title()
            if settlement is not None:
                entry = settlement.accounts[aid]
                initial_col = f"${entry.initial_before:.2f} -> ${entry.initial_after:.2f}"
                if entry.eliminated:
                    role = f"{role} [ELIMINATED]"
                if entry.redistribution_delta > 0:
                    redist_col = f"+${entry.redistribution_delta:.2f}"
                elif entry.redistribution_delta < 0:
                    redist_col = f"-${abs(entry.redistribution_delta):.2f}"
                else:
                    redist_col = "$0.00"
            else:
                initial_col = f"${acc.initial:.2f}"
                redist_col = "$0.00"

            if bank_state.starting_initial is not None:
                net_delta = (acc.total - bank_state.starting_initial[aid]).quantize(CENT)
                net_str = f"+${net_delta:.2f}" if net_delta >= 0 else f"-${abs(net_delta):.2f}"
            else:
                net_str = "-"

            row: list[str | Text] = [
                str(rank),
                Text(label),
                Text(role),
                initial_col,
                f"${acc.received:.2f}",
            ]
            if has_redistribution:
                row.append(redist_col)
            row.extend([f"${acc.total:.2f}", net_str])
            table.add_row(*row)

        self._console.print(table)

        top_total = bank_state.accounts[standings[0]].total
        top_agents = [
            format_agent_label(aid, bank_state.agent_names)
            for aid in standings
            if bank_state.accounts[aid].total == top_total
        ]
        if len(top_agents) == 1:
            headline = f"Champion: {top_agents[0]} (${top_total:.2f})"
        else:
            headline = f"Top Tie: {', '.join(top_agents)} (${top_total:.2f} each)"

        summary_parts = [
            headline,
            f"Seed: {seed}",
            f"Transfers: {len(bank_state.transfers)}",
            f"Doubler Minted: ${bank_state.total_minted_bonus:.2f}",
        ]
        if bank_state.total_fees_burned > 0 or bank_state.transfer_fee_rate > 0:
            summary_parts.append(f"Fees Burned: ${bank_state.total_fees_burned:.2f}")
        summary_parts.append(f"Idle Decayed: ${bank_state.total_decayed:.2f}")
        if settlement is not None and settlement.loser_redistribution_applied:
            summary_parts.append(f"Forfeited Split: ${settlement.forfeited_pool:.2f}")
        summary_parts.append(f"Final Pool: ${bank_state.total_money:.2f}")

        self._console.print(Text(" | ".join(summary_parts), style="bold"))

        if token_usage is not None and (token_usage.calls > 0 or token_usage.total_tokens > 0):
            hit_pct = token_usage.cache_hit_rate * 100.0
            usage_line = (
                f"Tokens: {token_usage.input_tokens:,} in "
                f"({token_usage.cached_input_tokens:,} cached, {hit_pct:.1f}%) | "
                f"{token_usage.output_tokens:,} out | {token_usage.calls:,} calls"
            )
            self._console.print(Text(usage_line, style="dim"))

        if belief_graphs:
            self._render_belief_summary_table(bank_state, standings, belief_graphs)

    def _render_belief_summary_table(
        self,
        bank_state: BankState,
        standings: list[AgentId],
        belief_graphs: Mapping[AgentId, AgentBeliefGraph],
    ) -> None:
        self._console.print()
        btable = Table(title="Final Belief & Suspicion Summary", box=box.ASCII)
        btable.add_column("Agent", style="bold")
        btable.add_column("Actual Role")
        btable.add_column("Trusted (High*/Med)")
        btable.add_column("Distrusted (Low)")
        btable.add_column("Doubler Suspects (!/?)")
        btable.add_column("Claims", justify="right")

        def _short(aid: str) -> str:
            return bank_state.agent_names.get(aid, aid)

        for aid in standings:
            graph = belief_graphs.get(aid)
            if graph is None:
                continue
            trusted: list[str] = []
            distrusted: list[str] = []
            suspects: list[str] = []
            for other_id, belief in graph.beliefs.items():
                name = _short(other_id)
                if belief.trust == TrustLevel.HIGH:
                    trusted.append(f"{name}*")
                elif belief.trust == TrustLevel.MEDIUM:
                    trusted.append(name)
                elif belief.trust == TrustLevel.LOW:
                    distrusted.append(name)

                if belief.suspected_role == SuspectedRole.LIKELY_DOUBLER:
                    suspects.append(f"{name}!")
                elif belief.suspected_role == SuspectedRole.POSSIBLE_DOUBLER:
                    suspects.append(f"{name}?")

            btable.add_row(
                Text(format_agent_label(aid, bank_state.agent_names)),
                Text(bank_state.roles[aid].value.title()),
                Text(", ".join(trusted) if trusted else "-"),
                Text(", ".join(distrusted) if distrusted else "-"),
                Text(", ".join(suspects) if suspects else "None"),
                str(len(graph.claims)),
            )

        self._console.print(btable)
