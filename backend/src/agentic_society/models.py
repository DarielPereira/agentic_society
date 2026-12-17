"""Core domain schemas and exact monetary validation for Agentic Society."""

import math
import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from pathlib import Path, PureWindowsPath
from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    field_validator,
    model_validator,
)

MIN_AGENTS = 2
MAX_AGENTS = 10
AGENT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
ONE = Decimal("1.00")
MAX_TRANSFER_FEE_RATE = Decimal("0.50")
DEFAULT_IDLE_DECAY_RATE = Decimal("0.50")
DEFAULT_TRANSFER_FEE_RATE = Decimal("0.05")
DEFAULT_DOUBLER_INITIAL_BALANCE = Decimal("400.00")


def parse_agent_id(raw: object) -> str:
    """Validate an immutable, path-safe agent identifier slug."""
    if not isinstance(raw, str):
        raise ValueError(f"Agent ID must be a string, got {type(raw).__name__}.")
    if not AGENT_ID_PATTERN.fullmatch(raw):
        raise ValueError(
            f"Invalid agent ID {raw!r}: must match {AGENT_ID_PATTERN.pattern!r} "
            "(1-32 lowercase alphanumeric chars, '_' or '-', starting with alphanumeric)."
        )
    return raw


AgentId = Annotated[str, BeforeValidator(parse_agent_id)]
ALL_AGENTS: tuple[str, str] = ("agent_a", "agent_b")


class AgentRole(StrEnum):
    """Hidden role assigned to an agent for a tournament match."""

    REGULAR = "regular"
    DOUBLER = "doubler"


class MemoryMode(StrEnum):
    """Memory persistence and reflection mode for tournaments."""

    GRAPH = "graph"
    MARKDOWN = "markdown"


class LLMProvider(StrEnum):
    """Supported live LLM backend providers."""

    GEMINI = "gemini"
    OPENAI_COMPATIBLE = "openai_compatible"


_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def is_loopback_url(url: str) -> bool:
    """Return True if `url` targets a local loopback host (e.g. local Ollama/vLLM)."""
    parsed = urlparse(url)
    return (parsed.hostname or "").lower() in _LOOPBACK_HOSTS


TOURNAMENT_SUBJECT = "tournament"


class TrustLevel(StrEnum):
    """Subjective trust rating held by an agent toward a counterparty."""

    UNKNOWN = "unknown"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class SuspectedRole(StrEnum):
    """Subjective hidden-role hypothesis held by an agent toward a counterparty."""

    UNKNOWN = "unknown"
    REGULAR = "regular"
    POSSIBLE_DOUBLER = "possible_doubler"
    LIKELY_DOUBLER = "likely_doubler"


class ClaimKind(StrEnum):
    """Category of an attributed dialogue claim or rumor."""

    CLAIMED_DOUBLER = "claimed_doubler"
    ACCUSED_DEFECTOR = "accused_defector"
    REPORTED_PAYOUT = "reported_payout"
    ALLIANCE_OFFER = "alliance_offer"
    FUTURE_PROMISE = "future_promise"
    OTHER = "other"


class ClaimStance(StrEnum):
    """Epistemic stance toward an attributed claim."""

    UNVERIFIED = "unverified"
    BELIEVED = "believed"
    DOUBTED = "doubted"
    CONTRADICTED = "contradicted"


def parse_claim_subject(raw: object) -> str:
    """Validate a claim subject as either a valid AgentId or literal 'tournament'."""
    if raw == TOURNAMENT_SUBJECT:
        return TOURNAMENT_SUBJECT
    return parse_agent_id(raw)


def counterparty_of(agent: str) -> str:
    """Return the opposing agent ID in a legacy 2-agent match."""
    return "agent_b" if agent == "agent_a" else "agent_a"


def format_agent_label(agent_id: str, agent_names: Mapping[str, str] | None = None) -> str:
    """Format an agent as 'ShortName (id)' when a distinct short name exists, else 'id'."""
    if agent_names:
        short_name = agent_names.get(agent_id, "").strip()
        if short_name and short_name != agent_id:
            return f"{short_name} ({agent_id})"
    return agent_id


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


def parse_decay_rate(raw: object) -> Decimal:
    """Parse an exact 2-decimal idle decay rate in [0.00, 1.00]."""
    value = parse_money(raw)
    if value < ZERO or value > ONE:
        raise ValueError("Decay rate must be between 0.00 and 1.00 inclusive.")
    return value


def parse_transfer_fee_rate(raw: object) -> Decimal:
    """Parse an exact 2-decimal transfer fee rate in [0.00, 0.50]."""
    value = parse_money(raw)
    if value < ZERO or value > MAX_TRANSFER_FEE_RATE:
        raise ValueError("Transfer fee rate must be between 0.00 and 0.50 inclusive.")
    return value


def _serialize_money(value: Decimal) -> str:
    return f"{value:.2f}"


SignedMoney = Annotated[
    Decimal,
    BeforeValidator(parse_money),
    PlainSerializer(_serialize_money, return_type=str, when_used="json"),
]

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

DecayRate = Annotated[
    Decimal,
    BeforeValidator(parse_decay_rate),
    PlainSerializer(_serialize_money, return_type=str, when_used="json"),
]

TransferFeeRate = Annotated[
    Decimal,
    BeforeValidator(parse_transfer_fee_rate),
    PlainSerializer(_serialize_money, return_type=str, when_used="json"),
]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AgentProfile(_StrictModel):
    """Roster entry pairing an immutable agent ID with a readable short name."""

    id: AgentId
    short_name: str
    prompt_file: str | None = None

    @field_validator("short_name")
    @classmethod
    def _validate_short_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("short_name must not be empty.")
        if len(cleaned) > 32:
            raise ValueError("short_name must be at most 32 characters.")
        if any(ord(ch) < 32 for ch in cleaned):
            raise ValueError("short_name must not contain control characters or newlines.")
        return cleaned

    @field_validator("prompt_file")
    @classmethod
    def _validate_prompt_file(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("prompt_file must not be empty when provided.")
        if cleaned.startswith(("/", "\\")) or PureWindowsPath(cleaned).drive:
            raise ValueError("prompt_file must be a relative path within config_dir.")
        segments = re.split(r"[/\\]", cleaned)
        if any(part == ".." for part in segments):
            raise ValueError("prompt_file must not contain parent-directory ('..') traversal.")
        return cleaned

    @property
    def resolved_prompt_file(self) -> str:
        return self.prompt_file if self.prompt_file is not None else f"agents/{self.id}.md"

    @property
    def display_label(self) -> str:
        return format_agent_label(self.id, {self.id: self.short_name})


class AccountBalance(_StrictModel):
    """Deterministic balance buckets for a single agent."""

    initial: NonNegativeMoney
    received: NonNegativeMoney

    @property
    def total(self) -> Decimal:
        return (self.initial + self.received).quantize(CENT)


class TransferRecord(_StrictModel):
    """Append-only record of a completed bank transfer with bucket & bonus accounting."""

    tx_id: int = Field(ge=1)
    turn: int = Field(ge=1)
    encounter: int = Field(default=1, ge=1)
    step: int = Field(ge=1)
    sender: AgentId
    recipient: AgentId
    amount: PositiveMoney
    from_initial: NonNegativeMoney | None = None
    from_received: NonNegativeMoney | None = None
    fee_amount: NonNegativeMoney = Field(default=ZERO)
    minted_bonus: NonNegativeMoney = Field(default=ZERO)
    credited_amount: NonNegativeMoney | None = None

    @model_validator(mode="after")
    def _validate_transfer_invariants(self) -> "TransferRecord":
        if self.sender == self.recipient:
            raise ValueError("Sender and recipient must be different agents.")

        if self.from_initial is None and self.from_received is None:
            self.from_initial = self.amount
            self.from_received = ZERO
        elif self.from_initial is None or self.from_received is None:
            raise ValueError("from_initial and from_received must both be provided together.")
        elif (self.from_initial + self.from_received).quantize(CENT) != self.amount:
            raise ValueError("from_initial + from_received must equal amount.")

        if self.fee_amount > self.amount:
            raise ValueError("fee_amount cannot exceed transfer amount.")

        expected_credited = (self.amount - self.fee_amount + self.minted_bonus).quantize(CENT)
        if self.credited_amount is None:
            self.credited_amount = expected_credited
        elif self.credited_amount != expected_credited:
            raise ValueError("credited_amount must equal amount - fee_amount + minted_bonus.")

        return self


class AgentSettlement(_StrictModel):
    """Per-agent breakdown recorded during end-of-match decay and loser redistribution."""

    initial_before: NonNegativeMoney
    decayed_amount: NonNegativeMoney
    initial_after: NonNegativeMoney
    received: NonNegativeMoney
    eliminated: bool = False
    redistribution_delta: SignedMoney = Field(default=ZERO)
    final_total: NonNegativeMoney

    @property
    def post_decay_total(self) -> Decimal:
        return (self.initial_after + self.received).quantize(CENT)

    @model_validator(mode="after")
    def _validate_settlement_math(self) -> "AgentSettlement":
        if (self.initial_before - self.decayed_amount).quantize(CENT) != self.initial_after:
            raise ValueError("initial_before - decayed_amount must equal initial_after.")
        expected_final = (self.initial_after + self.received + self.redistribution_delta).quantize(
            CENT
        )
        if expected_final != self.final_total:
            raise ValueError(
                "initial_after + received + redistribution_delta must equal final_total."
            )
        return self


class IdleDecaySettlement(_StrictModel):
    """End-of-match idle decay and loser redistribution snapshot in state/bank.json."""

    decay_rate: DecayRate
    total_decayed: NonNegativeMoney
    forfeited_pool: NonNegativeMoney = Field(default=ZERO)
    loser_redistribution_applied: bool = False
    accounts: dict[AgentId, AgentSettlement]

    @model_validator(mode="after")
    def _validate_totals(self) -> "IdleDecaySettlement":
        if not (MIN_AGENTS <= len(self.accounts) <= MAX_AGENTS):
            raise ValueError(
                f"Settlement must include between {MIN_AGENTS} and {MAX_AGENTS} agents."
            )
        computed = sum((entry.decayed_amount for entry in self.accounts.values()), start=ZERO)
        if computed.quantize(CENT) != self.total_decayed:
            raise ValueError("total_decayed must equal sum of per-agent decayed_amount values.")
        net_redistribution = sum(
            (entry.redistribution_delta for entry in self.accounts.values()), start=ZERO
        )
        if net_redistribution.quantize(CENT) != ZERO:
            raise ValueError("redistribution_delta values must sum to 0.00 (zero-sum split).")
        return self


class BankState(_StrictModel):
    """Canonical schema persisted to state/bank.json."""

    accounts: dict[AgentId, AccountBalance]
    roles: dict[AgentId, AgentRole] = Field(default_factory=dict)
    agent_names: dict[AgentId, str] = Field(default_factory=dict)
    starting_initial: dict[AgentId, NonNegativeMoney] | None = None
    transfer_fee_rate: TransferFeeRate = Field(default=ZERO)
    transfers: list[TransferRecord] = Field(default_factory=list)
    settlement: IdleDecaySettlement | None = None

    @model_validator(mode="after")
    def _validate_state_integrity(self) -> "BankState":
        if not (MIN_AGENTS <= len(self.accounts) <= MAX_AGENTS):
            raise ValueError(
                f"BankState accounts must contain between {MIN_AGENTS} and {MAX_AGENTS} agents."
            )

        account_ids = set(self.accounts.keys())

        if not self.roles:
            self.roles = {aid: AgentRole.REGULAR for aid in self.accounts}
        elif set(self.roles.keys()) != account_ids:
            raise ValueError("BankState roles keys must match accounts keys exactly.")

        if not self.agent_names:
            self.agent_names = {aid: aid for aid in self.accounts}
        else:
            if set(self.agent_names.keys()) != account_ids:
                raise ValueError("BankState agent_names keys must match accounts keys exactly.")
            cleaned_names: dict[str, str] = {}
            for aid, name in self.agent_names.items():
                cleaned = name.strip()
                if not cleaned:
                    raise ValueError(f"Agent short_name for {aid!r} must not be empty.")
                cleaned_names[aid] = cleaned
            self.agent_names = cleaned_names

        if self.starting_initial is not None and set(self.starting_initial.keys()) != account_ids:
            raise ValueError("BankState starting_initial keys must match accounts keys exactly.")

        for tx in self.transfers:
            if tx.sender not in account_ids or tx.recipient not in account_ids:
                raise ValueError(
                    f"Transfer #{tx.tx_id} references unknown agent "
                    f"({tx.sender} -> {tx.recipient})."
                )

        if self.settlement is not None and set(self.settlement.accounts.keys()) != account_ids:
            raise ValueError("BankState settlement accounts must match accounts keys exactly.")

        if self.starting_initial is not None:
            self.verify_conservation()

        return self

    @property
    def total_money(self) -> Decimal:
        total = sum((acc.total for acc in self.accounts.values()), start=ZERO)
        return total.quantize(CENT)

    @property
    def total_minted_bonus(self) -> Decimal:
        total = sum((tx.minted_bonus for tx in self.transfers), start=ZERO)
        return total.quantize(CENT)

    @property
    def total_fees_burned(self) -> Decimal:
        total = sum((tx.fee_amount for tx in self.transfers), start=ZERO)
        return total.quantize(CENT)

    @property
    def total_decayed(self) -> Decimal:
        return self.settlement.total_decayed if self.settlement is not None else ZERO

    @property
    def total_starting_initial(self) -> Decimal | None:
        if self.starting_initial is None:
            return None
        return sum(self.starting_initial.values(), start=ZERO).quantize(CENT)

    def verify_conservation(self) -> None:
        """Enforce exact Decimal ledger conservation across minting, fees, and idle decay."""
        starting = self.total_starting_initial
        if starting is None:
            raise ValueError(
                "Cannot verify bank conservation invariant without starting_initial balances."
            )
        expected = (
            starting + self.total_minted_bonus - self.total_fees_burned - self.total_decayed
        ).quantize(CENT)
        if self.total_money != expected:
            raise ValueError(
                f"Bank conservation invariant violated: expected ${expected:.2f}, "
                f"got ${self.total_money:.2f}."
            )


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
    fee_amount: str | None = None
    minted_bonus: str | None = None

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
    """Single interaction step stored in state/current_turn.json or current_encounter.json."""

    turn: int = Field(ge=1)
    encounter: int = Field(default=1, ge=1)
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
    """Validated runtime configuration for a persuasion match or tournament."""

    num_turns: int = Field(default=4, ge=1)
    interactions_per_turn: int = Field(default=4, ge=1)
    initial_balance: PositiveMoney = Field(default=Decimal("1000.00"))
    idle_decay_rate: DecayRate = Field(default=DEFAULT_IDLE_DECAY_RATE)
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


class TokenUsage(_StrictModel):
    """Aggregated token and prompt-cache-hit usage reported by an LLM provider."""

    input_tokens: int = Field(default=0, ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    calls: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _validate_cached_tokens(self) -> "TokenUsage":
        if self.cached_input_tokens > self.input_tokens:
            raise ValueError(
                f"cached_input_tokens ({self.cached_input_tokens}) cannot exceed "
                f"input_tokens ({self.input_tokens})."
            )
        return self

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def cache_hit_rate(self) -> float:
        return (self.cached_input_tokens / self.input_tokens) if self.input_tokens > 0 else 0.0

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            cached_input_tokens=self.cached_input_tokens + other.cached_input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            calls=self.calls + other.calls,
        )


class LLMConfig(_StrictModel):
    """Validated provider-agnostic LLM connection configuration."""

    provider: LLMProvider = Field(default=LLMProvider.GEMINI)
    model: str = Field(default="gemini-3.5-flash-lite")
    api_key: str | None = Field(default=None, repr=False)
    base_url: str | None = None
    prompt_cache_key: str | None = None
    timeout_sec: float = Field(default=60.0, gt=0.0)

    @field_validator("model")
    @classmethod
    def _validate_model(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("LLM model must not be empty.")
        return cleaned

    @field_validator("api_key", "prompt_cache_key")
    @classmethod
    def _normalize_optional_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().rstrip("/")
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError(
                f"Invalid base_url {value!r}: must start with http:// or https:// "
                "and include a host."
            )
        return cleaned

    @model_validator(mode="after")
    def _validate_provider_requirements(self) -> "LLMConfig":
        if self.provider == LLMProvider.OPENAI_COMPATIBLE and self.base_url is None:
            raise ValueError("base_url is required when provider is 'openai_compatible'.")
        return self

    def validate_credentials(self) -> None:
        """Verify credentials required for live (non-mock) execution."""
        if self.provider == LLMProvider.GEMINI:
            if not self.api_key:
                raise ValueError(
                    "An API key is required for provider 'gemini' "
                    "(set LLM_API_KEY or GEMINI_API_KEY)."
                )
            return
        assert self.base_url is not None
        if not self.api_key and not is_loopback_url(self.base_url):
            raise ValueError(
                "An API key is required for remote 'openai_compatible' endpoints "
                "(set LLM_API_KEY; omit only for local http://localhost or 127.0.0.1 servers)."
            )


class TournamentConfig(_StrictModel):
    """Validated runtime configuration for a 2-to-10-agent round-robin tournament."""

    num_rounds: int = Field(default=2, ge=1)
    interactions_per_encounter: int = Field(default=6, ge=1)
    initial_balance: PositiveMoney = Field(default=Decimal("1000.00"))
    doubler_initial_balance: PositiveMoney = Field(default=DEFAULT_DOUBLER_INITIAL_BALANCE)
    transfer_fee_rate: TransferFeeRate = Field(default=DEFAULT_TRANSFER_FEE_RATE)
    idle_decay_rate: DecayRate = Field(default=DEFAULT_IDLE_DECAY_RATE)
    num_doublers: int = Field(default=1, ge=0)
    uncertain_doubler: bool = Field(default=True)
    loser_redistribution: bool = Field(default=True)
    memory_mode: MemoryMode = Field(default=MemoryMode.GRAPH)
    seed: int | None = None
    num_agents: int | None = Field(default=None, ge=MIN_AGENTS, le=MAX_AGENTS)
    agent_ids: list[AgentId] | None = None
    interaction_delay_sec: float = Field(default=3.0, ge=0.0)
    llm_provider: LLMProvider = Field(default=LLMProvider.GEMINI)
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

    @model_validator(mode="after")
    def _validate_roster_selection(self) -> "TournamentConfig":
        if self.num_agents is not None and self.agent_ids is not None:
            raise ValueError("Cannot specify both num_agents and agent_ids.")
        if self.uncertain_doubler and self.num_doublers > 1:
            raise ValueError(
                "uncertain_doubler=True is only supported when num_doublers is 0 or 1."
            )
        if self.agent_ids is not None:
            if not (MIN_AGENTS <= len(self.agent_ids) <= MAX_AGENTS):
                raise ValueError(
                    f"agent_ids must contain between {MIN_AGENTS} and {MAX_AGENTS} agents."
                )
            if len(set(self.agent_ids)) != len(self.agent_ids):
                raise ValueError("agent_ids must not contain duplicate agent IDs.")
        return self


class VerifiedCounterpartyStats(_StrictModel):
    """Layer 1 (deterministic Python-only): verified encounter & bank cashflow with one opponent."""

    encounters_met: int = Field(default=0, ge=0)
    sent_count: int = Field(default=0, ge=0)
    total_sent: NonNegativeMoney = Field(default=ZERO)
    received_count: int = Field(default=0, ge=0)
    total_received: NonNegativeMoney = Field(default=ZERO)
    net_flow: SignedMoney = Field(default=ZERO)
    last_round_met: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _validate_net_flow(self) -> "VerifiedCounterpartyStats":
        expected = (self.total_received - self.total_sent).quantize(CENT)
        if self.net_flow != expected:
            raise ValueError(
                f"net_flow ({self.net_flow:.2f}) must equal total_received - total_sent "
                f"({expected:.2f})."
            )
        return self


class OpponentBelief(_StrictModel):
    """Layer 2 (subjective): per-opponent trust, role hypothesis, and concise note."""

    trust: TrustLevel = TrustLevel.UNKNOWN
    suspected_role: SuspectedRole = SuspectedRole.UNKNOWN
    note: str = ""

    @field_validator("note")
    @classmethod
    def _strip_note(cls, value: str) -> str:
        return value.strip()


class AttributedClaim(_StrictModel):
    """Layer 2 (subjective): attributed hearsay/dialogue claim with explicit provenance."""

    claim_id: int = Field(ge=1)
    source: AgentId
    subject: str
    kind: ClaimKind
    summary: str = Field(min_length=1)
    round: int = Field(ge=1)
    stance: ClaimStance = ClaimStance.UNVERIFIED

    @field_validator("subject")
    @classmethod
    def _validate_subject(cls, value: str) -> str:
        return parse_claim_subject(value)

    @field_validator("summary")
    @classmethod
    def _validate_summary(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Claim summary must not be empty.")
        return cleaned


class AgentBeliefGraph(_StrictModel):
    """Persisted two-layer subjective belief graph for one agent (`state/beliefs/<id>.json`)."""

    agent_id: AgentId
    verified: dict[AgentId, VerifiedCounterpartyStats] = Field(default_factory=dict)
    beliefs: dict[AgentId, OpponentBelief] = Field(default_factory=dict)
    claims: list[AttributedClaim] = Field(default_factory=list)
    strategic_plan: str = ""
    next_claim_id: int = Field(default=1, ge=1)

    @field_validator("strategic_plan")
    @classmethod
    def _strip_plan(cls, value: str) -> str:
        return value.strip()


class OpponentBeliefUpdate(_StrictModel):
    """Delta update targeting one counterparty's subjective belief."""

    agent_id: str
    trust: TrustLevel | None = None
    suspected_role: SuspectedRole | None = None
    note: str | None = None


class NewClaimInput(_StrictModel):
    """Delta input for recording a new attributed dialogue claim."""

    source: str
    subject: str
    kind: ClaimKind = ClaimKind.OTHER
    summary: str
    stance: ClaimStance = ClaimStance.UNVERIFIED


class ClaimStanceUpdate(_StrictModel):
    """Delta update modifying the epistemic stance on an existing claim by ID."""

    claim_id: int = Field(ge=1)
    stance: ClaimStance


class BeliefGraphPatch(_StrictModel):
    """Structured delta patch emitted by an agent during post-encounter reflection."""

    belief_updates: list[OpponentBeliefUpdate] = Field(default_factory=list)
    new_claims: list[NewClaimInput] = Field(default_factory=list)
    claim_stance_updates: list[ClaimStanceUpdate] = Field(default_factory=list)
    strategic_plan: str | None = None


class TournamentSetupAuditEvent(_StrictModel):
    """Audit line capturing initial tournament seed, roster, roles, and rules."""

    event_type: Literal["tournament_setup"] = "tournament_setup"
    seed: int
    roster: list[AgentProfile]
    roles: dict[AgentId, AgentRole]
    num_rounds: int = Field(ge=1)
    interactions_per_encounter: int = Field(ge=1)
    initial_balance: PositiveMoney
    doubler_initial_balance: PositiveMoney | None = None
    transfer_fee_rate: TransferFeeRate = Field(default=ZERO)
    idle_decay_rate: DecayRate
    num_doublers: int = Field(ge=0)
    uncertain_doubler: bool = False
    loser_redistribution: bool = False
    memory_mode: MemoryMode = Field(default=MemoryMode.GRAPH)


class InteractionAuditEvent(_StrictModel):
    """Audit line capturing a single interaction step (and optional prompt snapshot)."""

    event_type: Literal["interaction"] = "interaction"
    interaction: TurnInteraction
    prompt_sent: str | None = None
    fallback_reason: str | None = None


class MemoryAuditEvent(_StrictModel):
    """Audit line capturing a post-encounter / end-of-turn rolling memory overwrite."""

    event_type: Literal["memory_update"] = "memory_update"
    turn: int = Field(ge=1)
    encounter: int = Field(default=1, ge=1)
    agent: AgentId
    memory_text: str
    truncated: bool = False
    prompt_sent: str | None = None
    fallback_reason: str | None = None


class BeliefUpdateAuditEvent(_StrictModel):
    """Audit line capturing a post-encounter belief graph snapshot."""

    event_type: Literal["belief_update"] = "belief_update"
    turn: int = Field(ge=1)
    encounter: int = Field(default=1, ge=1)
    agent: AgentId
    belief_graph: AgentBeliefGraph
    truncated: bool = False
    prompt_sent: str | None = None
    fallback_reason: str | None = None


class MatchSummaryAuditEvent(_StrictModel):
    """Audit line capturing final end-of-match balances."""

    event_type: Literal["match_summary"] = "match_summary"
    accounts: dict[AgentId, AccountBalance]
    total_transfers: int = Field(ge=0)
    roles: dict[AgentId, AgentRole] | None = None
    settlement: IdleDecaySettlement | None = None
    seed: int | None = None
    token_usage: TokenUsage | None = None


AuditEvent = Annotated[
    TournamentSetupAuditEvent
    | InteractionAuditEvent
    | MemoryAuditEvent
    | BeliefUpdateAuditEvent
    | MatchSummaryAuditEvent,
    Field(discriminator="event_type"),
]
