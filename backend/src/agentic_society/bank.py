"""Deterministic bank ledger engine and per-agent report builder."""

from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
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
    parse_transfer_fee_rate,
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
        doubler_initial_balance: object | None = None,
        transfer_fee_rate: object = ZERO,
    ) -> "BankEngine":
        """Create a fresh bank ledger on disk and return an initialized engine."""
        validated = parse_positive_money(initial_balance)
        validated_doubler = (
            parse_positive_money(doubler_initial_balance)
            if doubler_initial_balance is not None
            else validated
        )
        validated_fee = parse_transfer_fee_rate(transfer_fee_rate)
        profiles = (
            [AgentProfile(id=aid, short_name=aid) for aid in ALL_AGENTS]
            if agents is None
            else normalize_agent_profiles(agents)
        )
        resolved_roles = (
            dict(roles)
            if roles is not None
            else {profile.id: AgentRole.REGULAR for profile in profiles}
        )
        starting_map = {
            profile.id: (
                validated_doubler
                if resolved_roles.get(profile.id) == AgentRole.DOUBLER
                else validated
            )
            for profile in profiles
        }

        state = BankState(
            accounts={
                profile.id: AccountBalance(initial=starting_map[profile.id], received=ZERO)
                for profile in profiles
            },
            roles=dict(roles) if roles is not None else {},
            agent_names={profile.id: profile.short_name for profile in profiles},
            starting_initial=starting_map,
            transfer_fee_rate=validated_fee,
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
        fee_amount = (parsed_amount * self._state.transfer_fee_rate).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        fee_amount = min(max(fee_amount, ZERO), parsed_amount)
        minted_bonus = from_initial if self._state.roles[recipient] == AgentRole.DOUBLER else ZERO
        credited_amount = (parsed_amount - fee_amount + minted_bonus).quantize(CENT)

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
            fee_amount=fee_amount,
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
            transfer_fee_rate=self._state.transfer_fee_rate,
            transfers=[*self._state.transfers, record],
            settlement=self._state.settlement,
        )

        expected_delta = (minted_bonus - fee_amount).quantize(CENT)
        if (next_state.total_money - self._state.total_money).quantize(CENT) != expected_delta:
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
        *,
        redistribute_losers: bool = False,
    ) -> IdleDecaySettlement:
        """Apply end-of-match flat idle decay and optional loser(s) redistribution."""
        if self._state.settlement is not None:
            raise ValueError("Idle decay settlement has already been applied.")

        rate = parse_decay_rate(decay_rate)

        post_decay_accounts: dict[str, AccountBalance] = {}
        decayed_by_agent: dict[str, Decimal] = {}
        for agent_id, acc in self._state.accounts.items():
            decayed = (acc.initial * rate).quantize(CENT, rounding=ROUND_HALF_UP)
            decayed = min(max(decayed, ZERO), acc.initial)
            initial_after = (acc.initial - decayed).quantize(CENT)
            post_decay_accounts[agent_id] = AccountBalance(
                initial=initial_after,
                received=acc.received,
            )
            decayed_by_agent[agent_id] = decayed

        total_decayed = sum(decayed_by_agent.values(), start=ZERO).quantize(CENT)

        eliminated_ids: set[str] = set()
        redistribution_deltas: dict[str, Decimal] = {aid: ZERO for aid in self._state.accounts}
        forfeited_pool = ZERO
        next_accounts = {aid: acc.model_copy() for aid, acc in post_decay_accounts.items()}

        if redistribute_losers:
            post_totals = {aid: acc.total for aid, acc in post_decay_accounts.items()}
            min_total = min(post_totals.values())
            losers = [aid for aid, tot in post_totals.items() if tot == min_total]
            survivors = [aid for aid, tot in post_totals.items() if tot > min_total]

            if survivors:
                eliminated_ids = set(losers)
                forfeited_pool = sum((post_totals[aid] for aid in losers), start=ZERO).quantize(
                    CENT
                )
                for aid in losers:
                    redistribution_deltas[aid] = (-post_totals[aid]).quantize(CENT)
                    next_accounts[aid] = AccountBalance(initial=ZERO, received=ZERO)

                ordered_survivors = sorted(
                    survivors,
                    key=lambda aid: (
                        -post_totals[aid],
                        -post_decay_accounts[aid].received,
                        aid,
                    ),
                )
                forfeited_cents = int((forfeited_pool * 100).to_integral_value())
                base_cents, rem_cents = divmod(forfeited_cents, len(ordered_survivors))
                for idx, aid in enumerate(ordered_survivors):
                    share_cents = base_cents + (1 if idx < rem_cents else 0)
                    share = (Decimal(share_cents) / Decimal(100)).quantize(CENT)
                    redistribution_deltas[aid] = share
                    acc_after = post_decay_accounts[aid]
                    next_accounts[aid] = AccountBalance(
                        initial=acc_after.initial,
                        received=(acc_after.received + share).quantize(CENT),
                    )

        settlement_accounts: dict[str, AgentSettlement] = {}
        for agent_id, acc in self._state.accounts.items():
            post_acc = post_decay_accounts[agent_id]
            delta = redistribution_deltas[agent_id]
            settlement_accounts[agent_id] = AgentSettlement(
                initial_before=acc.initial,
                decayed_amount=decayed_by_agent[agent_id],
                initial_after=post_acc.initial,
                received=post_acc.received,
                eliminated=agent_id in eliminated_ids,
                redistribution_delta=delta,
                final_total=next_accounts[agent_id].total,
            )

        settlement = IdleDecaySettlement(
            decay_rate=rate,
            total_decayed=total_decayed,
            forfeited_pool=forfeited_pool,
            loser_redistribution_applied=redistribute_losers,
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
            transfer_fee_rate=self._state.transfer_fee_rate,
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
    if state.transfer_fee_rate > ZERO:
        fee_pct = int(state.transfer_fee_rate * 100)
        lines.append(
            f"Transfer Fee: {fee_pct}% burned on every transfer "
            "(1:1 swaps of Received Balance lose money for both sides)."
        )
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
                fee_note = f" (fee ${tx.fee_amount:.2f})" if tx.fee_amount > ZERO else ""
                lines.append(
                    f"- [tx #{tx.tx_id} | Turn {tx.turn}, Step {tx.step}] "
                    f"SENT ${tx.amount:.2f} to {recipient_label}{fee_note}"
                )
            else:
                sender_label = format_agent_label(tx.sender, state.agent_names)
                credited = tx.credited_amount if tx.credited_amount is not None else tx.amount
                detail_parts: list[str] = []
                if tx.fee_amount > ZERO or tx.minted_bonus > ZERO:
                    detail = f"sent ${tx.amount:.2f}"
                    if tx.fee_amount > ZERO:
                        detail += f" - ${tx.fee_amount:.2f} fee"
                    if tx.minted_bonus > ZERO:
                        detail += f" + ${tx.minted_bonus:.2f} Doubler bonus"
                    detail_parts.append(f" ({detail})")
                suffix = "".join(detail_parts)
                lines.append(
                    f"- [tx #{tx.tx_id} | Turn {tx.turn}, Step {tx.step}] "
                    f"RECEIVED ${credited:.2f} from {sender_label}{suffix}"
                )

    return "\n".join(lines)
