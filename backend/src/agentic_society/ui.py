"""Real-time color-coded terminal rendering via Rich for Agentic Society matches."""

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from agentic_society.models import ALL_AGENTS, AgentId, BankState, MatchConfig, TurnInteraction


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
