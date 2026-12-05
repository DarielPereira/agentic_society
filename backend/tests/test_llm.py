from decimal import Decimal
from pathlib import Path

from agentic_society.bank import BankEngine
from agentic_society.llm import (
    FALLBACK_PUBLIC_MESSAGE,
    InteractionStepResult,
    LLMClient,
    MemoryReflectionResult,
    MockLLMClient,
    MockTurnScript,
    make_fallback_speech,
)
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
