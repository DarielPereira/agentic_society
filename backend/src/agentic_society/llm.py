"""LLMClient protocol, graceful fallbacks, and offline mock / Gemini adapters."""

import json
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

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
    ToolEvent,
    TransferResult,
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

_SEND_MONEY_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "send_money",
    "description": (
        "Transfer a positive monetary amount (up to 2 decimal places) from your account "
        "to your counterparty's account. At most one transfer attempt per interaction step."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "amount": {
                "type": "number",
                "description": "Positive dollar amount to transfer (minimum 0.01).",
            }
        },
        "required": ["amount"],
    },
}

_SPEAK_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "speak",
    "description": (
        "Conclude your interaction step by recording your hidden private_thought and "
        "sending your visible public_message to your counterparty."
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

TransferExecutor = Callable[[object], TransferResult]


class InteractionStepResult(BaseModel):
    """Outcome of a single agent interaction step."""

    model_config = ConfigDict(extra="forbid")

    speech: AgentSpeech
    tool_event: ToolEvent | None = None
    fallback_reason: str | None = None


class MemoryReflectionResult(BaseModel):
    """Outcome of an end-of-turn rolling memory consolidation call."""

    model_config = ConfigDict(extra="forbid")

    memory_text: str
    truncated: bool = False
    fallback_reason: str | None = None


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
    ) -> None:
        self._interaction_scripts = list(interaction_scripts or [])
        self._reflection_scripts = list(reflection_scripts or [])
        self._interaction_idx = 0
        self._reflection_idx = 0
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


_NON_TRANSIENT_QUOTA_MARKERS = (
    "spending cap",
    "spend cap",
    "billing",
    "monthly",
    "insufficient_quota",
)


def _is_non_transient_quota_error(exc: BaseException) -> bool:
    detail = f"{exc} {getattr(exc, 'body', '')}".lower()
    return any(marker in detail for marker in _NON_TRANSIENT_QUOTA_MARKERS)


def _is_retryable_error(exc: BaseException) -> bool:
    """Retry transient HTTP 429/5xx and network errors; fail fast on 4xx & hard spending caps."""
    if _is_non_transient_quota_error(exc):
        return False
    if isinstance(exc, genai_errors.APIError):
        return exc.code in _RETRYABLE_HTTP_CODES
    if isinstance(
        exc,
        (TimeoutError, ConnectionError, genai_interactions_errors.APIConnectionError),
    ):
        return True
    status_code = getattr(exc, "status_code", None)
    return isinstance(status_code, int) and status_code in _RETRYABLE_HTTP_CODES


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
        first_response = self._create_interaction(
            model=self._model,
            store=False,
            system_instruction=prompt.system_instruction,
            input=prompt.user_content,
            tools=[_SEND_MONEY_TOOL, _SPEAK_TOOL],
            generation_config={
                "tool_choice": {"allowed_tools": {"mode": "any", "tools": ["send_money", "speak"]}}
            },
        )

        # If send_money was called (even alongside a premature speak), execute transfer first
        # and require a fresh post-outcome speak call with send_money disabled.
        tx_call = _find_function_call(first_response, "send_money")
        if tx_call is not None:
            raw_args = getattr(tx_call, "arguments", None)
            args_dict = dict(raw_args) if isinstance(raw_args, dict) else {}
            raw_amount = args_dict.get("amount")

            transfer_result = transfer_executor(raw_amount)
            tool_event = tool_event_from_transfer_result(
                sender, recipient, raw_amount, transfer_result
            )

            call_id = getattr(tx_call, "id", None) or "send_money_call_1"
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
                    "name": "send_money",
                    "arguments": args_dict,
                },
                {
                    "type": "function_result",
                    "call_id": call_id,
                    "name": "send_money",
                    "is_error": transfer_result.status == "rejected",
                    "result": json.dumps(_format_transfer_tool_payload(transfer_result)),
                },
            ]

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
            speak_call = _find_function_call(second_response, "speak")
            speech, fallback_reason = _parse_speak_step(speak_call)
            return InteractionStepResult(
                speech=speech,
                tool_event=tool_event,
                fallback_reason=fallback_reason,
            )

        speak_call = _find_function_call(first_response, "speak")
        speech, fallback_reason = _parse_speak_step(speak_call)
        return InteractionStepResult(
            speech=speech,
            tool_event=None,
            fallback_reason=fallback_reason,
        )

    def reflect_memory(
        self,
        prompt: AssembledPrompt,
        *,
        previous_memory: str,
        max_words: int = DEFAULT_MEMORY_MAX_WORDS,
        max_chars: int = DEFAULT_MEMORY_MAX_CHARS,
    ) -> MemoryReflectionResult:
        response = self._create_interaction(
            model=self._model,
            store=False,
            system_instruction=prompt.system_instruction,
            input=prompt.user_content,
        )
        raw_text = getattr(response, "output_text", None)
        return _finalize_reflection_text(
            raw_text if isinstance(raw_text, str) else None,
            previous_memory=previous_memory,
            max_words=max_words,
            max_chars=max_chars,
        )
