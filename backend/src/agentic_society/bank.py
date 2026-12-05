"""Deterministic bank ledger engine and per-agent report builder."""

from pathlib import Path
from typing import cast

from agentic_society.models import (
    ALL_AGENTS,
    ZERO,
    AccountBalance,
    AgentId,
    BankState,
    TransferRecord,
    TransferResult,
    parse_positive_money,
)
from agentic_society.state import atomic_write_text


class BankEngine:
    """Enforces deterministic balances, transfer validation, and atomic persistence."""

    def __init__(self, bank_path: Path, state: BankState) -> None:
        self._bank_path = bank_path
        self._state = state.model_copy(deep=True)

    @property
    def bank_path(self) -> Path:
        return self._bank_path

    @property
    def state(self) -> BankState:
        """Return a defensive copy so external callers cannot mutate bank state directly."""
        return self._state.model_copy(deep=True)

    @classmethod
    def initialize(cls, bank_path: Path, initial_balance: object) -> "BankEngine":
        """Create a fresh bank ledger on disk and return an initialized engine."""
        validated = parse_positive_money(initial_balance)
        state = BankState(
            accounts={
                agent: AccountBalance(initial=validated, received=ZERO) for agent in ALL_AGENTS
            },
            transfers=[],
        )
        atomic_write_text(bank_path, state.model_dump_json(indent=2) + "\n")
        return cls(bank_path=bank_path, state=state)

    @classmethod
    def load(cls, bank_path: Path) -> "BankEngine":
        """Load and strictly validate an existing state/bank.json file."""
        raw_json = bank_path.read_text(encoding="utf-8")
        state = BankState.model_validate_json(raw_json)
        return cls(bank_path=bank_path, state=state)

    def send_money(
        self,
        sender: str,
        recipient: str,
        amount: object,
        *,
        turn: int,
        step: int,
    ) -> TransferResult:
        """Validate and execute a single transfer, persisting atomically before returning."""
        if turn < 1 or step < 1:
            raise ValueError("turn and step must both be >= 1.")

        if sender not in ALL_AGENTS:
            return TransferResult(status="rejected", reason=f"Unknown sender account: {sender!r}.")
        if recipient not in ALL_AGENTS:
            return TransferResult(
                status="rejected",
                reason=f"Unknown recipient account: {recipient!r}.",
            )
        if sender == recipient:
            return TransferResult(status="rejected", reason="Cannot transfer money to yourself.")

        try:
            parsed_amount = parse_positive_money(amount)
        except ValueError as exc:
            return TransferResult(status="rejected", reason=str(exc))

        sender_id = cast(AgentId, sender)
        recipient_id = cast(AgentId, recipient)
        sender_acc = self._state.accounts[sender_id]
        recipient_acc = self._state.accounts[recipient_id]

        if parsed_amount > sender_acc.total:
            return TransferResult(
                status="rejected",
                reason=(
                    f"Insufficient funds: attempted ${parsed_amount:.2f}, "
                    f"available ${sender_acc.total:.2f}."
                ),
            )

        from_initial = min(sender_acc.initial, parsed_amount)
        from_received = parsed_amount - from_initial

        new_sender = AccountBalance(
            initial=sender_acc.initial - from_initial,
            received=sender_acc.received - from_received,
        )
        new_recipient = AccountBalance(
            initial=recipient_acc.initial,
            received=recipient_acc.received + parsed_amount,
        )

        record = TransferRecord(
            tx_id=len(self._state.transfers) + 1,
            turn=turn,
            step=step,
            sender=sender_id,
            recipient=recipient_id,
            amount=parsed_amount,
        )
        next_state = BankState(
            accounts={sender_id: new_sender, recipient_id: new_recipient},
            transfers=[*self._state.transfers, record],
        )

        if next_state.total_money != self._state.total_money:
            raise RuntimeError("Bank conservation invariant violated.")

        atomic_write_text(self._bank_path, next_state.model_dump_json(indent=2) + "\n")
        self._state = next_state

        return TransferResult(
            status="succeeded",
            transfer=record,
            sender_initial=new_sender.initial,
            sender_received=new_sender.received,
            sender_total=new_sender.total,
        )

    def render_agent_report(self, agent: AgentId) -> str:
        """Render the deterministic Live Bank Status & Transfer Report for `agent` only."""
        return render_agent_report(self._state, agent)


def render_agent_report(state: BankState, agent: AgentId) -> str:
    """Format a fog-of-war-safe live bank balance and transfer history report for `agent`."""
    account = state.accounts[agent]
    lines = [
        f"Account: {agent}",
        f"Initial Balance: ${account.initial:.2f}",
        f"Received Balance: ${account.received:.2f}",
        f"Total Balance: ${account.total:.2f}",
        "Transfer History:",
    ]

    relevant = [tx for tx in state.transfers if tx.sender == agent or tx.recipient == agent]
    if not relevant:
        lines.append("No transfers yet.")
    else:
        for tx in relevant:
            if tx.sender == agent:
                lines.append(
                    f"- [tx #{tx.tx_id} | Turn {tx.turn}, Step {tx.step}] "
                    f"SENT ${tx.amount:.2f} to {tx.recipient}"
                )
            else:
                lines.append(
                    f"- [tx #{tx.tx_id} | Turn {tx.turn}, Step {tx.step}] "
                    f"RECEIVED ${tx.amount:.2f} from {tx.sender}"
                )

    return "\n".join(lines)
