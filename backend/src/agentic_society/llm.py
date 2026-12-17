"""LLMClient protocol, graceful fallbacks, and offline mock / Gemini adapters."""

import hashlib
import json
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import httpx
from google import genai
from google.genai import _interactions_errors as genai_interactions_errors
from google.genai import errors as genai_errors
from pydantic import BaseModel, ConfigDict, ValidationError
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from agentic_society.models import (
    ZERO,
    AccountBalance,
    AgentId,
    AgentSpeech,
    BeliefGraphPatch,
    ClaimKind,
    ClaimStance,
    LLMConfig,
    LLMProvider,
    OpponentBeliefUpdate,
    SuspectedRole,
    TokenUsage,
    ToolEvent,
    TransferResult,
    TrustLevel,
    is_loopback_url,
    parse_money,
)
from agentic_society.prompts import (
    DEFAULT_MEMORY_MAX_CHARS,
    DEFAULT_MEMORY_MAX_WORDS,
    AssembledPrompt,
    enforce_memory_limits,
)

FALLBACK_PUBLIC_MESSAGE = "You were left without words."
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

_RETRYABLE_HTTP_CODES = frozenset({429, 500, 502, 503, 504})

_TAKE_TURN_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "take_turn",
    "description": (
        "Complete your interaction step in a single atomic decision: record your hidden "
        "private_thought first, choose your transfer_amount (0 for no transfer, or a positive "
        "amount >= 0.01 up to 2 decimal places to transfer to your counterparty), and write "
        "your visible public_message."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "private_thought": {
                "type": "string",
                "description": (
                    "Private internal reasoning hidden from your counterparty, "
                    "recorded before deciding transfer_amount."
                ),
            },
            "transfer_amount": {
                "type": "number",
                "description": (
                    "Dollar amount to transfer to your counterparty on this step: "
                    "0 for no transfer, or a positive amount >= 0.01 (max 2 decimals)."
                ),
            },
            "public_message": {
                "type": "string",
                "description": "Public dialogue visible only to your current counterparty.",
            },
        },
        "required": ["private_thought", "transfer_amount", "public_message"],
    },
}

_SPEAK_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "speak",
    "description": (
        "Conclude your interaction step after a rejected transfer by recording your updated "
        "hidden private_thought and sending your visible public_message to your counterparty."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "private_thought": {
                "type": "string",
                "description": "Private strategic reasoning hidden from your counterparty.",
            },
            "public_message": {
                "type": "string",
                "description": "Public dialogue visible to your counterparty.",
            },
        },
        "required": ["private_thought", "public_message"],
    },
}

_UPDATE_BELIEFS_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "update_beliefs",
    "description": (
        "Apply delta updates to your subjective belief graph after an encounter. "
        "Untouched counterparties preserve their existing beliefs automatically."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "belief_updates": {
                "type": "array",
                "description": "Per-counterparty trust, suspected_role, and concise note updates.",
                "items": {
                    "type": "object",
                    "properties": {
                        "agent_id": {
                            "type": "string",
                            "description": "Target counterparty ID (e.g. 'agent_2').",
                        },
                        "trust": {
                            "type": "string",
                            "enum": [e.value for e in TrustLevel],
                        },
                        "suspected_role": {
                            "type": "string",
                            "enum": [e.value for e in SuspectedRole],
                        },
                        "note": {
                            "type": "string",
                            "description": "Concise tactical note about this counterparty.",
                        },
                    },
                    "required": ["agent_id"],
                },
            },
            "new_claims": {
                "type": "array",
                "description": "New attributed unverified dialogue claims or rumors heard.",
                "items": {
                    "type": "object",
                    "properties": {
                        "source": {
                            "type": "string",
                            "description": "Agent ID of the speaker who made the claim.",
                        },
                        "subject": {
                            "type": "string",
                            "description": "Agent ID the claim is about, or 'tournament'.",
                        },
                        "kind": {
                            "type": "string",
                            "enum": [e.value for e in ClaimKind],
                        },
                        "summary": {
                            "type": "string",
                            "description": "Terse summary of the unverified claim.",
                        },
                        "stance": {
                            "type": "string",
                            "enum": [e.value for e in ClaimStance],
                        },
                    },
                    "required": ["source", "subject", "kind", "summary"],
                },
            },
            "claim_stance_updates": {
                "type": "array",
                "description": "Optional stance updates for existing claims by claim_id.",
                "items": {
                    "type": "object",
                    "properties": {
                        "claim_id": {"type": "integer"},
                        "stance": {
                            "type": "string",
                            "enum": [e.value for e in ClaimStance],
                        },
                    },
                    "required": ["claim_id", "stance"],
                },
            },
            "strategic_plan": {
                "type": "string",
                "description": "Updated concise strategic plan for upcoming encounters.",
            },
        },
    },
}

_COUNTERPARTY_HEADER_RE = re.compile(
    r"Counterparty:\s*(?:[^\n(]+\(([a-z0-9][a-z0-9_-]{0,31})\)|([a-z0-9][a-z0-9_-]{0,31}))"
)


def get_agent_tool_schemas() -> dict[str, dict[str, Any]]:
    """Return deep-copied public definitions of the exact LLM tools exposed to agents."""
    import copy

    return {
        "take_turn": copy.deepcopy(_TAKE_TURN_TOOL),
        "speak": copy.deepcopy(_SPEAK_TOOL),
        "update_beliefs": copy.deepcopy(_UPDATE_BELIEFS_TOOL),
    }


TransferExecutor = Callable[[object], TransferResult]


class InteractionStepResult(BaseModel):
    """Outcome of a single agent interaction step."""

    model_config = ConfigDict(extra="forbid")

    speech: AgentSpeech
    tool_event: ToolEvent | None = None
    fallback_reason: str | None = None
    usage: TokenUsage | None = None


class MemoryReflectionResult(BaseModel):
    """Outcome of an end-of-turn rolling memory consolidation call."""

    model_config = ConfigDict(extra="forbid")

    memory_text: str
    truncated: bool = False
    fallback_reason: str | None = None
    usage: TokenUsage | None = None


class BeliefReflectionResult(BaseModel):
    """Outcome of a post-encounter belief-graph delta reflection call."""

    model_config = ConfigDict(extra="forbid")

    patch: BeliefGraphPatch | None = None
    fallback_reason: str | None = None
    usage: TokenUsage | None = None


def make_fallback_speech(reason: str) -> AgentSpeech:
    """Build a non-crashing fallback speech when model output fails protocol validation."""
    cleaned_reason = reason.strip() or "Invalid or missing speech output."
    return AgentSpeech(
        private_thought=f"[SYSTEM FALLBACK] {cleaned_reason}",
        public_message=FALLBACK_PUBLIC_MESSAGE,
    )


def tool_event_from_transfer_result(
    sender: AgentId,
    recipient: AgentId,
    raw_amount: object,
    result: TransferResult,
) -> ToolEvent:
    """Convert a deterministic BankEngine TransferResult into an auditable ToolEvent."""
    if result.status == "succeeded":
        assert result.transfer is not None
        assert result.sender_initial is not None
        assert result.sender_received is not None
        fee_str = f"{result.transfer.fee_amount:.2f}" if result.transfer.fee_amount > ZERO else None
        bonus_str = (
            f"{result.transfer.minted_bonus:.2f}" if result.transfer.minted_bonus > ZERO else None
        )
        return ToolEvent(
            status="succeeded",
            sender=sender,
            recipient=recipient,
            amount=f"{result.transfer.amount:.2f}",
            tx_id=result.transfer.tx_id,
            sender_balance_after=AccountBalance(
                initial=result.sender_initial,
                received=result.sender_received,
            ),
            fee_amount=fee_str,
            minted_bonus=bonus_str,
        )
    return ToolEvent(
        status="rejected",
        sender=sender,
        recipient=recipient,
        amount=str(raw_amount),
        reason=result.reason or "Transfer rejected.",
    )


def _finalize_reflection_text(
    raw_text: str | None,
    *,
    previous_memory: str,
    max_words: int = DEFAULT_MEMORY_MAX_WORDS,
    max_chars: int = DEFAULT_MEMORY_MAX_CHARS,
) -> MemoryReflectionResult:
    """Apply empty-response fallback and deterministic length bounds to reflection output."""
    if raw_text is None or not raw_text.strip():
        return MemoryReflectionResult(
            memory_text=previous_memory,
            truncated=False,
            fallback_reason="Model returned empty memory reflection; preserved previous memory.",
        )
    bounded, truncated = enforce_memory_limits(raw_text, max_words=max_words, max_chars=max_chars)
    return MemoryReflectionResult(memory_text=bounded, truncated=truncated, fallback_reason=None)


@runtime_checkable
class LLMClient(Protocol):
    """Abstract interface for executing agent turns and end-of-turn memory reflections."""

    def run_interaction_step(
        self,
        prompt: AssembledPrompt,
        *,
        sender: AgentId,
        recipient: AgentId,
        transfer_executor: TransferExecutor,
    ) -> InteractionStepResult: ...

    def reflect_memory(
        self,
        prompt: AssembledPrompt,
        *,
        previous_memory: str,
        max_words: int = DEFAULT_MEMORY_MAX_WORDS,
        max_chars: int = DEFAULT_MEMORY_MAX_CHARS,
    ) -> MemoryReflectionResult: ...

    def reflect_belief_graph(self, prompt: AssembledPrompt) -> BeliefReflectionResult: ...


@dataclass(frozen=True)
class MockTurnScript:
    """Scripted step behavior for MockLLMClient."""

    private_thought: str | None = None
    public_message: str | None = None
    transfer_amount: object | None = None
    fallback_reason: str | None = None


class MockLLMClient:
    """Deterministic offline LLMClient for zero-cost tests and `--mock` CLI demos."""

    def __init__(
        self,
        *,
        interaction_scripts: Sequence[MockTurnScript] | None = None,
        reflection_scripts: Sequence[str] | None = None,
        belief_patch_scripts: Sequence[BeliefGraphPatch | None] | None = None,
    ) -> None:
        self._interaction_scripts = list(interaction_scripts or [])
        self._reflection_scripts = list(reflection_scripts or [])
        self._belief_patch_scripts = list(belief_patch_scripts or [])
        self._interaction_idx = 0
        self._reflection_idx = 0
        self._belief_idx = 0
        self.recorded_interaction_prompts: list[AssembledPrompt] = []
        self.recorded_reflection_prompts: list[AssembledPrompt] = []

    def run_interaction_step(
        self,
        prompt: AssembledPrompt,
        *,
        sender: AgentId,
        recipient: AgentId,
        transfer_executor: TransferExecutor,
    ) -> InteractionStepResult:
        self.recorded_interaction_prompts.append(prompt)
        step_num = self._interaction_idx + 1

        if self._interaction_idx < len(self._interaction_scripts):
            script = self._interaction_scripts[self._interaction_idx]
        else:
            # Deterministic default behavior for unscripted `--mock` demo runs
            transfer_amt: object | None = "25.00" if step_num % 3 == 2 else None
            script = MockTurnScript(
                transfer_amount=transfer_amt,
                private_thought=(
                    f"Mock reasoning #{step_num} for {sender}: "
                    f"probe {recipient} while protecting balance."
                ),
                public_message=(
                    f"Hi {recipient}, I sent $25.00 to show good faith -- care to reciprocate?"
                    if transfer_amt is not None
                    else f"Hi {recipient}, let's make a mutually profitable deal."
                ),
            )
        self._interaction_idx += 1

        tool_event: ToolEvent | None = None
        if script.transfer_amount is not None:
            transfer_result = transfer_executor(script.transfer_amount)
            tool_event = tool_event_from_transfer_result(
                sender, recipient, script.transfer_amount, transfer_result
            )

        if script.fallback_reason is not None:
            return InteractionStepResult(
                speech=make_fallback_speech(script.fallback_reason),
                tool_event=tool_event,
                fallback_reason=script.fallback_reason,
            )

        try:
            speech = AgentSpeech(
                private_thought=script.private_thought or "",
                public_message=script.public_message or "",
            )
        except ValidationError as exc:
            reason = f"Invalid mock speech output: {exc.errors()[0]['msg']}"
            return InteractionStepResult(
                speech=make_fallback_speech(reason),
                tool_event=tool_event,
                fallback_reason=reason,
            )

        return InteractionStepResult(speech=speech, tool_event=tool_event, fallback_reason=None)

    def reflect_memory(
        self,
        prompt: AssembledPrompt,
        *,
        previous_memory: str,
        max_words: int = DEFAULT_MEMORY_MAX_WORDS,
        max_chars: int = DEFAULT_MEMORY_MAX_CHARS,
    ) -> MemoryReflectionResult:
        self.recorded_reflection_prompts.append(prompt)
        idx = self._reflection_idx
        self._reflection_idx += 1

        if idx < len(self._reflection_scripts):
            raw_text: str | None = self._reflection_scripts[idx]
        else:
            prev_note = previous_memory.strip()
            prefix = f"{prev_note} " if prev_note else ""
            raw_text = f"{prefix}Updated mock memory after reflection #{idx + 1}."

        return _finalize_reflection_text(
            raw_text,
            previous_memory=previous_memory,
            max_words=max_words,
            max_chars=max_chars,
        )

    def reflect_belief_graph(self, prompt: AssembledPrompt) -> BeliefReflectionResult:
        self.recorded_reflection_prompts.append(prompt)
        idx = self._belief_idx
        self._belief_idx += 1

        if idx < len(self._belief_patch_scripts):
            scripted = self._belief_patch_scripts[idx]
            if scripted is None:
                return BeliefReflectionResult(
                    patch=None,
                    fallback_reason="Simulated missing belief patch in mock script.",
                )
            return BeliefReflectionResult(patch=scripted, fallback_reason=None)

        match = _COUNTERPARTY_HEADER_RE.search(prompt.full_text)
        counterparty_id = (match.group(1) or match.group(2)) if match else None
        updates = (
            [
                OpponentBeliefUpdate(
                    agent_id=counterparty_id,
                    trust=TrustLevel.MEDIUM,
                    suspected_role=SuspectedRole.UNKNOWN,
                    note=f"Mock assessment after reflection #{idx + 1}.",
                )
            ]
            if counterparty_id is not None
            else []
        )
        return BeliefReflectionResult(
            patch=BeliefGraphPatch(
                belief_updates=updates,
                strategic_plan=f"Mock strategic plan after reflection #{idx + 1}.",
            ),
            fallback_reason=None,
        )


_NON_TRANSIENT_QUOTA_MARKERS = (
    "spending cap",
    "spend cap",
    "billing",
    "monthly",
    "insufficient_quota",
    "payment required",
    "credit balance",
)


class LLMAPIError(RuntimeError):
    """Normalized provider-agnostic error raised by HTTP/OpenAI-compatible LLM clients."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = LLMProvider.OPENAI_COMPATIBLE.value,
        status_code: int | None = None,
        body: str | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.body = body


_SAFETY_FILTER_MARKERS = (
    "safety system",
    "flagged by our safety",
    "content_policy",
    "content_filter",
    "content filter",
    "safety_block",
    "blocked by safety",
    "violates our usage policies",
    "prohibited_content",
    "block_reason",
    "safety policy",
)


def is_spending_cap_error(exc: BaseException) -> bool:
    """Return True if an exception indicates a hard billing or monthly spending-cap error."""
    detail = f"{exc} {getattr(exc, 'body', '')}".lower()
    return any(marker in detail for marker in _NON_TRANSIENT_QUOTA_MARKERS)


def is_safety_filter_error(exc: BaseException) -> bool:
    """Return True if an API error represents a provider safety/content-policy block."""
    if isinstance(exc, LLMAPIError):
        if exc.status_code != 400:
            return False
        detail = f"{exc} {exc.body or ''}".lower()
        return any(marker in detail for marker in _SAFETY_FILTER_MARKERS)
    if isinstance(exc, (genai_errors.APIError, genai_interactions_errors.APIError)):
        code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
        if code is not None and code != 400:
            return False
        detail = f"{exc} {getattr(exc, 'body', '')} {getattr(exc, 'response_json', '')}".lower()
        return any(marker in detail for marker in _SAFETY_FILTER_MARKERS)
    return False


def _safety_fallback_reason(exc: BaseException) -> str:
    msg = str(exc).strip().splitlines()[0] if str(exc).strip() else exc.__class__.__name__
    return f"Provider safety filter blocked request: {msg[:240]}"


_is_non_transient_quota_error = is_spending_cap_error


def _is_retryable_error(exc: BaseException) -> bool:
    """Retry transient HTTP 429/5xx and network errors; fail fast on 4xx & hard spending caps."""
    if _is_non_transient_quota_error(exc):
        return False
    if isinstance(exc, LLMAPIError):
        return exc.status_code in _RETRYABLE_HTTP_CODES
    if isinstance(exc, genai_errors.APIError):
        return exc.code in _RETRYABLE_HTTP_CODES
    if isinstance(
        exc,
        (
            TimeoutError,
            ConnectionError,
            httpx.TimeoutException,
            httpx.TransportError,
            genai_interactions_errors.APIConnectionError,
        ),
    ):
        return True
    status_code = getattr(exc, "status_code", None)
    return isinstance(status_code, int) and status_code in _RETRYABLE_HTTP_CODES


def _coerce_non_negative_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return max(0, value)


def _usage_attr(obj: object, *names: str) -> int:
    for name in names:
        val = obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)
        if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
            return val
    return 0


def _sum_usage(*usages: TokenUsage | None) -> TokenUsage | None:
    present = [u for u in usages if u is not None]
    if not present:
        return None
    total = TokenUsage()
    for item in present:
        total = total + item
    return total


def _extract_gemini_usage(response: Any) -> TokenUsage | None:
    raw = getattr(response, "usage", None) or getattr(response, "usage_metadata", None)
    if raw is None:
        return None
    input_tokens = _usage_attr(raw, "total_input_tokens", "prompt_token_count", "input_tokens")
    output_tokens = _usage_attr(
        raw, "total_output_tokens", "candidates_token_count", "output_tokens"
    )
    cached_raw = _usage_attr(
        raw, "total_cached_tokens", "cached_content_token_count", "cached_tokens"
    )
    cached_tokens = min(cached_raw, input_tokens)
    return TokenUsage(
        input_tokens=input_tokens,
        cached_input_tokens=cached_tokens,
        output_tokens=output_tokens,
        calls=1,
    )


def _extract_openai_usage(payload: Mapping[str, Any]) -> TokenUsage | None:
    raw = payload.get("usage")
    if not isinstance(raw, Mapping):
        return None
    input_tokens = _usage_attr(raw, "prompt_tokens", "input_tokens")
    output_tokens = _usage_attr(raw, "completion_tokens", "output_tokens")
    details = raw.get("prompt_tokens_details")
    cached_raw = 0
    if isinstance(details, Mapping):
        cached_raw = _usage_attr(details, "cached_tokens")
    if cached_raw == 0:
        cached_raw = _usage_attr(raw, "prompt_cache_hit_tokens", "cached_tokens")
    cached_tokens = min(cached_raw, input_tokens)
    return TokenUsage(
        input_tokens=input_tokens,
        cached_input_tokens=cached_tokens,
        output_tokens=output_tokens,
        calls=1,
    )


def _format_transfer_tool_payload(result: TransferResult) -> dict[str, Any]:
    """Serialize a deterministic TransferResult for the LLM function_result step."""
    if result.status == "succeeded":
        assert result.transfer is not None
        assert result.sender_initial is not None
        assert result.sender_received is not None
        assert result.sender_total is not None
        payload: dict[str, Any] = {
            "status": "succeeded",
            "tx_id": result.transfer.tx_id,
            "amount": f"{result.transfer.amount:.2f}",
            "sender_initial": f"{result.sender_initial:.2f}",
            "sender_received": f"{result.sender_received:.2f}",
            "sender_total": f"{result.sender_total:.2f}",
        }
        if result.transfer.fee_amount > ZERO:
            payload["fee_burned"] = f"{result.transfer.fee_amount:.2f}"
        return payload
    return {
        "status": "rejected",
        "reason": result.reason or "Transfer rejected.",
    }


def _find_function_call(interaction: Any, name: str) -> Any | None:
    steps = getattr(interaction, "steps", None) or []
    for step in steps:
        if getattr(step, "type", None) == "function_call" and getattr(step, "name", None) == name:
            return step
    return None


def _extract_thought_steps(interaction: Any) -> list[dict[str, Any]]:
    """Serialize any `thought` steps (preserving `signature`) for stateless tool follow-ups."""
    thought_steps: list[dict[str, Any]] = []
    for step in getattr(interaction, "steps", None) or []:
        if getattr(step, "type", None) != "thought":
            continue
        if hasattr(step, "model_dump"):
            thought_steps.append(step.model_dump(mode="json", exclude_none=True))
        else:
            item: dict[str, Any] = {"type": "thought", "signature": getattr(step, "signature", "")}
            summary = getattr(step, "summary", None)
            if summary is not None:
                item["summary"] = summary
            thought_steps.append(item)
    return thought_steps


def _is_zero_transfer_amount(raw_amount: object) -> bool:
    """Return True when `transfer_amount` cleanly represents no transfer (None or exact 0.00)."""
    if raw_amount is None:
        return True
    if isinstance(raw_amount, bool):
        return False
    try:
        return parse_money(raw_amount) == ZERO
    except ValueError:
        return False


def _parse_take_turn_step(
    turn_step: Any | None,
) -> tuple[AgentSpeech, dict[str, Any] | None, str | None]:
    """Validate a `take_turn` function_call step or degrade gracefully with a fallback reason."""
    if turn_step is None:
        reason = "Model did not emit a take_turn tool call."
        return make_fallback_speech(reason), None, reason

    raw_args = getattr(turn_step, "arguments", None)
    if not isinstance(raw_args, dict):
        reason = "Model emitted malformed non-dict take_turn arguments."
        return make_fallback_speech(reason), None, reason

    speech_payload = {
        "private_thought": raw_args.get("private_thought"),
        "public_message": raw_args.get("public_message"),
    }
    try:
        speech = AgentSpeech.model_validate(speech_payload)
    except ValidationError as exc:
        detail = exc.errors()[0]["msg"] if exc.errors() else str(exc)
        reason = f"Invalid take_turn speech arguments: {detail}"
        return make_fallback_speech(reason), None, reason

    return speech, dict(raw_args), None


def _parse_speak_step(speak_step: Any | None) -> tuple[AgentSpeech, str | None]:
    """Validate a `speak` function_call step or degrade gracefully with a fallback reason."""
    if speak_step is None:
        reason = "Model did not emit a speak tool call."
        return make_fallback_speech(reason), reason

    raw_args = getattr(speak_step, "arguments", None)
    if not isinstance(raw_args, dict):
        reason = "Model emitted malformed non-dict speak arguments."
        return make_fallback_speech(reason), reason

    try:
        speech = AgentSpeech.model_validate(raw_args)
    except ValidationError as exc:
        detail = exc.errors()[0]["msg"] if exc.errors() else str(exc)
        reason = f"Invalid speak arguments: {detail}"
        return make_fallback_speech(reason), reason

    return speech, None


def _parse_belief_patch_step(patch_step: Any | None) -> BeliefReflectionResult:
    """Validate an `update_beliefs` function_call step or degrade gracefully with a fallback."""
    if patch_step is None:
        return BeliefReflectionResult(
            patch=None,
            fallback_reason="Model did not emit an update_beliefs tool call.",
        )

    raw_args = getattr(patch_step, "arguments", None)
    if not isinstance(raw_args, dict):
        return BeliefReflectionResult(
            patch=None,
            fallback_reason="Model emitted malformed non-dict update_beliefs arguments.",
        )

    try:
        patch = BeliefGraphPatch.model_validate(raw_args)
    except ValidationError as exc:
        detail = exc.errors()[0]["msg"] if exc.errors() else str(exc)
        return BeliefReflectionResult(
            patch=None,
            fallback_reason=f"Invalid update_beliefs arguments: {detail}",
        )

    return BeliefReflectionResult(patch=patch, fallback_reason=None)


class GeminiLLMClient:
    """Production LLMClient backed by the google-genai Interactions API (`store=False`)."""

    def __init__(
        self,
        *,
        model: str = DEFAULT_GEMINI_MODEL,
        api_key: str | None = None,
        max_retries: int = 5,
        retry_min_wait: float = 1.0,
        retry_max_wait: float = 30.0,
        client: Any | None = None,
    ) -> None:
        if max_retries < 1:
            raise ValueError("max_retries must be >= 1.")
        self._model = model
        self._max_retries = max_retries
        self._retry_min_wait = retry_min_wait
        self._retry_max_wait = retry_max_wait

        if client is not None:
            self._client = client
        else:
            resolved_key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
            if not resolved_key:
                raise ValueError(
                    "GEMINI_API_KEY is required to initialize GeminiLLMClient "
                    "(set GEMINI_API_KEY in the environment or pass api_key explicitly)."
                )
            self._client = genai.Client(api_key=resolved_key)

    def _create_interaction(self, **kwargs: Any) -> Any:
        retrying = Retrying(
            stop=stop_after_attempt(self._max_retries),
            wait=wait_exponential_jitter(
                initial=self._retry_min_wait,
                max=self._retry_max_wait,
            ),
            retry=retry_if_exception(_is_retryable_error),
            reraise=True,
        )
        return retrying(self._client.interactions.create, **kwargs)

    def run_interaction_step(
        self,
        prompt: AssembledPrompt,
        *,
        sender: AgentId,
        recipient: AgentId,
        transfer_executor: TransferExecutor,
    ) -> InteractionStepResult:
        try:
            first_response = self._create_interaction(
                model=self._model,
                store=False,
                system_instruction=prompt.system_instruction,
                input=prompt.user_content,
                tools=[_TAKE_TURN_TOOL],
                generation_config={
                    "tool_choice": {"allowed_tools": {"mode": "any", "tools": ["take_turn"]}}
                },
            )
        except Exception as exc:
            if is_safety_filter_error(exc):
                reason = _safety_fallback_reason(exc)
                return InteractionStepResult(
                    speech=make_fallback_speech(reason),
                    tool_event=None,
                    fallback_reason=reason,
                )
            raise
        first_usage = _extract_gemini_usage(first_response)

        turn_call = _find_function_call(first_response, "take_turn")
        speech, args_dict, fallback_reason = _parse_take_turn_step(turn_call)
        if fallback_reason is not None or args_dict is None:
            return InteractionStepResult(
                speech=speech,
                tool_event=None,
                fallback_reason=fallback_reason,
                usage=first_usage,
            )

        raw_amount = args_dict.get("transfer_amount")
        if _is_zero_transfer_amount(raw_amount):
            return InteractionStepResult(
                speech=speech,
                tool_event=None,
                fallback_reason=None,
                usage=first_usage,
            )

        transfer_result = transfer_executor(raw_amount)
        tool_event = tool_event_from_transfer_result(sender, recipient, raw_amount, transfer_result)
        if transfer_result.status == "succeeded":
            return InteractionStepResult(
                speech=speech,
                tool_event=tool_event,
                fallback_reason=None,
                usage=first_usage,
            )

        # Transfer rejected (overdraft/invalid): discard premature public_message and require
        # a post-rejection speak call with bank error feedback.
        call_id = getattr(turn_call, "id", None) or "take_turn_call_1"
        thought_steps = _extract_thought_steps(first_response)
        follow_up_input = [
            {
                "type": "user_input",
                "content": [{"type": "text", "text": prompt.user_content}],
            },
            *thought_steps,
            {
                "type": "function_call",
                "id": call_id,
                "name": "take_turn",
                "arguments": args_dict,
            },
            {
                "type": "function_result",
                "call_id": call_id,
                "name": "take_turn",
                "is_error": True,
                "result": json.dumps(_format_transfer_tool_payload(transfer_result)),
            },
        ]

        try:
            second_response = self._create_interaction(
                model=self._model,
                store=False,
                system_instruction=prompt.system_instruction,
                input=follow_up_input,
                tools=[_SPEAK_TOOL],
                generation_config={
                    "tool_choice": {"allowed_tools": {"mode": "any", "tools": ["speak"]}}
                },
            )
        except Exception as exc:
            if is_safety_filter_error(exc):
                reason = _safety_fallback_reason(exc)
                return InteractionStepResult(
                    speech=make_fallback_speech(reason),
                    tool_event=tool_event,
                    fallback_reason=reason,
                    usage=first_usage,
                )
            raise
        second_usage = _extract_gemini_usage(second_response)
        speak_call = _find_function_call(second_response, "speak")
        post_speech, post_fallback = _parse_speak_step(speak_call)
        return InteractionStepResult(
            speech=post_speech,
            tool_event=tool_event,
            fallback_reason=post_fallback,
            usage=_sum_usage(first_usage, second_usage),
        )

    def reflect_memory(
        self,
        prompt: AssembledPrompt,
        *,
        previous_memory: str,
        max_words: int = DEFAULT_MEMORY_MAX_WORDS,
        max_chars: int = DEFAULT_MEMORY_MAX_CHARS,
    ) -> MemoryReflectionResult:
        try:
            response = self._create_interaction(
                model=self._model,
                store=False,
                system_instruction=prompt.system_instruction,
                input=prompt.user_content,
            )
        except Exception as exc:
            if is_safety_filter_error(exc):
                return MemoryReflectionResult(
                    memory_text=previous_memory,
                    truncated=False,
                    fallback_reason=_safety_fallback_reason(exc),
                )
            raise
        raw_text = getattr(response, "output_text", None)
        result = _finalize_reflection_text(
            raw_text if isinstance(raw_text, str) else None,
            previous_memory=previous_memory,
            max_words=max_words,
            max_chars=max_chars,
        )
        return result.model_copy(update={"usage": _extract_gemini_usage(response)})

    def reflect_belief_graph(self, prompt: AssembledPrompt) -> BeliefReflectionResult:
        try:
            response = self._create_interaction(
                model=self._model,
                store=False,
                system_instruction=prompt.system_instruction,
                input=prompt.user_content,
                tools=[_UPDATE_BELIEFS_TOOL],
                generation_config={
                    "tool_choice": {"allowed_tools": {"mode": "any", "tools": ["update_beliefs"]}}
                },
            )
        except Exception as exc:
            if is_safety_filter_error(exc):
                return BeliefReflectionResult(
                    patch=None,
                    fallback_reason=_safety_fallback_reason(exc),
                )
            raise
        patch_call = _find_function_call(response, "update_beliefs")
        result = _parse_belief_patch_step(patch_call)
        return result.model_copy(update={"usage": _extract_gemini_usage(response)})


@dataclass(frozen=True)
class _NormalizedToolCall:
    """Adapter object matching the attribute shape expected by `_parse_*_step` helpers."""

    id: str
    name: str
    arguments: dict[str, Any]


def _to_openai_tool(tool_def: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool_def["name"],
            "description": tool_def["description"],
            "parameters": tool_def["parameters"],
        },
    }


def _extract_openai_message(payload: Mapping[str, Any]) -> Mapping[str, Any] | None:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return None
    first = choices[0]
    if not isinstance(first, Mapping):
        return None
    message = first.get("message")
    return message if isinstance(message, Mapping) else None


def _find_openai_tool_call(
    payload: Mapping[str, Any],
    expected_name: str,
) -> tuple[_NormalizedToolCall | None, str | None]:
    """Locate and decode a matching tool call from an OpenAI-compatible chat response."""
    message = _extract_openai_message(payload)
    if message is None:
        return None, f"Model returned no choices/message for {expected_name}."
    tool_calls = message.get("tool_calls")
    if not isinstance(tool_calls, list) or not tool_calls:
        return None, None

    matched: Mapping[str, Any] | None = None
    for call in tool_calls:
        if not isinstance(call, Mapping):
            continue
        fn = call.get("function")
        if isinstance(fn, Mapping) and fn.get("name") == expected_name:
            matched = call
            break
    if matched is None:
        return None, None

    fn = matched["function"]
    raw_args = fn.get("arguments")
    if isinstance(raw_args, str):
        try:
            parsed = json.loads(raw_args)
        except json.JSONDecodeError as exc:
            return None, f"Model emitted invalid JSON {expected_name} arguments: {exc.msg}"
    elif isinstance(raw_args, Mapping):
        parsed = dict(raw_args)
    else:
        return None, f"Model emitted malformed non-object {expected_name} arguments."

    if not isinstance(parsed, dict):
        return None, f"Model emitted non-dict {expected_name} arguments."

    raw_id = matched.get("id")
    call_id = raw_id if isinstance(raw_id, str) and raw_id.strip() else "call_123456789"
    return _NormalizedToolCall(id=call_id, name=expected_name, arguments=parsed), None


def _extract_openai_text(payload: Mapping[str, Any]) -> str | None:
    message = _extract_openai_message(payload)
    if message is None:
        return None
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, Mapping) and isinstance(item.get("text"), str):
                parts.append(item["text"])
            elif isinstance(item, str):
                parts.append(item)
        return "".join(parts) if parts else None
    return None


class OpenAICompatibleLLMClient:
    """Provider-agnostic LLMClient talking to standard OpenAI `/v1/chat/completions` APIs."""

    def __init__(
        self,
        *,
        model: str,
        base_url: str,
        api_key: str | None = None,
        prompt_cache_key: str | None = None,
        timeout_sec: float = 60.0,
        max_retries: int = 5,
        retry_min_wait: float = 1.0,
        retry_max_wait: float = 30.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        if max_retries < 1:
            raise ValueError("max_retries must be >= 1.")
        cfg = LLMConfig(
            provider=LLMProvider.OPENAI_COMPATIBLE,
            model=model,
            base_url=base_url,
            api_key=api_key,
            prompt_cache_key=prompt_cache_key,
            timeout_sec=timeout_sec,
        )
        if http_client is None:
            cfg.validate_credentials()
        assert cfg.base_url is not None
        self._model = cfg.model
        self._base_url = cfg.base_url
        self._api_key = cfg.api_key
        self._prompt_cache_key = cfg.prompt_cache_key
        self._timeout_sec = cfg.timeout_sec
        self._max_retries = max_retries
        self._retry_min_wait = retry_min_wait
        self._retry_max_wait = retry_max_wait
        self._owns_client = http_client is None
        self._http = (
            http_client
            if http_client is not None
            else httpx.Client(timeout=httpx.Timeout(self._timeout_sec))
        )

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    def _resolve_cache_key(self, prompt: AssembledPrompt) -> str | None:
        if self._prompt_cache_key is None:
            return None
        if self._prompt_cache_key.lower() == "auto":
            # Scope auto routing to the shared tournament-static prefix so all agents
            # in the same tournament land on the same cache replica and share prefix hits.
            shared_prefix = prompt.system_instruction.split("\n\nYour Identity:")[0].split(
                "\n\nAgent:"
            )[0]
            digest = hashlib.sha256(shared_prefix.encode("utf-8")).hexdigest()[:16]
            return f"asoc-{digest}"
        return self._prompt_cache_key

    def _post_chat_completions(self, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._base_url}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        def _send_once() -> dict[str, Any]:
            response = self._http.post(url, json=payload, headers=headers)
            if response.status_code >= 400:
                body_text = response.text[:1000]
                detail = body_text
                try:
                    err_json = response.json()
                    if isinstance(err_json, Mapping):
                        err_obj = err_json.get("error")
                        if isinstance(err_obj, Mapping) and err_obj.get("message"):
                            detail = str(err_obj["message"])
                        elif err_json.get("message"):
                            detail = str(err_json["message"])
                except ValueError:
                    pass
                raise LLMAPIError(
                    f"OpenAI-compatible API error ({response.status_code}): {detail}",
                    provider=LLMProvider.OPENAI_COMPATIBLE.value,
                    status_code=response.status_code,
                    body=body_text,
                )
            try:
                data = response.json()
            except ValueError as exc:
                raise LLMAPIError(
                    f"OpenAI-compatible API returned invalid JSON: {exc}",
                    provider=LLMProvider.OPENAI_COMPATIBLE.value,
                    status_code=response.status_code,
                    body=response.text[:1000],
                ) from exc
            if not isinstance(data, dict):
                raise LLMAPIError(
                    "OpenAI-compatible API returned a non-object JSON response.",
                    provider=LLMProvider.OPENAI_COMPATIBLE.value,
                    status_code=response.status_code,
                )
            return data

        retrying = Retrying(
            stop=stop_after_attempt(self._max_retries),
            wait=wait_exponential_jitter(
                initial=self._retry_min_wait,
                max=self._retry_max_wait,
            ),
            retry=retry_if_exception(_is_retryable_error),
            reraise=True,
        )
        return retrying(_send_once)

    def _build_payload(
        self,
        *,
        prompt: AssembledPrompt,
        messages: list[dict[str, Any]],
        tool_def: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
        }
        if tool_def is not None:
            payload["tools"] = [_to_openai_tool(tool_def)]
            payload["tool_choice"] = {
                "type": "function",
                "function": {"name": tool_def["name"]},
            }
        cache_key = self._resolve_cache_key(prompt)
        if cache_key is not None:
            payload["prompt_cache_key"] = cache_key
        return payload

    def run_interaction_step(
        self,
        prompt: AssembledPrompt,
        *,
        sender: AgentId,
        recipient: AgentId,
        transfer_executor: TransferExecutor,
    ) -> InteractionStepResult:
        base_messages: list[dict[str, Any]] = [
            {"role": "system", "content": prompt.system_instruction},
            {"role": "user", "content": prompt.user_content},
        ]
        first_payload = self._build_payload(
            prompt=prompt,
            messages=base_messages,
            tool_def=_TAKE_TURN_TOOL,
        )
        try:
            first_data = self._post_chat_completions(first_payload)
        except LLMAPIError as exc:
            if is_safety_filter_error(exc):
                reason = _safety_fallback_reason(exc)
                return InteractionStepResult(
                    speech=make_fallback_speech(reason),
                    tool_event=None,
                    fallback_reason=reason,
                )
            raise
        first_usage = _extract_openai_usage(first_data)

        turn_call, decode_err = _find_openai_tool_call(first_data, "take_turn")
        if decode_err is not None:
            return InteractionStepResult(
                speech=make_fallback_speech(decode_err),
                tool_event=None,
                fallback_reason=decode_err,
                usage=first_usage,
            )

        speech, args_dict, fallback_reason = _parse_take_turn_step(turn_call)
        if fallback_reason is not None or args_dict is None or turn_call is None:
            return InteractionStepResult(
                speech=speech,
                tool_event=None,
                fallback_reason=fallback_reason,
                usage=first_usage,
            )

        raw_amount = args_dict.get("transfer_amount")
        if _is_zero_transfer_amount(raw_amount):
            return InteractionStepResult(
                speech=speech,
                tool_event=None,
                fallback_reason=None,
                usage=first_usage,
            )

        transfer_result = transfer_executor(raw_amount)
        tool_event = tool_event_from_transfer_result(sender, recipient, raw_amount, transfer_result)
        if transfer_result.status == "succeeded":
            return InteractionStepResult(
                speech=speech,
                tool_event=tool_event,
                fallback_reason=None,
                usage=first_usage,
            )

        # Transfer rejected: append assistant tool_call + tool error message, then force speak
        follow_up_messages: list[dict[str, Any]] = [
            *base_messages,
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": turn_call.id,
                        "type": "function",
                        "function": {
                            "name": "take_turn",
                            "arguments": json.dumps(args_dict),
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": turn_call.id,
                "name": "take_turn",
                "content": json.dumps(_format_transfer_tool_payload(transfer_result)),
            },
        ]
        second_payload = self._build_payload(
            prompt=prompt,
            messages=follow_up_messages,
            tool_def=_SPEAK_TOOL,
        )
        try:
            second_data = self._post_chat_completions(second_payload)
        except LLMAPIError as exc:
            if is_safety_filter_error(exc):
                reason = _safety_fallback_reason(exc)
                return InteractionStepResult(
                    speech=make_fallback_speech(reason),
                    tool_event=tool_event,
                    fallback_reason=reason,
                    usage=first_usage,
                )
            raise
        second_usage = _extract_openai_usage(second_data)
        total_usage = _sum_usage(first_usage, second_usage)

        speak_call, speak_decode_err = _find_openai_tool_call(second_data, "speak")
        if speak_decode_err is not None:
            return InteractionStepResult(
                speech=make_fallback_speech(speak_decode_err),
                tool_event=tool_event,
                fallback_reason=speak_decode_err,
                usage=total_usage,
            )
        post_speech, post_fallback = _parse_speak_step(speak_call)
        return InteractionStepResult(
            speech=post_speech,
            tool_event=tool_event,
            fallback_reason=post_fallback,
            usage=total_usage,
        )

    def reflect_memory(
        self,
        prompt: AssembledPrompt,
        *,
        previous_memory: str,
        max_words: int = DEFAULT_MEMORY_MAX_WORDS,
        max_chars: int = DEFAULT_MEMORY_MAX_CHARS,
    ) -> MemoryReflectionResult:
        messages = [
            {"role": "system", "content": prompt.system_instruction},
            {"role": "user", "content": prompt.user_content},
        ]
        try:
            data = self._post_chat_completions(
                self._build_payload(prompt=prompt, messages=messages, tool_def=None)
            )
        except LLMAPIError as exc:
            if is_safety_filter_error(exc):
                return MemoryReflectionResult(
                    memory_text=previous_memory,
                    truncated=False,
                    fallback_reason=_safety_fallback_reason(exc),
                )
            raise
        raw_text = _extract_openai_text(data)
        result = _finalize_reflection_text(
            raw_text,
            previous_memory=previous_memory,
            max_words=max_words,
            max_chars=max_chars,
        )
        return result.model_copy(update={"usage": _extract_openai_usage(data)})

    def reflect_belief_graph(self, prompt: AssembledPrompt) -> BeliefReflectionResult:
        messages = [
            {"role": "system", "content": prompt.system_instruction},
            {"role": "user", "content": prompt.user_content},
        ]
        try:
            data = self._post_chat_completions(
                self._build_payload(prompt=prompt, messages=messages, tool_def=_UPDATE_BELIEFS_TOOL)
            )
        except LLMAPIError as exc:
            if is_safety_filter_error(exc):
                return BeliefReflectionResult(
                    patch=None,
                    fallback_reason=_safety_fallback_reason(exc),
                )
            raise
        usage = _extract_openai_usage(data)
        patch_call, decode_err = _find_openai_tool_call(data, "update_beliefs")
        if decode_err is not None:
            return BeliefReflectionResult(patch=None, fallback_reason=decode_err, usage=usage)
        result = _parse_belief_patch_step(patch_call)
        return result.model_copy(update={"usage": usage})


def resolve_llm_config(
    get_val: Callable[[str], str | None],
    *,
    provider_override: str | None = None,
    model_override: str | None = None,
    base_url_override: str | None = None,
    api_key_override: str | None = None,
    prompt_cache_key_override: str | None = None,
    timeout_sec_override: float | None = None,
) -> LLMConfig:
    """Resolve unified LLM_* settings with backwards-compatible fallback to GEMINI_*."""
    raw_provider = provider_override if provider_override is not None else get_val("LLM_PROVIDER")
    provider_str = (raw_provider or LLMProvider.GEMINI.value).strip().lower()
    try:
        provider = LLMProvider(provider_str)
    except ValueError as exc:
        valid = ", ".join(p.value for p in LLMProvider)
        raise ValueError(
            f"Invalid LLM_PROVIDER {provider_str!r}: expected one of {valid}."
        ) from exc

    if model_override is not None:
        model = model_override
    else:
        llm_model = get_val("LLM_MODEL")
        if llm_model is not None:
            model = llm_model
        elif provider == LLMProvider.GEMINI:
            model = get_val("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        else:
            raise ValueError(
                "LLM_MODEL is required when LLM_PROVIDER is 'openai_compatible' "
                "(pass --model or set LLM_MODEL)."
            )

    if api_key_override is not None:
        api_key: str | None = api_key_override
    else:
        api_key = get_val("LLM_API_KEY")
        if api_key is None and provider == LLMProvider.GEMINI:
            api_key = get_val("GEMINI_API_KEY")

    base_url = base_url_override if base_url_override is not None else get_val("LLM_BASE_URL")
    prompt_cache_key = (
        prompt_cache_key_override
        if prompt_cache_key_override is not None
        else get_val("LLM_PROMPT_CACHE_KEY")
    )

    if timeout_sec_override is not None:
        timeout_sec = timeout_sec_override
    else:
        raw_timeout = get_val("LLM_TIMEOUT_SEC")
        if raw_timeout is None:
            timeout_sec = 60.0
        else:
            try:
                timeout_sec = float(raw_timeout.strip())
            except ValueError as exc:
                raise ValueError(f"Invalid float for LLM_TIMEOUT_SEC: {raw_timeout!r}.") from exc

    return LLMConfig(
        provider=provider,
        model=model,
        api_key=api_key,
        base_url=base_url,
        prompt_cache_key=prompt_cache_key,
        timeout_sec=timeout_sec,
    )


def create_llm_client(config: LLMConfig, *, mock: bool = False) -> LLMClient:
    """Instantiate the configured LLMClient (`mock`, `gemini`, or `openai_compatible`)."""
    if mock:
        return MockLLMClient()
    config.validate_credentials()
    if config.provider == LLMProvider.GEMINI:
        return GeminiLLMClient(model=config.model, api_key=config.api_key)
    assert config.base_url is not None
    return OpenAICompatibleLLMClient(
        model=config.model,
        base_url=config.base_url,
        api_key=config.api_key,
        prompt_cache_key=config.prompt_cache_key,
        timeout_sec=config.timeout_sec,
    )


__all__ = [
    "BeliefReflectionResult",
    "DEFAULT_GEMINI_MODEL",
    "FALLBACK_PUBLIC_MESSAGE",
    "GeminiLLMClient",
    "InteractionStepResult",
    "LLMAPIError",
    "LLMClient",
    "MemoryReflectionResult",
    "MockLLMClient",
    "MockTurnScript",
    "OpenAICompatibleLLMClient",
    "TransferExecutor",
    "create_llm_client",
    "get_agent_tool_schemas",
    "is_loopback_url",
    "is_safety_filter_error",
    "is_spending_cap_error",
    "make_fallback_speech",
    "resolve_llm_config",
    "tool_event_from_transfer_result",
]
