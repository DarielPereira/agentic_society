"""LLMClient protocol, graceful fallbacks, and offline mock / Gemini adapters."""

import json
import os
import re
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
    BeliefGraphPatch,
    ClaimKind,
    ClaimStance,
    OpponentBeliefUpdate,
    SuspectedRole,
    ToolEvent,
    TransferResult,
    TrustLevel,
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


class MemoryReflectionResult(BaseModel):
    """Outcome of an end-of-turn rolling memory consolidation call."""

    model_config = ConfigDict(extra="forbid")

    memory_text: str
    truncated: bool = False
    fallback_reason: str | None = None


class BeliefReflectionResult(BaseModel):
    """Outcome of a post-encounter belief-graph delta reflection call."""

    model_config = ConfigDict(extra="forbid")

    patch: BeliefGraphPatch | None = None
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

        match = _COUNTERPARTY_HEADER_RE.search(prompt.system_instruction)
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
)


def is_spending_cap_error(exc: BaseException) -> bool:
    """Return True if an exception indicates a hard billing or monthly spending-cap error."""
    detail = f"{exc} {getattr(exc, 'body', '')}".lower()
    return any(marker in detail for marker in _NON_TRANSIENT_QUOTA_MARKERS)


_is_non_transient_quota_error = is_spending_cap_error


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

        turn_call = _find_function_call(first_response, "take_turn")
        speech, args_dict, fallback_reason = _parse_take_turn_step(turn_call)
        if fallback_reason is not None or args_dict is None:
            return InteractionStepResult(
                speech=speech,
                tool_event=None,
                fallback_reason=fallback_reason,
            )

        raw_amount = args_dict.get("transfer_amount")
        if _is_zero_transfer_amount(raw_amount):
            return InteractionStepResult(
                speech=speech,
                tool_event=None,
                fallback_reason=None,
            )

        transfer_result = transfer_executor(raw_amount)
        tool_event = tool_event_from_transfer_result(sender, recipient, raw_amount, transfer_result)
        if transfer_result.status == "succeeded":
            return InteractionStepResult(
                speech=speech,
                tool_event=tool_event,
                fallback_reason=None,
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
        post_speech, post_fallback = _parse_speak_step(speak_call)
        return InteractionStepResult(
            speech=post_speech,
            tool_event=tool_event,
            fallback_reason=post_fallback,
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

    def reflect_belief_graph(self, prompt: AssembledPrompt) -> BeliefReflectionResult:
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
        patch_call = _find_function_call(response, "update_beliefs")
        return _parse_belief_patch_step(patch_call)
