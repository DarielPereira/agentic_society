"""LLMClient protocol, graceful fallbacks, and offline mock / Gemini adapters."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, ValidationError

from agentic_society.models import (
    AccountBalance,
    AgentId,
    AgentSpeech,
    ToolEvent,
    TransferResult,
)
from agentic_society.prompts import AssembledPrompt, enforce_memory_limits

FALLBACK_PUBLIC_MESSAGE = "You were left without words."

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
) -> MemoryReflectionResult:
    """Apply empty-response fallback and deterministic length bounds to reflection output."""
    if raw_text is None or not raw_text.strip():
        return MemoryReflectionResult(
            memory_text=previous_memory,
            truncated=False,
            fallback_reason="Model returned empty memory reflection; preserved previous memory.",
        )
    bounded, truncated = enforce_memory_limits(raw_text)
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
                    f"Hi {recipient}, I sent $25.00 to show good faith—care to reciprocate?"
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

        return _finalize_reflection_text(raw_text, previous_memory=previous_memory)
