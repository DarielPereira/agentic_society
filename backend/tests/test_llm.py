import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from google.genai import _interactions_errors as genai_interactions_errors
from google.genai import errors as genai_errors
from google.genai import interactions as genai_interactions

from agentic_society.bank import BankEngine
from agentic_society.llm import (
    FALLBACK_PUBLIC_MESSAGE,
    BeliefReflectionResult,
    GeminiLLMClient,
    InteractionStepResult,
    LLMAPIError,
    LLMClient,
    MemoryReflectionResult,
    MockLLMClient,
    MockTurnScript,
    OpenAICompatibleLLMClient,
    create_llm_client,
    is_safety_filter_error,
    is_spending_cap_error,
    make_fallback_speech,
    resolve_llm_config,
)
from agentic_society.models import LLMConfig, LLMProvider, TokenUsage
from agentic_society.prompts import AssembledPrompt


def _sample_prompt(tag: str = "step-1") -> AssembledPrompt:
    return AssembledPrompt(
        system_instruction=f"System rules ({tag})",
        user_content=f"User payload ({tag})",
    )


def test_make_fallback_speech_uses_user_friendly_message() -> None:
    speech = make_fallback_speech("Missing speak tool call.")
    assert speech.public_message == FALLBACK_PUBLIC_MESSAGE
    assert speech.public_message == "You were left without words."
    assert "[SYSTEM FALLBACK]" in speech.private_thought
    assert "Missing speak tool call." in speech.private_thought


def test_mock_llm_client_conforms_to_protocol_and_records_prompts(tmp_path: Path) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("1000.00"))
    client = MockLLMClient(
        interaction_scripts=[
            MockTurnScript(
                private_thought="Open without sending money.",
                public_message="Hello! Let's talk terms.",
            ),
            MockTurnScript(
                transfer_amount="50.00",
                private_thought="Build goodwill with $50.",
                public_message="I just sent you $50.00.",
            ),
            MockTurnScript(
                transfer_amount="9999.00",
                private_thought="Tried to bluff an overdraft.",
                public_message="Oops, I cannot afford that right now.",
            ),
            MockTurnScript(
                transfer_amount="10.00",
                fallback_reason="Simulated malformed speak arguments.",
            ),
        ],
        reflection_scripts=[
            "Opponent responded well to $50 goodwill transfer.",
            "   ",  # Blank reflection -> preserve previous memory with fallback_reason
            " ".join(f"tok{i}" for i in range(350)),  # Over 300-word cap -> truncated=True
        ],
    )
    assert isinstance(client, LLMClient)

    # 1. Speak-only step
    p1 = _sample_prompt("p1")
    r1 = client.run_interaction_step(
        p1,
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )
    assert isinstance(r1, InteractionStepResult)
    assert r1.tool_event is None
    assert r1.fallback_reason is None
    assert r1.speech.public_message == "Hello! Let's talk terms."

    # 2. Valid transfer + speak
    p2 = _sample_prompt("p2")
    r2 = client.run_interaction_step(
        p2,
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=2),
    )
    assert r2.tool_event is not None
    assert r2.tool_event.status == "succeeded"
    assert r2.tool_event.amount == "50.00"
    assert r2.tool_event.tx_id == 1
    assert bank.state.accounts["agent_a"].initial == Decimal("950.00")
    assert bank.state.accounts["agent_b"].received == Decimal("50.00")

    # 3. Rejected overdraft + speak
    p3 = _sample_prompt("p3")
    r3 = client.run_interaction_step(
        p3,
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=3),
    )
    assert r3.tool_event is not None
    assert r3.tool_event.status == "rejected"
    assert r3.tool_event.amount == "9999.00"
    assert r3.tool_event.reason is not None
    assert bank.state.accounts["agent_a"].initial == Decimal("950.00")

    # 4. Transfer succeeded, then speech protocol fallback preserves tool_event
    p4 = _sample_prompt("p4")
    r4 = client.run_interaction_step(
        p4,
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=4),
    )
    assert r4.tool_event is not None
    assert r4.tool_event.status == "succeeded"
    assert r4.tool_event.amount == "10.00"
    assert r4.speech.public_message == FALLBACK_PUBLIC_MESSAGE
    assert r4.fallback_reason == "Simulated malformed speak arguments."

    assert client.recorded_interaction_prompts == [p1, p2, p3, p4]

    # Reflections: normal, blank fallback, and truncation
    rp1, rp2, rp3 = _sample_prompt("r1"), _sample_prompt("r2"), _sample_prompt("r3")
    m1 = client.reflect_memory(rp1, previous_memory="")
    assert isinstance(m1, MemoryReflectionResult)
    assert m1.memory_text == "Opponent responded well to $50 goodwill transfer."
    assert m1.truncated is False
    assert m1.fallback_reason is None

    m2 = client.reflect_memory(rp2, previous_memory=m1.memory_text)
    assert m2.memory_text == m1.memory_text
    assert m2.truncated is False
    assert m2.fallback_reason is not None

    m3 = client.reflect_memory(rp3, previous_memory=m1.memory_text)
    assert m3.truncated is True
    assert len(m3.memory_text.split()) == 300
    assert m3.fallback_reason is None

    assert client.recorded_reflection_prompts == [rp1, rp2, rp3]


def test_mock_llm_client_unscripted_defaults_are_deterministic(tmp_path: Path) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("1000.00"))
    client = MockLLMClient()

    res = client.run_interaction_step(
        _sample_prompt("default"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )
    assert res.speech.public_message
    assert res.speech.private_thought

    ref = client.reflect_memory(_sample_prompt("default-ref"), previous_memory="Old note.")
    assert ref.memory_text
    assert ref.truncated is False


@dataclass
class _FakeStep:
    type: str
    id: str | None = None
    name: str | None = None
    arguments: dict[str, Any] | None = None


@dataclass
class _FakeInteraction:
    steps: list[_FakeStep]
    output_text: str | None = None


class _FakeInteractionsResource:
    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        # Validate every outgoing request against the real google-genai SDK schema!
        genai_interactions.CreateModelInteraction.model_validate(kwargs)
        self.calls.append(kwargs)
        nxt = self._responses.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt


class _FakeGenAIClient:
    def __init__(self, responses: list[Any]) -> None:
        self.interactions = _FakeInteractionsResource(responses)


def test_gemini_client_requires_api_key_when_no_sdk_client_injected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiLLMClient()


def test_gemini_take_turn_zero_transfer_takes_single_stateless_call(tmp_path: Path) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("1000.00"))
    zero_variants: list[dict[str, Any]] = [
        {
            "private_thought": "Keep my money and probe.",
            "transfer_amount": 0,
            "public_message": "What offer do you have?",
        },
        {
            "private_thought": "Zero float.",
            "transfer_amount": 0.0,
            "public_message": "Still waiting.",
        },
        {
            "private_thought": "Zero string.",
            "transfer_amount": "0.00",
            "public_message": "No deal yet.",
        },
        {
            "private_thought": "Null transfer.",
            "transfer_amount": None,
            "public_message": "Passing this step.",
        },
        {
            "private_thought": "Omitted transfer.",
            "public_message": "Just talking.",
        },
    ]
    fake_sdk = _FakeGenAIClient(
        responses=[
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id=f"call_turn_{idx}",
                        name="take_turn",
                        arguments=args,
                    )
                ]
            )
            for idx, args in enumerate(zero_variants, start=1)
        ]
    )
    client = GeminiLLMClient(
        model="gemini-3.5-flash-lite",
        client=fake_sdk,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    assert isinstance(client, LLMClient)

    for idx, args in enumerate(zero_variants, start=1):
        res = client.run_interaction_step(
            _sample_prompt(f"zero-{idx}"),
            sender="agent_a",
            recipient="agent_b",
            transfer_executor=lambda amt, s=idx: bank.send_money(
                "agent_a", "agent_b", amt, turn=1, step=s
            ),
        )
        assert res.tool_event is None
        assert res.fallback_reason is None
        assert res.speech.private_thought == args["private_thought"]
        assert res.speech.public_message == args["public_message"]

    assert len(fake_sdk.interactions.calls) == len(zero_variants)
    call = fake_sdk.interactions.calls[0]
    assert call["model"] == "gemini-3.5-flash-lite"
    assert call["store"] is False
    tool_names = [t["name"] for t in call["tools"]]
    assert tool_names == ["take_turn"]
    prop_order = list(call["tools"][0]["parameters"]["properties"].keys())
    assert prop_order == ["private_thought", "transfer_amount", "public_message"]
    assert call["generation_config"]["tool_choice"] == {
        "allowed_tools": {"mode": "any", "tools": ["take_turn"]}
    }
    assert bank.state.accounts["agent_a"].initial == Decimal("1000.00")


def test_gemini_take_turn_succeeded_transfer_takes_single_stateless_call(tmp_path: Path) -> None:
    bank = BankEngine.initialize(
        tmp_path / "bank.json",
        initial_balance=Decimal("1000.00"),
        transfer_fee_rate=Decimal("0.05"),
    )
    fake_sdk = _FakeGenAIClient(
        responses=[
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_turn_tx",
                        name="take_turn",
                        arguments={
                            "private_thought": "Send $50 probe to build trust.",
                            "transfer_amount": 50,
                            "public_message": "I am sending $50.00 to start our exchange!",
                        },
                    )
                ]
            )
        ]
    )
    client = GeminiLLMClient(client=fake_sdk, retry_min_wait=0.0, retry_max_wait=0.0)

    res = client.run_interaction_step(
        _sample_prompt("tx-ok"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )

    # Succeeded transfer completes in ONE stateless API call (no follow-up speak needed)
    assert len(fake_sdk.interactions.calls) == 1
    assert res.tool_event is not None
    assert res.tool_event.status == "succeeded"
    assert res.tool_event.amount == "50.00"
    assert res.tool_event.fee_amount == "2.50"
    assert res.fallback_reason is None
    assert res.speech.private_thought == "Send $50 probe to build trust."
    assert res.speech.public_message == "I am sending $50.00 to start our exchange!"
    assert bank.state.accounts["agent_a"].initial == Decimal("950.00")
    assert bank.state.accounts["agent_b"].received == Decimal("47.50")


@pytest.mark.parametrize("bad_amount", [9999, -10, 0.001, True, "abc"])
def test_gemini_take_turn_rejected_transfer_discards_message_and_forces_followup_speak(
    tmp_path: Path,
    bad_amount: Any,
) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("100.00"))
    fake_sdk = _FakeGenAIClient(
        responses=[
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_turn_bad",
                        name="take_turn",
                        arguments={
                            "private_thought": "Try sending an invalid/overdraft amount.",
                            "transfer_amount": bad_amount,
                            "public_message": "Premature: I sent you money!",
                        },
                    )
                ]
            ),
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_speak_after",
                        name="speak",
                        arguments={
                            "private_thought": "Transfer rejected by bank, pivot cleanly.",
                            "public_message": "Actually, let's negotiate a smaller amount.",
                        },
                    )
                ]
            ),
        ]
    )
    client = GeminiLLMClient(client=fake_sdk, retry_min_wait=0.0, retry_max_wait=0.0)

    res = client.run_interaction_step(
        _sample_prompt("tx-rejected"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )

    assert len(fake_sdk.interactions.calls) == 2
    call2 = fake_sdk.interactions.calls[1]
    assert call2["store"] is False
    assert "previous_interaction_id" not in call2
    assert [t["name"] for t in call2["tools"]] == ["speak"]
    assert call2["generation_config"]["tool_choice"] == {
        "allowed_tools": {"mode": "any", "tools": ["speak"]}
    }
    fn_call_step = call2["input"][-2]
    assert fn_call_step["type"] == "function_call"
    assert fn_call_step["name"] == "take_turn"
    fn_result_step = call2["input"][-1]
    assert fn_result_step["type"] == "function_result"
    assert fn_result_step["call_id"] == "call_turn_bad"
    assert fn_result_step["name"] == "take_turn"
    assert fn_result_step["is_error"] is True
    payload = json.loads(fn_result_step["result"])
    assert payload["status"] == "rejected"

    assert res.tool_event is not None
    assert res.tool_event.status == "rejected"
    assert res.fallback_reason is None
    assert res.speech.public_message == "Actually, let's negotiate a smaller amount."
    assert bank.state.accounts["agent_a"].initial == Decimal("100.00")


def test_gemini_graceful_fallbacks_on_malformed_take_turn_and_post_rejection_speak(
    tmp_path: Path,
) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("1000.00"))

    # Case 1: Model returns no tool calls at all
    fake_no_tool = _FakeGenAIClient(responses=[_FakeInteraction(steps=[], output_text="hello")])
    c1 = GeminiLLMClient(client=fake_no_tool, retry_min_wait=0.0, retry_max_wait=0.0)
    r1 = c1.run_interaction_step(
        _sample_prompt("no-tool"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )
    assert r1.speech.public_message == FALLBACK_PUBLIC_MESSAGE
    assert r1.fallback_reason is not None
    assert r1.tool_event is None

    # Case 2: Malformed take_turn (blank public_message) must NOT execute transfer_amount!
    fake_bad_turn = _FakeGenAIClient(
        responses=[
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_bad_turn",
                        name="take_turn",
                        arguments={
                            "private_thought": "ok",
                            "transfer_amount": 50,
                            "public_message": "   ",
                        },
                    )
                ]
            )
        ]
    )
    c2 = GeminiLLMClient(client=fake_bad_turn, retry_min_wait=0.0, retry_max_wait=0.0)
    r2 = c2.run_interaction_step(
        _sample_prompt("bad-turn"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=2),
    )
    assert r2.tool_event is None
    assert r2.speech.public_message == FALLBACK_PUBLIC_MESSAGE
    assert r2.fallback_reason is not None
    assert bank.state.accounts["agent_a"].initial == Decimal("1000.00")

    # Case 3: Rejected transfer followed by blank post-rejection speak preserves rejected tool_event
    fake_bad_followup = _FakeGenAIClient(
        responses=[
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_overdraft",
                        name="take_turn",
                        arguments={
                            "private_thought": "Try sending 9999.",
                            "transfer_amount": 9999,
                            "public_message": "Sending huge amount!",
                        },
                    )
                ]
            ),
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_bad_speak",
                        name="speak",
                        arguments={"private_thought": "oops", "public_message": "   "},
                    )
                ]
            ),
        ]
    )
    c3 = GeminiLLMClient(client=fake_bad_followup, retry_min_wait=0.0, retry_max_wait=0.0)
    r3 = c3.run_interaction_step(
        _sample_prompt("bad-followup"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=3),
    )
    assert r3.tool_event is not None
    assert r3.tool_event.status == "rejected"
    assert r3.speech.public_message == FALLBACK_PUBLIC_MESSAGE
    assert r3.fallback_reason is not None


def test_gemini_reflect_memory_stateless_bounds_and_blank_fallback() -> None:
    fake_sdk = _FakeGenAIClient(
        responses=[
            _FakeInteraction(steps=[], output_text="  Keep pressure on Agent B.  "),
            _FakeInteraction(steps=[], output_text="   "),
            _FakeInteraction(steps=[], output_text=" ".join(f"m{i}" for i in range(350))),
        ]
    )
    client = GeminiLLMClient(client=fake_sdk, retry_min_wait=0.0, retry_max_wait=0.0)

    r1 = client.reflect_memory(_sample_prompt("ref1"), previous_memory="")
    assert r1.memory_text == "Keep pressure on Agent B."
    assert r1.truncated is False
    assert r1.fallback_reason is None
    assert fake_sdk.interactions.calls[0]["store"] is False
    assert "tools" not in fake_sdk.interactions.calls[0]

    r2 = client.reflect_memory(_sample_prompt("ref2"), previous_memory=r1.memory_text)
    assert r2.memory_text == "Keep pressure on Agent B."
    assert r2.fallback_reason is not None

    r3 = client.reflect_memory(_sample_prompt("ref3"), previous_memory=r1.memory_text)
    assert r3.truncated is True
    assert len(r3.memory_text.split()) == 300


def test_gemini_retries_429_and_503_but_fails_fast_on_401() -> None:
    err_429 = genai_errors.ClientError(429, {"error": {"message": "Quota exceeded"}})
    err_503 = genai_errors.ServerError(503, {"error": {"message": "Unavailable"}})
    fake_recover = _FakeGenAIClient(
        responses=[
            err_429,
            err_503,
            _FakeInteraction(steps=[], output_text="Recovered memory."),
        ]
    )
    client = GeminiLLMClient(
        client=fake_recover,
        max_retries=4,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    res = client.reflect_memory(_sample_prompt("retry-ok"), previous_memory="")
    assert res.memory_text == "Recovered memory."
    assert len(fake_recover.interactions.calls) == 3

    # Exhausted 429 re-raises
    fake_exhausted = _FakeGenAIClient(responses=[err_429, err_429, err_429])
    client_exhaust = GeminiLLMClient(
        client=fake_exhausted,
        max_retries=3,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    with pytest.raises(genai_errors.ClientError):
        client_exhaust.reflect_memory(_sample_prompt("retry-fail"), previous_memory="")
    assert len(fake_exhausted.interactions.calls) == 3

    # Permanent 401 fails immediately in 1 attempt
    err_401 = genai_errors.ClientError(401, {"error": {"message": "Invalid API key"}})
    fake_auth = _FakeGenAIClient(responses=[err_401])
    client_auth = GeminiLLMClient(
        client=fake_auth,
        max_retries=4,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    with pytest.raises(genai_errors.ClientError):
        client_auth.reflect_memory(_sample_prompt("auth-fail"), previous_memory="")
    assert len(fake_auth.interactions.calls) == 1


def test_gemini_preserves_thought_signatures_in_post_rejection_followup(tmp_path: Path) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("100.00"))
    thought_step = genai_interactions.ThoughtStep(
        type="thought",
        signature="opaque_sig_abc123",
    )
    fake_sdk = _FakeGenAIClient(
        responses=[
            _FakeInteraction(
                steps=[
                    thought_step,  # type: ignore[list-item]
                    _FakeStep(
                        type="function_call",
                        id="call_turn_sig",
                        name="take_turn",
                        arguments={
                            "private_thought": "Try $250 overdraft.",
                            "transfer_amount": 250,
                            "public_message": "Sent $250.",
                        },
                    ),
                ]
            ),
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_speak_sig",
                        name="speak",
                        arguments={
                            "private_thought": "Signature accepted after rejection.",
                            "public_message": "Let me reconsider my offer.",
                        },
                    )
                ]
            ),
        ]
    )
    client = GeminiLLMClient(client=fake_sdk, retry_min_wait=0.0, retry_max_wait=0.0)

    res = client.run_interaction_step(
        _sample_prompt("thought-sig"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )

    assert res.tool_event is not None
    assert res.tool_event.status == "rejected"
    assert res.speech.public_message == "Let me reconsider my offer."

    call2_input = fake_sdk.interactions.calls[1]["input"]
    step_types = [s["type"] for s in call2_input]
    assert step_types == ["user_input", "thought", "function_call", "function_result"]
    assert call2_input[1]["signature"] == "opaque_sig_abc123"


def test_gemini_retries_interactions_api_connection_errors() -> None:
    conn_err = genai_interactions_errors.APIConnectionError(
        message="network reset",
        request=None,  # type: ignore[arg-type]
    )
    fake_sdk = _FakeGenAIClient(
        responses=[
            conn_err,
            _FakeInteraction(steps=[], output_text="Recovered after connection blip."),
        ]
    )
    client = GeminiLLMClient(
        client=fake_sdk,
        max_retries=3,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    res = client.reflect_memory(_sample_prompt("conn-retry"), previous_memory="")
    assert res.memory_text == "Recovered after connection blip."
    assert len(fake_sdk.interactions.calls) == 2


def test_reflect_memory_supports_dynamic_limits_for_mock_and_gemini() -> None:
    text_450 = " ".join(f"w{i}" for i in range(450))
    text_650 = " ".join(f"w{i}" for i in range(650))

    mock = MockLLMClient(reflection_scripts=[text_450, text_650])
    r1 = mock.reflect_memory(
        _sample_prompt("m1"),
        previous_memory="",
        max_words=600,
        max_chars=4900,
    )
    assert r1.truncated is False
    assert len(r1.memory_text.split()) == 450

    r2 = mock.reflect_memory(
        _sample_prompt("m2"),
        previous_memory="",
        max_words=600,
        max_chars=4900,
    )
    assert r2.truncated is True
    assert len(r2.memory_text.split()) == 600

    fake_sdk = _FakeGenAIClient(responses=[_FakeInteraction(steps=[], output_text=text_450)])
    gemini = GeminiLLMClient(client=fake_sdk, retry_min_wait=0.0, retry_max_wait=0.0)
    rg = gemini.reflect_memory(
        _sample_prompt("g1"),
        previous_memory="",
        max_words=600,
        max_chars=4900,
    )
    assert rg.truncated is False
    assert len(rg.memory_text.split()) == 450


def test_tool_event_captures_doubler_minted_bonus_for_spectator_ui(tmp_path: Path) -> None:
    from agentic_society.models import AgentProfile, AgentRole

    roster = [
        AgentProfile(id="agent_1", short_name="Alice"),
        AgentProfile(id="agent_2", short_name="Bob"),
    ]
    bank = BankEngine.initialize(
        tmp_path / "bank.json",
        initial_balance=Decimal("1000.00"),
        agents=roster,
        roles={"agent_1": AgentRole.REGULAR, "agent_2": AgentRole.DOUBLER},
    )
    mock = MockLLMClient(
        interaction_scripts=[
            MockTurnScript(
                transfer_amount="100.00",
                private_thought="Testing Bob.",
                public_message="Sent $100.",
            )
        ]
    )
    res = mock.run_interaction_step(
        _sample_prompt("doubler"),
        sender="agent_1",
        recipient="agent_2",
        transfer_executor=lambda amt: bank.send_money("agent_1", "agent_2", amt, turn=1, step=1),
    )
    assert res.tool_event is not None
    assert res.tool_event.status == "succeeded"
    assert res.tool_event.amount == "100.00"
    assert res.tool_event.minted_bonus == "100.00"


def test_tool_event_captures_fee_amount_and_gemini_fails_fast_on_spending_cap_429(
    tmp_path: Path,
) -> None:
    from agentic_society.models import AgentProfile, AgentRole

    roster = [
        AgentProfile(id="agent_1", short_name="Alice"),
        AgentProfile(id="agent_2", short_name="Bob"),
    ]
    bank = BankEngine.initialize(
        tmp_path / "bank.json",
        initial_balance=Decimal("1000.00"),
        agents=roster,
        roles={"agent_1": AgentRole.REGULAR, "agent_2": AgentRole.DOUBLER},
        transfer_fee_rate=Decimal("0.10"),
    )
    mock = MockLLMClient(
        interaction_scripts=[
            MockTurnScript(
                transfer_amount="100.00",
                private_thought="Testing fee.",
                public_message="Sent $100.",
            )
        ]
    )
    res = mock.run_interaction_step(
        _sample_prompt("fee"),
        sender="agent_1",
        recipient="agent_2",
        transfer_executor=lambda amt: bank.send_money("agent_1", "agent_2", amt, turn=1, step=1),
    )
    assert res.tool_event is not None
    assert res.tool_event.fee_amount == "10.00"
    assert res.tool_event.minted_bonus == "100.00"

    # Hard spending-cap 429 must fail fast on attempt 1 (NOT retry 3 times!)
    fake_resp = type("Resp", (), {"status_code": 429, "headers": {}, "request": None})()
    spend_cap_err = genai_interactions_errors.RateLimitError(
        message="Error code: 429 - Your project has exceeded its monthly spending cap.",
        response=fake_resp,  # type: ignore[arg-type]
        body={"error": {"code": "too_many_requests", "message": "monthly spending cap"}},
    )
    fake_sdk = _FakeGenAIClient(
        responses=[spend_cap_err, _FakeInteraction(steps=[], output_text="x")]
    )
    client = GeminiLLMClient(
        client=fake_sdk,
        max_retries=3,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    with pytest.raises(genai_interactions_errors.RateLimitError):
        client.reflect_memory(_sample_prompt("spend-cap"), previous_memory="")
    assert len(fake_sdk.interactions.calls) == 1

    # Transient rate-limit 429 STILL retries cleanly
    transient_429 = genai_interactions_errors.RateLimitError(
        message="Error code: 429 - Resource exhausted, please retry shortly.",
        response=fake_resp,  # type: ignore[arg-type]
        body={"error": {"code": "too_many_requests", "message": "rate limit"}},
    )
    fake_sdk_retry = _FakeGenAIClient(
        responses=[transient_429, _FakeInteraction(steps=[], output_text="Recovered!")]
    )
    client_retry = GeminiLLMClient(
        client=fake_sdk_retry,
        max_retries=3,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    recovered = client_retry.reflect_memory(_sample_prompt("transient"), previous_memory="")
    assert recovered.memory_text == "Recovered!"
    assert len(fake_sdk_retry.interactions.calls) == 2


def test_gemini_reflect_belief_graph_forces_update_beliefs_tool_and_handles_fallbacks() -> None:
    from agentic_society.models import ClaimKind, ClaimStance, SuspectedRole, TrustLevel

    fake_sdk = _FakeGenAIClient(
        responses=[
            # 1. Full valid delta patch
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_belief_1",
                        name="update_beliefs",
                        arguments={
                            "belief_updates": [
                                {
                                    "agent_id": "agent_2",
                                    "trust": "high",
                                    "suspected_role": "likely_doubler",
                                    "note": "Returned extra on probe.",
                                }
                            ],
                            "new_claims": [
                                {
                                    "source": "agent_2",
                                    "subject": "agent_2",
                                    "kind": "claimed_doubler",
                                    "summary": "Bob claimed he is the Doubler.",
                                    "stance": "believed",
                                }
                            ],
                            "claim_stance_updates": [{"claim_id": 1, "stance": "contradicted"}],
                            "strategic_plan": "Channel Round 2 initial funds through Bob.",
                        },
                    )
                ]
            ),
            # 2. Minimal empty patch (valid no-op delta)
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_belief_2",
                        name="update_beliefs",
                        arguments={},
                    )
                ]
            ),
            # 3. Missing tool call -> graceful fallback
            _FakeInteraction(steps=[], output_text="Not a tool call"),
            # 4. Invalid enum -> graceful fallback
            _FakeInteraction(
                steps=[
                    _FakeStep(
                        type="function_call",
                        id="call_belief_bad",
                        name="update_beliefs",
                        arguments={
                            "belief_updates": [{"agent_id": "agent_2", "trust": "super_high"}]
                        },
                    )
                ]
            ),
        ]
    )
    client = GeminiLLMClient(client=fake_sdk, retry_min_wait=0.0, retry_max_wait=0.0)

    r1 = client.reflect_belief_graph(_sample_prompt("belief-1"))
    assert isinstance(r1, BeliefReflectionResult)
    assert r1.fallback_reason is None
    assert r1.patch is not None
    assert r1.patch.belief_updates[0].trust == TrustLevel.HIGH
    assert r1.patch.belief_updates[0].suspected_role == SuspectedRole.LIKELY_DOUBLER
    assert r1.patch.new_claims[0].kind == ClaimKind.CLAIMED_DOUBLER
    assert r1.patch.new_claims[0].stance == ClaimStance.BELIEVED
    assert r1.patch.claim_stance_updates[0].claim_id == 1
    assert r1.patch.strategic_plan == "Channel Round 2 initial funds through Bob."

    call1 = fake_sdk.interactions.calls[0]
    assert call1["store"] is False
    assert [t["name"] for t in call1["tools"]] == ["update_beliefs"]
    assert call1["generation_config"]["tool_choice"] == {
        "allowed_tools": {"mode": "any", "tools": ["update_beliefs"]}
    }

    r2 = client.reflect_belief_graph(_sample_prompt("belief-2"))
    assert r2.fallback_reason is None
    assert r2.patch is not None
    assert r2.patch.belief_updates == []

    r3 = client.reflect_belief_graph(_sample_prompt("belief-missing"))
    assert r3.patch is None
    assert r3.fallback_reason is not None

    r4 = client.reflect_belief_graph(_sample_prompt("belief-bad-enum"))
    assert r4.patch is None
    assert r4.fallback_reason is not None


def test_mock_llm_client_reflect_belief_graph_scripted_and_default() -> None:
    from agentic_society.models import BeliefGraphPatch, OpponentBeliefUpdate, TrustLevel

    scripted_patch = BeliefGraphPatch(
        belief_updates=[
            OpponentBeliefUpdate(agent_id="agent_2", trust=TrustLevel.HIGH, note="Scripted high.")
        ],
        strategic_plan="Scripted plan.",
    )
    client = MockLLMClient(belief_patch_scripts=[scripted_patch, None])

    p1 = AssembledPrompt(
        system_instruction=(
            "Agent: Alice (agent_1) (Counterparty: Bob (agent_2)) -- End of Round 1."
        ),
        user_content="Body 1",
    )
    r1 = client.reflect_belief_graph(p1)
    assert r1.patch == scripted_patch
    assert r1.fallback_reason is None

    p2 = _sample_prompt("scripted-fallback")
    r2 = client.reflect_belief_graph(p2)
    assert r2.patch is None
    assert r2.fallback_reason is not None

    # Unscripted default extracts counterparty ID cleanly and emits deterministic patch
    p3 = AssembledPrompt(
        system_instruction=(
            "Agent: Alice (agent_1) (Counterparty: Carol (agent_3)) -- End of Round 1, Encounter 2."
        ),
        user_content="Body 3",
    )
    r3 = client.reflect_belief_graph(p3)
    assert r3.fallback_reason is None
    assert r3.patch is not None
    assert len(r3.patch.belief_updates) == 1
    assert r3.patch.belief_updates[0].agent_id == "agent_3"
    assert r3.patch.strategic_plan is not None
    assert client.recorded_reflection_prompts == [p1, p2, p3]


def _make_mock_http_client(
    responses: list[httpx.Response | Exception],
    captured_requests: list[httpx.Request],
) -> httpx.Client:
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        nxt = queue.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    return httpx.Client(transport=httpx.MockTransport(handler))


def _chat_tool_response(
    tool_name: str,
    arguments: object,
    *,
    call_id: str = "call_abc123",
    usage: dict[str, Any] | None = None,
) -> httpx.Response:
    arg_payload = arguments if isinstance(arguments, str) else json.dumps(arguments)
    body: dict[str, Any] = {
        "id": "chatcmpl-1",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {"name": tool_name, "arguments": arg_payload},
                        }
                    ],
                },
                "finish_reason": "tool_calls",
            }
        ],
    }
    if usage is not None:
        body["usage"] = usage
    return httpx.Response(200, json=body)


def test_resolve_llm_config_precedence_and_factory() -> None:
    # Default falls back to legacy GEMINI_* env vars
    cfg_legacy = resolve_llm_config(
        {
            "GEMINI_API_KEY": "legacy-gem-key",
            "GEMINI_MODEL": "gemini-3.5-flash-lite",
        }.get
    )
    assert cfg_legacy.provider == LLMProvider.GEMINI
    assert cfg_legacy.model == "gemini-3.5-flash-lite"
    assert cfg_legacy.api_key == "legacy-gem-key"

    # Unified LLM_* overrides legacy GEMINI_*
    cfg_unified = resolve_llm_config(
        {
            "GEMINI_API_KEY": "legacy-gem-key",
            "GEMINI_MODEL": "gemini-old",
            "LLM_PROVIDER": "gemini",
            "LLM_API_KEY": "unified-key",
            "LLM_MODEL": "gemini-new",
            "LLM_TIMEOUT_SEC": "45",
        }.get
    )
    assert cfg_unified.api_key == "unified-key"
    assert cfg_unified.model == "gemini-new"
    assert cfg_unified.timeout_sec == 45.0

    # OpenAI-compatible requires LLM_BASE_URL and LLM_MODEL (never inherits GEMINI_MODEL)
    with pytest.raises(ValueError, match="LLM_MODEL"):
        resolve_llm_config(
            {
                "LLM_PROVIDER": "openai_compatible",
                "LLM_BASE_URL": "https://api.mistral.ai/v1",
                "GEMINI_MODEL": "gemini-3.5-flash-lite",
            }.get
        )

    cfg_oai = resolve_llm_config(
        {
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": "https://api.mistral.ai/v1/",
            "LLM_MODEL": "mistral-small-latest",
            "LLM_API_KEY": "mistral-key",
            "LLM_PROMPT_CACHE_KEY": "auto",
        }.get
    )
    assert cfg_oai.provider == LLMProvider.OPENAI_COMPATIBLE
    assert cfg_oai.base_url == "https://api.mistral.ai/v1"
    assert cfg_oai.model == "mistral-small-latest"
    assert cfg_oai.prompt_cache_key == "auto"

    # Factory returns MockLLMClient without requiring credentials when mock=True
    mock_client = create_llm_client(LLMConfig(provider=LLMProvider.GEMINI, api_key=None), mock=True)
    assert isinstance(mock_client, MockLLMClient)

    oai_client = create_llm_client(cfg_oai)
    assert isinstance(oai_client, OpenAICompatibleLLMClient)
    assert isinstance(oai_client, LLMClient)


def test_openai_compatible_client_take_turn_succeeded_rejected_and_usage(tmp_path: Path) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("1000.00"))
    captured: list[httpx.Request] = []
    http_client = _make_mock_http_client(
        [
            # 1. No-transfer step with OpenAI prompt_tokens_details.cached_tokens
            _chat_tool_response(
                "take_turn",
                {
                    "private_thought": "Probe first with zero transfer.",
                    "transfer_amount": 0,
                    "public_message": "Hello, what deal do you propose?",
                },
                usage={
                    "prompt_tokens": 2000,
                    "completion_tokens": 120,
                    "prompt_tokens_details": {"cached_tokens": 1500},
                },
            ),
            # 2. Succeeded transfer with DeepSeek prompt_cache_hit_tokens
            _chat_tool_response(
                "take_turn",
                {
                    "private_thought": "Send $50 goodwill.",
                    "transfer_amount": 50,
                    "public_message": "I sent you $50.00!",
                },
                usage={
                    "prompt_tokens": 2200,
                    "completion_tokens": 140,
                    "prompt_cache_hit_tokens": 1600,
                },
            ),
            # 3a. Rejected overdraft transfer -> 3b. Forced speak follow-up
            _chat_tool_response(
                "take_turn",
                {
                    "private_thought": "Try $9999.",
                    "transfer_amount": 9999,
                    "public_message": "Sending $9999 now!",
                },
                call_id="mistralId9",
                usage={"prompt_tokens": 1800, "completion_tokens": 90},
            ),
            _chat_tool_response(
                "speak",
                {
                    "private_thought": "Bank rejected overdraft; pivot smoothly.",
                    "public_message": "Let me reconsider the amount.",
                },
                usage={
                    "prompt_tokens": 2100,
                    "completion_tokens": 110,
                    "prompt_tokens_details": {"cached_tokens": 1400},
                },
            ),
        ],
        captured,
    )
    client = OpenAICompatibleLLMClient(
        model="mistral-small-latest",
        base_url="https://api.mistral.ai/v1",
        api_key="test-key",
        http_client=http_client,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )

    r1 = client.run_interaction_step(
        _sample_prompt("oai-1"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )
    assert r1.tool_event is None
    assert r1.fallback_reason is None
    assert r1.speech.public_message == "Hello, what deal do you propose?"
    assert r1.usage == TokenUsage(
        input_tokens=2000, cached_input_tokens=1500, output_tokens=120, calls=1
    )
    # Default: NO prompt_cache_key field sent to strict providers
    req1_json = json.loads(captured[0].content.decode("utf-8"))
    assert "prompt_cache_key" not in req1_json
    assert req1_json["tool_choice"] == {"type": "function", "function": {"name": "take_turn"}}
    assert captured[0].headers["authorization"] == "Bearer test-key"

    r2 = client.run_interaction_step(
        _sample_prompt("oai-2"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=2),
    )
    assert r2.tool_event is not None and r2.tool_event.status == "succeeded"
    assert r2.usage == TokenUsage(
        input_tokens=2200, cached_input_tokens=1600, output_tokens=140, calls=1
    )

    r3 = client.run_interaction_step(
        _sample_prompt("oai-3"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=3),
    )
    assert r3.tool_event is not None and r3.tool_event.status == "rejected"
    assert r3.speech.public_message == "Let me reconsider the amount."
    assert r3.fallback_reason is None
    # Usage sums both calls (rejected take_turn + follow-up speak)
    assert r3.usage == TokenUsage(
        input_tokens=3900, cached_input_tokens=1400, output_tokens=200, calls=2
    )
    # Follow-up echoes exact provider tool_call_id and forces speak tool
    followup_json = json.loads(captured[3].content.decode("utf-8"))
    assert followup_json["tool_choice"] == {"type": "function", "function": {"name": "speak"}}
    assert followup_json["messages"][-2]["tool_calls"][0]["id"] == "mistralId9"
    assert followup_json["messages"][-1]["role"] == "tool"
    assert followup_json["messages"][-1]["tool_call_id"] == "mistralId9"


def test_openai_compatible_client_reflections_fallbacks_cache_key_and_localhost() -> None:
    captured: list[httpx.Request] = []
    http_client = _make_mock_http_client(
        [
            # 1. update_beliefs valid
            _chat_tool_response(
                "update_beliefs",
                {
                    "belief_updates": [
                        {"agent_id": "agent_2", "trust": "high", "note": "Reciprocated."}
                    ],
                    "strategic_plan": "Partner with agent_2.",
                },
                usage={"prompt_tokens": 1200, "completion_tokens": 80},
            ),
            # 2. update_beliefs malformed JSON -> graceful fallback
            _chat_tool_response("update_beliefs", "{not-valid-json"),
            # 3. reflect_memory plain text
            httpx.Response(
                200,
                json={
                    "choices": [{"message": {"role": "assistant", "content": "Short memory."}}],
                    "usage": {"prompt_tokens": 900, "completion_tokens": 20},
                },
            ),
        ],
        captured,
    )
    # Localhost omits Authorization header and opts into auto prompt_cache_key
    client = OpenAICompatibleLLMClient(
        model="qwen3:14b",
        base_url="http://127.0.0.1:11434/v1",
        api_key=None,
        prompt_cache_key="auto",
        http_client=http_client,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )

    b1 = client.reflect_belief_graph(_sample_prompt("b1"))
    assert b1.fallback_reason is None
    assert b1.patch is not None
    assert b1.patch.belief_updates[0].agent_id == "agent_2"
    assert b1.usage == TokenUsage(
        input_tokens=1200, cached_input_tokens=0, output_tokens=80, calls=1
    )
    assert "authorization" not in {k.lower() for k in captured[0].headers}
    req1_json = json.loads(captured[0].content.decode("utf-8"))
    assert isinstance(req1_json.get("prompt_cache_key"), str) and req1_json["prompt_cache_key"]
    # Auto cache key hashes shared tournament prefix so different agents share the same replica
    p_a = AssembledPrompt(
        system_instruction="Shared Goal\n\nYour Identity:\n- Active Speaker: Alice",
        user_content="User A",
    )
    p_b = AssembledPrompt(
        system_instruction="Shared Goal\n\nYour Identity:\n- Active Speaker: Bob",
        user_content="User B",
    )
    assert client._resolve_cache_key(p_a) == client._resolve_cache_key(p_b)

    b2 = client.reflect_belief_graph(_sample_prompt("b2"))
    assert b2.patch is None
    assert b2.fallback_reason is not None

    m1 = client.reflect_memory(_sample_prompt("m1"), previous_memory="Old.")
    assert m1.memory_text == "Short memory."
    assert m1.fallback_reason is None
    assert m1.usage == TokenUsage(
        input_tokens=900, cached_input_tokens=0, output_tokens=20, calls=1
    )


def test_openai_compatible_client_retries_transient_and_fails_fast_on_auth_or_cap() -> None:
    captured: list[httpx.Request] = []
    # Transient 429 + 503 + timeout -> succeeds on 4th attempt
    http_client = _make_mock_http_client(
        [
            httpx.Response(429, json={"error": {"message": "Rate limit exceeded, retry soon"}}),
            httpx.Response(503, text="Upstream unavailable"),
            httpx.ReadTimeout("timed out"),
            httpx.Response(
                200,
                json={"choices": [{"message": {"role": "assistant", "content": "Recovered."}}]},
            ),
        ],
        captured,
    )
    client = OpenAICompatibleLLMClient(
        model="gpt-5-nano",
        base_url="https://api.openai.com/v1",
        api_key="sk-test",
        http_client=http_client,
        max_retries=5,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    res = client.reflect_memory(_sample_prompt("retry"), previous_memory="Prev.")
    assert res.memory_text == "Recovered."
    assert len(captured) == 4

    # 401 auth error -> fails fast (1 attempt only)
    auth_captured: list[httpx.Request] = []
    auth_client = OpenAICompatibleLLMClient(
        model="gpt-5-nano",
        base_url="https://api.openai.com/v1",
        api_key="bad-key",
        http_client=_make_mock_http_client(
            [httpx.Response(401, json={"error": {"message": "Invalid API key"}})],
            auth_captured,
        ),
        max_retries=5,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    with pytest.raises(LLMAPIError) as exc_info:
        auth_client.reflect_memory(_sample_prompt("auth"), previous_memory="Prev.")
    assert exc_info.value.status_code == 401
    assert len(auth_captured) == 1

    # Spending cap 429 -> fails fast (1 attempt only) and triggers is_spending_cap_error
    cap_captured: list[httpx.Request] = []
    cap_client = OpenAICompatibleLLMClient(
        model="gpt-5-nano",
        base_url="https://api.openai.com/v1",
        api_key="sk-cap",
        http_client=_make_mock_http_client(
            [
                httpx.Response(
                    429,
                    json={"error": {"code": "insufficient_quota", "message": "Billing cap hit"}},
                )
            ],
            cap_captured,
        ),
        max_retries=5,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    with pytest.raises(LLMAPIError) as cap_exc:
        cap_client.reflect_memory(_sample_prompt("cap"), previous_memory="Prev.")
    assert len(cap_captured) == 1
    assert is_spending_cap_error(cap_exc.value) is True


def test_gemini_client_extracts_token_and_cached_usage(tmp_path: Path) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("1000.00"))
    fake_usage = type(
        "_Usage",
        (),
        {
            "total_input_tokens": 3000,
            "total_cached_tokens": 2000,
            "total_output_tokens": 150,
        },
    )()
    fake_resp = _FakeInteraction(
        steps=[
            _FakeStep(
                type="function_call",
                id="c1",
                name="take_turn",
                arguments={
                    "private_thought": "Hold steady.",
                    "transfer_amount": 0,
                    "public_message": "Let's negotiate.",
                },
            )
        ]
    )
    fake_resp.usage = fake_usage  # type: ignore[attr-defined]
    fake_sdk = _FakeGenAIClient([fake_resp])
    client = GeminiLLMClient(client=fake_sdk, retry_min_wait=0.0, retry_max_wait=0.0)

    res = client.run_interaction_step(
        _sample_prompt("gem-usage"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )
    assert res.usage == TokenUsage(
        input_tokens=3000, cached_input_tokens=2000, output_tokens=150, calls=1
    )


def test_openai_compatible_client_degrades_gracefully_on_safety_filter_but_raises_real_400(
    tmp_path: Path,
) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("1000.00"))
    safety_err = LLMAPIError(
        "OpenAI-compatible API error (400): Your request was flagged by our safety system.",
        status_code=400,
        body='{"error":{"message":"Your request was flagged by our safety system."}}',
    )
    bad_param_err = LLMAPIError(
        "OpenAI-compatible API error (400): Unknown parameter 'foo'",
        status_code=400,
        body='{"error":{"message":"Unknown parameter foo"}}',
    )
    assert is_safety_filter_error(safety_err) is True
    assert is_safety_filter_error(bad_param_err) is False

    captured: list[httpx.Request] = []
    safety_resp = httpx.Response(
        400,
        json={"error": {"message": "Your request was flagged by our safety system."}},
    )
    bad_param_resp = httpx.Response(
        400,
        json={"error": {"message": "Unknown parameter 'foo'"}},
    )
    client = OpenAICompatibleLLMClient(
        model="gpt-5.4-nano",
        base_url="https://api.openai.com/v1",
        api_key="sk-test",
        http_client=_make_mock_http_client(
            [safety_resp, safety_resp, safety_resp, bad_param_resp],
            captured,
        ),
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )

    # 1. Interaction step degrades gracefully to fallback speech (no crash, 0 retries)
    step = client.run_interaction_step(
        _sample_prompt("safety-step"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )
    assert step.tool_event is None
    assert step.speech.public_message == FALLBACK_PUBLIC_MESSAGE
    assert step.fallback_reason is not None
    assert "safety" in step.fallback_reason.lower()

    # 2. Belief reflection degrades gracefully to patch=None
    belief = client.reflect_belief_graph(_sample_prompt("safety-belief"))
    assert belief.patch is None
    assert belief.fallback_reason is not None
    assert "safety" in belief.fallback_reason.lower()

    # 3. Markdown memory reflection preserves previous memory
    mem = client.reflect_memory(_sample_prompt("safety-mem"), previous_memory="Keep previous.")
    assert mem.memory_text == "Keep previous."
    assert mem.fallback_reason is not None
    assert "safety" in mem.fallback_reason.lower()

    # 4. Non-safety 400 still raises LLMAPIError (never silently swallowed!)
    with pytest.raises(LLMAPIError) as exc_info:
        client.run_interaction_step(
            _sample_prompt("bad-param"),
            sender="agent_a",
            recipient="agent_b",
            transfer_executor=lambda amt: bank.send_money(
                "agent_a", "agent_b", amt, turn=1, step=2
            ),
        )
    assert exc_info.value.status_code == 400
    assert len(captured) == 4


def test_gemini_client_degrades_gracefully_on_safety_filter_error(tmp_path: Path) -> None:
    bank = BankEngine.initialize(tmp_path / "bank.json", initial_balance=Decimal("1000.00"))
    gem_safety = genai_errors.APIError(
        400,
        {"error": {"message": "Request blocked due to PROHIBITED_CONTENT safety policy."}},
    )
    assert is_safety_filter_error(gem_safety) is True

    fake_sdk = _FakeGenAIClient([gem_safety, gem_safety])
    client = GeminiLLMClient(client=fake_sdk, retry_min_wait=0.0, retry_max_wait=0.0)

    step = client.run_interaction_step(
        _sample_prompt("gem-safety"),
        sender="agent_a",
        recipient="agent_b",
        transfer_executor=lambda amt: bank.send_money("agent_a", "agent_b", amt, turn=1, step=1),
    )
    assert step.speech.public_message == FALLBACK_PUBLIC_MESSAGE
    assert step.fallback_reason is not None
    assert "safety" in step.fallback_reason.lower()

    belief = client.reflect_belief_graph(_sample_prompt("gem-safety-belief"))
    assert belief.patch is None
    assert belief.fallback_reason is not None
