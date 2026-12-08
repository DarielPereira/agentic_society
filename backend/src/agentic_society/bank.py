"""Deterministic bank ledger engine and per-agent report builder."""

from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP
from pathlib import Path

from agentic_society.models import (
    ALL_AGENTS,
    CENT,
    DEFAULT_IDLE_DECAY_RATE,
    ZERO,
    AccountBalance,
    AgentId,
    AgentProfile,
    AgentRole,
    AgentSettlement,
    BankState,
    IdleDecaySettlement,
    TransferRecord,
    TransferResult,
    format_agent_label,
    parse_decay_rate,
    parse_positive_money,
)
from agentic_society.state import atomic_write_text, normalize_agent_profiles


class BankEngine:
    """Enforces deterministic balances, role payouts, decay settlement, and atomic persistence."""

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
    def initialize(
        cls,
        bank_path: Path,
        initial_balance: object,
        *,
        agents: Sequence[AgentProfile | str] | None = None,
        roles: Mapping[str, AgentRole] | None = None,
    ) -> "BankEngine":
        """Create a fresh bank ledger on disk and return an initialized engine."""
        validated = parse_positive_money(initial_balance)
        profiles = (
            [AgentProfile(id=aid, short_name=aid) for aid in ALL_AGENTS]
            if agents is None
            else normalize_agent_profiles(agents)
        )

        state = BankState(
            accounts={
                profile.id: AccountBalance(initial=validated, received=ZERO) for profile in profiles
            },
            roles=dict(roles) if roles is not None else {},
            agent_names={profile.id: profile.short_name for profile in profiles},
            starting_initial={profile.id: validated for profile in profiles},
            transfers=[],
        )
        atomic_write_text(bank_path, state.model_dump_json(indent=2) + "\n")
        return cls(bank_path=bank_path, state=state)

    @classmethod
    def load(cls, bank_path: Path) -> "BankEngine":
        """Load, validate, and verify exact conservation on an existing state/bank.json file."""
        raw_json = bank_path.read_text(encoding="utf-8")
        state = BankState.model_validate_json(raw_json)
        state.verify_conservation()
        return cls(bank_path=bank_path, state=state)

    def send_money(
        self,
        sender: str,
        recipient: str,
        amount: object,
        *,
        turn: int,
        step: int,
        encounter: int = 1,
    ) -> TransferResult:
        """Validate and execute a single transfer, persisting atomically before returning."""
        if turn < 1 or step < 1 or encounter < 1:
            raise ValueError("turn, encounter, and step must all be >= 1.")

        if self._state.settlement is not None:
            return TransferResult(
                status="rejected",
                reason="Match has already been settled; no further transfers are allowed.",
            )

        if sender not in self._state.accounts:
            return TransferResult(status="rejected", reason=f"Unknown sender account: {sender!r}.")
        if recipient not in self._state.accounts:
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

        sender_acc = self._state.accounts[sender]
        recipient_acc = self._state.accounts[recipient]

        if parsed_amount > sender_acc.total:
            return TransferResult(
                status="rejected",
                reason=(
                    f"Insufficient funds: attempted ${parsed_amount:.2f}, "
                    f"available ${sender_acc.total:.2f}."
                ),
            )

        from_initial = min(sender_acc.initial, parsed_amount)
        from_received = (parsed_amount - from_initial).quantize(CENT)
        minted_bonus = from_initial if self._state.roles[recipient] == AgentRole.DOUBLER else ZERO
        credited_amount = (parsed_amount + minted_bonus).quantize(CENT)

        new_sender = AccountBalance(
            initial=(sender_acc.initial - from_initial).quantize(CENT),
            received=(sender_acc.received - from_received).quantize(CENT),
        )
        new_recipient = AccountBalance(
            initial=recipient_acc.initial,
            received=(recipient_acc.received + credited_amount).quantize(CENT),
        )

        record = TransferRecord(
            tx_id=len(self._state.transfers) + 1,
            turn=turn,
            encounter=encounter,
            step=step,
            sender=sender,
            recipient=recipient,
            amount=parsed_amount,
            from_initial=from_initial,
            from_received=from_received,
            minted_bonus=minted_bonus,
            credited_amount=credited_amount,
        )

        next_accounts = dict(self._state.accounts)
        next_accounts[sender] = new_sender
        next_accounts[recipient] = new_recipient

        next_state = BankState(
            accounts=next_accounts,
            roles=dict(self._state.roles),
            agent_names=dict(self._state.agent_names),
            starting_initial=(
                dict(self._state.starting_initial)
                if self._state.starting_initial is not None
                else None
            ),
            transfers=[*self._state.transfers, record],
            settlement=self._state.settlement,
        )

        if (next_state.total_money - self._state.total_money).quantize(CENT) != minted_bonus:
            raise RuntimeError("Bank conservation invariant violated.")
        if next_state.starting_initial is not None:
            next_state.verify_conservation()

        atomic_write_text(self._bank_path, next_state.model_dump_json(indent=2) + "\n")
        self._state = next_state

        return TransferResult(
            status="succeeded",
            transfer=record,
            sender_initial=new_sender.initial,
            sender_received=new_sender.received,
            sender_total=new_sender.total,
        )

    def apply_idle_decay(
        self,
        decay_rate: object = DEFAULT_IDLE_DECAY_RATE,
    ) -> IdleDecaySettlement:
        """Apply end-of-match flat idle decay to remaining initial balances and persist."""
        if self._state.settlement is not None:
            raise ValueError("Idle decay settlement has already been applied.")

        rate = parse_decay_rate(decay_rate)

        next_accounts: dict[str, AccountBalance] = {}
        settlement_accounts: dict[str, AgentSettlement] = {}
        for agent_id, acc in self._state.accounts.items():
            decayed = (acc.initial * rate).quantize(CENT, rounding=ROUND_HALF_UP)
            decayed = min(max(decayed, ZERO), acc.initial)
            initial_after = (acc.initial - decayed).quantize(CENT)
            updated = AccountBalance(initial=initial_after, received=acc.received)
            next_accounts[agent_id] = updated
            settlement_accounts[agent_id] = AgentSettlement(
                initial_before=acc.initial,
                decayed_amount=decayed,
                initial_after=initial_after,
                received=acc.received,
                final_total=updated.total,
            )

        total_decayed = sum(
            (entry.decayed_amount for entry in settlement_accounts.values()),
            start=ZERO,
        ).quantize(CENT)
        settlement = IdleDecaySettlement(
            decay_rate=rate,
            total_decayed=total_decayed,
            accounts=settlement_accounts,
        )

        next_state = BankState(
            accounts=next_accounts,
            roles=dict(self._state.roles),
            agent_names=dict(self._state.agent_names),
            starting_initial=(
                dict(self._state.starting_initial)
                if self._state.starting_initial is not None
                else None
            ),
            transfers=list(self._state.transfers),
            settlement=settlement,
        )

        if (self._state.total_money - next_state.total_money).quantize(CENT) != total_decayed:
            raise RuntimeError("Bank conservation invariant violated during idle decay.")
        if next_state.starting_initial is not None:
            next_state.verify_conservation()

        atomic_write_text(self._bank_path, next_state.model_dump_json(indent=2) + "\n")
        self._state = next_state
        return settlement.model_copy(deep=True)

    def render_agent_report(self, agent: AgentId, *, decay_rate: object | None = None) -> str:
        """Render the deterministic Live Bank Status & Transfer Report for `agent` only."""
        return render_agent_report(self._state, agent, decay_rate=decay_rate)


def render_agent_report(
    state: BankState,
    agent: AgentId,
    *,
    decay_rate: object | None = None,
) -> str:
    """Format a fog-of-war-safe live bank balance and transfer history report for `agent`."""
    account = state.accounts[agent]
    agent_label = format_agent_label(agent, state.agent_names)
    lines = [
        f"Account: {agent_label}",
        f"Initial Balance: ${account.initial:.2f}",
        f"Received Balance: ${account.received:.2f}",
        f"Total Balance: ${account.total:.2f}",
    ]
    if decay_rate is not None:
        parsed_rate = parse_decay_rate(decay_rate)
        decay_pct = int(parsed_rate * 100)
        lines.append(
            f"Idle Decay Rule: {decay_pct}% of remaining Initial Balance decays at match end "
            "(Received Balance never decays)."
        )
    lines.append("Transfer History:")

    relevant = [tx for tx in state.transfers if tx.sender == agent or tx.recipient == agent]
    if not relevant:
        lines.append("No transfers yet.")
    else:
        for tx in relevant:
            if tx.sender == agent:
                recipient_label = format_agent_label(tx.recipient, state.agent_names)
                lines.append(
                    f"- [tx #{tx.tx_id} | Turn {tx.turn}, Step {tx.step}] "
                    f"SENT ${tx.amount:.2f} to {recipient_label}"
                )
            else:
                sender_label = format_agent_label(tx.sender, state.agent_names)
                credited = tx.credited_amount if tx.credited_amount is not None else tx.amount
                if tx.minted_bonus > ZERO:
                    lines.append(
                        f"- [tx #{tx.tx_id} | Turn {tx.turn}, Step {tx.step}] "
                        f"RECEIVED ${credited:.2f} from {sender_label} "
                        f"(sent ${tx.amount:.2f} + ${tx.minted_bonus:.2f} Doubler bonus)"
                    )
                else:
                    lines.append(
                        f"- [tx #{tx.tx_id} | Turn {tx.turn}, Step {tx.step}] "
                        f"RECEIVED ${credited:.2f} from {sender_label}"
                    )

    return "\n".join(lines)
