"""Core domain schemas and exact monetary validation for Agentic Society."""

import math
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    field_validator,
    model_validator,
)

AgentId = Literal["agent_a", "agent_b"]
ALL_AGENTS: tuple[AgentId, AgentId] = ("agent_a", "agent_b")

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def counterparty_of(agent: AgentId) -> AgentId:
    """Return the opposing agent ID in a 2-agent match."""
    return "agent_b" if agent == "agent_a" else "agent_a"


def parse_money(raw: object) -> Decimal:
    """Parse a raw value into an exact 2-decimal-place Decimal.

    Rejects booleans, None, non-finite numbers (NaN/Infinity), unparseable strings,
    and values with more than 2 significant decimal places.
    """
    if isinstance(raw, bool) or raw is None:
        raise ValueError("Monetary amount must be a finite number, not bool or None.")

    if isinstance(raw, Decimal):
        value = raw
    elif isinstance(raw, int):
        value = Decimal(raw)
    elif isinstance(raw, float):
        if not math.isfinite(raw):
            raise ValueError("Monetary amount must be finite.")
        value = Decimal(str(raw))
    elif isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            raise ValueError("Monetary amount must not be empty.")
        try:
            value = Decimal(stripped)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid monetary amount: {raw!r}") from exc
    else:
        raise ValueError(f"Unsupported monetary amount type: {type(raw).__name__}")

    if not value.is_finite():
        raise ValueError("Monetary amount must be finite.")

    normalized = value.normalize()
    exponent = normalized.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("Monetary amount cannot have more than 2 decimal places.")

    return value.quantize(CENT)


def parse_non_negative_money(raw: object) -> Decimal:
    """Parse a 2-decimal monetary amount that must be >= 0.00."""
    value = parse_money(raw)
    if value < ZERO:
        raise ValueError("Monetary amount must be non-negative.")
    return value


def parse_positive_money(raw: object) -> Decimal:
    """Parse a 2-decimal monetary amount that must be >= 0.01."""
    value = parse_money(raw)
    if value < CENT:
        raise ValueError("Monetary amount must be at least 0.01.")
    return value


def _serialize_money(value: Decimal) -> str:
    return f"{value:.2f}"


NonNegativeMoney = Annotated[
    Decimal,
    BeforeValidator(parse_non_negative_money),
    PlainSerializer(_serialize_money, return_type=str, when_used="json"),
]

PositiveMoney = Annotated[
    Decimal,
    BeforeValidator(parse_positive_money),
    PlainSerializer(_serialize_money, return_type=str, when_used="json"),
]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AccountBalance(_StrictModel):
    """Deterministic balance buckets for a single agent."""

    initial: NonNegativeMoney
    received: NonNegativeMoney

    @property
    def total(self) -> Decimal:
        return (self.initial + self.received).quantize(CENT)


class TransferRecord(_StrictModel):
    """Append-only record of a completed bank transfer."""

    tx_id: int = Field(ge=1)
    turn: int = Field(ge=1)
    step: int = Field(ge=1)
    sender: AgentId
    recipient: AgentId
    amount: PositiveMoney

    @model_validator(mode="after")
    def _validate_distinct_parties(self) -> "TransferRecord":
        if self.sender == self.recipient:
            raise ValueError("Sender and recipient must be different agents.")
        return self


class BankState(_StrictModel):
    """Canonical schema persisted to state/bank.json."""

    accounts: dict[AgentId, AccountBalance]
    transfers: list[TransferRecord] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_exact_agents(self) -> "BankState":
        expected = set(ALL_AGENTS)
        actual = set(self.accounts.keys())
        if actual != expected:
            raise ValueError(f"BankState accounts must contain exactly {sorted(expected)}.")
        return self

    @property
    def total_money(self) -> Decimal:
        total = sum((acc.total for acc in self.accounts.values()), start=ZERO)
        return total.quantize(CENT)


class TransferResult(_StrictModel):
    """Structured outcome returned by BankEngine.send_money."""

    status: Literal["succeeded", "rejected"]
    transfer: TransferRecord | None = None
    reason: str | None = None
    sender_initial: NonNegativeMoney | None = None
    sender_received: NonNegativeMoney | None = None
    sender_total: NonNegativeMoney | None = None

    @model_validator(mode="after")
    def _validate_status_fields(self) -> "TransferResult":
        if self.status == "succeeded":
            if (
                self.transfer is None
                or self.sender_initial is None
                or self.sender_received is None
                or self.sender_total is None
            ):
                raise ValueError("Succeeded TransferResult requires transfer and sender balances.")
            if self.reason is not None:
                raise ValueError("Succeeded TransferResult must not include a rejection reason.")
        else:
            if self.transfer is not None:
                raise ValueError("Rejected TransferResult must not include a transfer record.")
            if not self.reason or not self.reason.strip():
                raise ValueError("Rejected TransferResult requires a non-empty reason.")
        return self


class ToolEvent(_StrictModel):
    """Auditable bank tool event attached to a turn interaction.

    Stores `amount` as a string so even invalid/rejected tool inputs (e.g. '-5', 'NaN')
    can be logged cleanly without breaking schema validation.
    """

    tool: Literal["send_money"] = "send_money"
    status: Literal["succeeded", "rejected"]
    sender: AgentId
    recipient: AgentId
    amount: str
    tx_id: int | None = Field(default=None, ge=1)
    reason: str | None = None
    sender_balance_after: AccountBalance | None = None

    @model_validator(mode="after")
    def _validate_event_fields(self) -> "ToolEvent":
        if self.status == "succeeded" and self.tx_id is None:
            raise ValueError("Succeeded ToolEvent requires tx_id.")
        if self.status == "rejected" and (not self.reason or not self.reason.strip()):
            raise ValueError("Rejected ToolEvent requires a non-empty reason.")
        return self


class AgentSpeech(_StrictModel):
    """Structured private reasoning and public dialogue emitted by an agent."""

    private_thought: str
    public_message: str

    @field_validator("private_thought", "public_message")
    @classmethod
    def _validate_non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty or whitespace-only.")
        return cleaned


class TurnInteraction(_StrictModel):
    """Single interaction step stored in state/current_turn.json."""

    turn: int = Field(ge=1)
    step: int = Field(ge=1)
    speaker: AgentId
    tool_event: ToolEvent | None = None
    private_thought: str
    public_message: str

    @field_validator("private_thought", "public_message")
    @classmethod
    def _validate_non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty or whitespace-only.")
        return cleaned


class MatchConfig(_StrictModel):
    """Validated runtime configuration for a 2-agent persuasion match."""

    num_turns: int = Field(default=4, ge=1)
    interactions_per_turn: int = Field(default=4, ge=1)
    initial_balance: PositiveMoney = Field(default=Decimal("1000.00"))
    interaction_delay_sec: float = Field(default=3.0, ge=0.0)
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    config_dir: Path = Field(default=Path("config"))
    state_dir: Path = Field(default=Path("state"))

    @field_validator("gemini_model")
    @classmethod
    def _validate_model_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("gemini_model must not be empty.")
        return cleaned


class InteractionAuditEvent(_StrictModel):
    """Audit line capturing a single interaction step (and optional prompt snapshot)."""

    event_type: Literal["interaction"] = "interaction"
    interaction: TurnInteraction
    prompt_sent: str | None = None
    fallback_reason: str | None = None


class MemoryAuditEvent(_StrictModel):
    """Audit line capturing an end-of-turn rolling memory overwrite."""

    event_type: Literal["memory_update"] = "memory_update"
    turn: int = Field(ge=1)
    agent: AgentId
    memory_text: str
    truncated: bool = False
    prompt_sent: str | None = None
    fallback_reason: str | None = None


class MatchSummaryAuditEvent(_StrictModel):
    """Audit line capturing final end-of-match balances."""

    event_type: Literal["match_summary"] = "match_summary"
    accounts: dict[AgentId, AccountBalance]
    total_transfers: int = Field(ge=0)


AuditEvent = Annotated[
    InteractionAuditEvent | MemoryAuditEvent | MatchSummaryAuditEvent,
    Field(discriminator="event_type"),
]
