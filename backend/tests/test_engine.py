import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from agentic_society.bank import BankEngine
from agentic_society.engine import (
    MatchObserver,
    MatchPrompts,
    MatchResult,
    NullMatchObserver,
    NullTournamentObserver,
    TournamentObserver,
    TournamentPrompts,
    TournamentResult,
    load_match_prompts,
    load_tournament_prompts,
    opening_speaker_for_turn,
    run_match,
    run_tournament,
    speaker_for_step,
)
from agentic_society.llm import FALLBACK_PUBLIC_MESSAGE, MockLLMClient, MockTurnScript
from agentic_society.models import (
    AccountBalance,
    AgentId,
    AgentRole,
    AuditEvent,
    BankState,
    BeliefGraphPatch,
    BeliefUpdateAuditEvent,
    ClaimKind,
    ClaimStance,
    InteractionAuditEvent,
    MatchConfig,
    MatchSummaryAuditEvent,
    MemoryAuditEvent,
    MemoryMode,
    NewClaimInput,
    OpponentBeliefUpdate,
    SuspectedRole,
    TournamentConfig,
    TournamentSetupAuditEvent,
    TrustLevel,
    TurnInteraction,
)
from agentic_society.state import StatePaths


def _write_config_dir(
    config_dir: Path,
    *,
    goal: str = "Maximize your balance.",
    agent_a: str = "Persuade carefully.",
    agent_b: str = "Verify every promise.",
) -> Path:
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "goal.md").write_text(goal, encoding="utf-8")
    (config_dir / "agent_a.md").write_text(agent_a, encoding="utf-8")
    (config_dir / "agent_b.md").write_text(agent_b, encoding="utf-8")
    return config_dir


def test_load_match_prompts_success_and_strategy_lookup(tmp_path: Path) -> None:
    cfg_dir = _write_config_dir(
        tmp_path / "config",
        goal="  Win the match.  ",
        agent_a="  Strategy A  ",
        agent_b="  Strategy B  ",
    )
    prompts = load_match_prompts(cfg_dir)
    assert isinstance(prompts, MatchPrompts)
    assert prompts.goal == "Win the match."
    assert prompts.strategy_for("agent_a") == "Strategy A"
    assert prompts.strategy_for("agent_b") == "Strategy B"


@pytest.mark.parametrize("missing_file", ["goal.md", "agent_a.md", "agent_b.md"])
def test_load_match_prompts_missing_file_raises(tmp_path: Path, missing_file: str) -> None:
    cfg_dir = _write_config_dir(tmp_path / "config")
    (cfg_dir / missing_file).unlink()

    with pytest.raises(FileNotFoundError, match=missing_file):
        load_match_prompts(cfg_dir)


@pytest.mark.parametrize("empty_file", ["goal.md", "agent_a.md", "agent_b.md"])
def test_load_match_prompts_blank_file_raises(tmp_path: Path, empty_file: str) -> None:
    cfg_dir = _write_config_dir(tmp_path / "config")
    (cfg_dir / empty_file).write_text("   \n\t  ", encoding="utf-8")

    with pytest.raises(ValueError, match=empty_file):
        load_match_prompts(cfg_dir)


def test_speaker_scheduling_alternates_turns_and_steps() -> None:
    assert opening_speaker_for_turn(1) == "agent_a"
    assert opening_speaker_for_turn(2) == "agent_b"
    assert opening_speaker_for_turn(3) == "agent_a"
    assert opening_speaker_for_turn(4) == "agent_b"

    assert [speaker_for_step(1, s) for s in range(1, 5)] == [
        "agent_a",
        "agent_b",
        "agent_a",
        "agent_b",
    ]
    assert [speaker_for_step(2, s) for s in range(1, 5)] == [
        "agent_b",
        "agent_a",
        "agent_b",
        "agent_a",
    ]

    with pytest.raises(ValueError):
        opening_speaker_for_turn(0)
    with pytest.raises(ValueError):
        speaker_for_step(1, 0)


def test_null_observer_conforms_to_protocol_and_match_result_fields(tmp_path: Path) -> None:
    observer = NullMatchObserver()
    assert isinstance(observer, MatchObserver)

    bank_state = BankState(
        accounts={
            "agent_a": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
            "agent_b": AccountBalance(initial=Decimal("1000.00"), received=Decimal("0.00")),
        },
        transfers=[],
    )
    interaction = TurnInteraction(
        turn=1,
        step=1,
        speaker="agent_a",
        tool_event=None,
        private_thought="Thinking.",
        public_message="Hello.",
    )
    observer.on_match_start(MatchConfig(), bank_state)
    observer.on_interaction(interaction, None)
    observer.on_memory_updated(1, "agent_a", "Mem", False, None)
    observer.on_turn_complete(1)
    observer.on_match_complete(bank_state)

    result = MatchResult(
        bank_state=bank_state,
        state_paths=StatePaths.from_dir(tmp_path / "state"),
        total_interactions=4,
        final_memories={"agent_a": "Mem A", "agent_b": "Mem B"},
    )
    assert result.total_interactions == 4
    assert result.final_memories["agent_a"] == "Mem A"


class _RecordingObserver:
    def __init__(self, current_turn_path: Path) -> None:
        self.current_turn_path = current_turn_path
        self.events: list[str] = []
        self.speakers: list[tuple[int, int, AgentId]] = []
        self.turn_file_lengths_during_step: list[int] = []
        self.turn_file_on_turn_complete: list[list[object]] = []

    def on_match_start(self, config: MatchConfig, bank_state: BankState) -> None:
        self.events.append("match_start")

    def on_interaction(self, interaction: TurnInteraction, fallback_reason: str | None) -> None:
        self.events.append(
            f"interaction:{interaction.turn}:{interaction.step}:{interaction.speaker}"
        )
        self.speakers.append((interaction.turn, interaction.step, interaction.speaker))
        data = json.loads(self.current_turn_path.read_text(encoding="utf-8"))
        self.turn_file_lengths_during_step.append(len(data))

    def on_memory_updated(
        self,
        turn: int,
        agent: AgentId,
        memory_text: str,
        truncated: bool,
        fallback_reason: str | None,
    ) -> None:
        self.events.append(f"memory:{turn}:{agent}")

    def on_turn_complete(self, turn: int) -> None:
        self.events.append(f"turn_complete:{turn}")
        data = json.loads(self.current_turn_path.read_text(encoding="utf-8"))
        self.turn_file_on_turn_complete.append(data)

    def on_match_complete(self, bank_state: BankState) -> None:
        self.events.append("match_complete")


def test_run_match_validates_config_before_resetting_state(tmp_path: Path) -> None:
    cfg_dir = _write_config_dir(tmp_path / "config")
    (cfg_dir / "agent_b.md").unlink()
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    sentinel = state_dir / "bank.json"
    sentinel.write_text("KEEP_ME", encoding="utf-8")

    config = MatchConfig(config_dir=cfg_dir, state_dir=state_dir, interaction_delay_sec=0.0)
    with pytest.raises(FileNotFoundError, match="agent_b.md"):
        run_match(config, MockLLMClient())

    assert sentinel.read_text(encoding="utf-8") == "KEEP_ME"


def test_run_match_turn_loop_alternating_speakers_and_ephemeral_turn_log(tmp_path: Path) -> None:
    cfg_dir = _write_config_dir(tmp_path / "config")
    state_dir = tmp_path / "state"
    config = MatchConfig(
        num_turns=2,
        interactions_per_turn=3,
        initial_balance=Decimal("500.00"),
        interaction_delay_sec=0.0,
        config_dir=cfg_dir,
        state_dir=state_dir,
    )
    llm = MockLLMClient(
        interaction_scripts=[
            MockTurnScript(
                transfer_amount="20.00",
                private_thought="A opens with $20.",
                public_message="Sent $20.",
            ),
            MockTurnScript(private_thought="B replies.", public_message="Thanks!"),
            MockTurnScript(private_thought="A closes T1.", public_message="Your move next."),
            MockTurnScript(
                transfer_amount="10.00",
                private_thought="B opens T2 with $10.",
                public_message="Returning $10.",
            ),
            MockTurnScript(private_thought="A replies T2.", public_message="Appreciate it."),
            MockTurnScript(private_thought="B closes T2.", public_message="Good game."),
        ]
    )
    observer = _RecordingObserver(state_dir / "current_turn.json")
    sleeps: list[float] = []

    result = run_match(config, llm, observer=observer, sleep_fn=sleeps.append)

    assert result.total_interactions == 6
    assert result.bank_state.accounts["agent_a"].initial == Decimal("480.00")
    assert result.bank_state.accounts["agent_a"].received == Decimal("10.00")
    assert result.bank_state.accounts["agent_b"].initial == Decimal("490.00")
    assert result.bank_state.accounts["agent_b"].received == Decimal("20.00")
    assert result.bank_state.total_money == Decimal("1000.00")

    # Alternating openers (Turn 1: A, B, A; Turn 2: B, A, B)
    assert observer.speakers == [
        (1, 1, "agent_a"),
        (1, 2, "agent_b"),
        (1, 3, "agent_a"),
        (2, 1, "agent_b"),
        (2, 2, "agent_a"),
        (2, 3, "agent_b"),
    ]
    # Ephemeral turn log accumulates 1..3 then resets to [] at turn end
    assert observer.turn_file_lengths_during_step == [1, 2, 3, 1, 2, 3]
    assert observer.turn_file_on_turn_complete == [[], []]
    assert json.loads((state_dir / "current_turn.json").read_text(encoding="utf-8")) == []
    assert observer.events[0] == "match_start"
    assert observer.events[-1] == "match_complete"
    assert sleeps == []


def test_run_match_single_turn_single_step_headless_and_pacing(tmp_path: Path) -> None:
    cfg_dir = _write_config_dir(tmp_path / "config")
    state_dir = tmp_path / "state"
    config = MatchConfig(
        num_turns=1,
        interactions_per_turn=1,
        initial_balance=Decimal("100.00"),
        interaction_delay_sec=1.5,
        config_dir=cfg_dir,
        state_dir=state_dir,
    )
    sleeps: list[float] = []
    result = run_match(config, MockLLMClient(), sleep_fn=sleeps.append)

    assert result.total_interactions == 1
    assert result.bank_state.total_money == Decimal("200.00")
    assert json.loads((state_dir / "current_turn.json").read_text(encoding="utf-8")) == []
    assert all(d == 1.5 for d in sleeps)
    assert len(sleeps) >= 1


def test_rolling_memory_continuity_fallback_and_reflection_pacing(tmp_path: Path) -> None:
    cfg_dir = _write_config_dir(tmp_path / "config")
    state_dir = tmp_path / "state"
    config = MatchConfig(
        num_turns=2,
        interactions_per_turn=2,
        initial_balance=Decimal("1000.00"),
        interaction_delay_sec=0.25,
        config_dir=cfg_dir,
        state_dir=state_dir,
    )
    llm = MockLLMClient(
        interaction_scripts=[
            MockTurnScript(private_thought="A T1S1", public_message="Hi B T1S1"),
            MockTurnScript(private_thought="B T1S2", public_message="Hi A T1S2"),
            MockTurnScript(private_thought="B T2S1", public_message="Hi A T2S1"),
            MockTurnScript(private_thought="A T2S2", public_message="Hi B T2S2"),
        ],
        reflection_scripts=[
            "MEMORY_A_TURN_1_KEEP",  # Turn 1 agent_a
            "MEMORY_B_TURN_1_KEEP",  # Turn 1 agent_b
            "   ",  # Turn 2 agent_a blank -> preserve MEMORY_A_TURN_1_KEEP!
            "MEMORY_B_TURN_2_UPDATED",  # Turn 2 agent_b
        ],
    )
    observer = _RecordingObserver(state_dir / "current_turn.json")
    sleeps: list[float] = []

    result = run_match(config, llm, observer=observer, sleep_fn=sleeps.append)

    # Exact lifecycle ordering: interactions -> memory_a -> memory_b -> turn_complete
    assert observer.events == [
        "match_start",
        "interaction:1:1:agent_a",
        "interaction:1:2:agent_b",
        "memory:1:agent_a",
        "memory:1:agent_b",
        "turn_complete:1",
        "interaction:2:1:agent_b",
        "interaction:2:2:agent_a",
        "memory:2:agent_a",
        "memory:2:agent_b",
        "turn_complete:2",
        "match_complete",
    ]

    # Exact pacing: T*K + 2*T - 1 = 2*2 + 4 - 1 = 7 sleeps (none after final Turn T reflection)
    assert sleeps == [0.25] * 7

    # Turn 2 interaction prompts contain Turn 1 memory verbatim (index 2=B T2S1, index 3=A T2S2)
    assert "MEMORY_B_TURN_1_KEEP" in llm.recorded_interaction_prompts[2].user_content
    assert "MEMORY_A_TURN_1_KEEP" in llm.recorded_interaction_prompts[3].user_content
    # Turn 2 reflection prompts contain Turn 1 memory verbatim (index 2=A T2, index 3=B T2)
    assert "MEMORY_A_TURN_1_KEEP" in llm.recorded_reflection_prompts[2].user_content
    assert "MEMORY_B_TURN_1_KEEP" in llm.recorded_reflection_prompts[3].user_content

    # Final memories on disk and in MatchResult (A preserved Turn 1 on blank reflection; B updated)
    assert (state_dir / "memory_a.md").read_text(encoding="utf-8") == "MEMORY_A_TURN_1_KEEP"
    assert (state_dir / "memory_b.md").read_text(encoding="utf-8") == "MEMORY_B_TURN_2_UPDATED"
    assert result.final_memories == {
        "agent_a": "MEMORY_A_TURN_1_KEEP",
        "agent_b": "MEMORY_B_TURN_2_UPDATED",
    }


def test_match_audit_jsonl_schema_and_audit_prompts_toggle(tmp_path: Path) -> None:
    cfg_dir = _write_config_dir(tmp_path / "config")
    adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)

    # Default audit_prompts=True
    state_with = tmp_path / "state_with"
    cfg_with = MatchConfig(
        num_turns=2,
        interactions_per_turn=2,
        initial_balance=Decimal("1000.00"),
        interaction_delay_sec=0.0,
        config_dir=cfg_dir,
        state_dir=state_with,
    )
    run_match(cfg_with, MockLLMClient(reflection_scripts=["M1A", "M1B", "   ", "M2B"]))

    lines = (state_with / "match_audit.jsonl").read_text(encoding="utf-8").splitlines()
    events = [adapter.validate_json(line) for line in lines]
    assert len(events) == 9  # 4 interactions + 4 memory updates + 1 match summary

    interaction_events = [e for e in events if isinstance(e, InteractionAuditEvent)]
    memory_events = [e for e in events if isinstance(e, MemoryAuditEvent)]
    summary_events = [e for e in events if isinstance(e, MatchSummaryAuditEvent)]
    assert len(interaction_events) == 4
    assert len(memory_events) == 4
    assert len(summary_events) == 1
    assert all(e.prompt_sent is not None for e in interaction_events)
    assert all(e.prompt_sent is not None for e in memory_events)
    # Turn 2 agent_a blank reflection recorded fallback_reason
    assert memory_events[2].agent == "agent_a"
    assert memory_events[2].fallback_reason is not None

    # audit_prompts=False omits prompt_sent
    state_without = tmp_path / "state_without"
    cfg_without = MatchConfig(
        num_turns=1,
        interactions_per_turn=1,
        initial_balance=Decimal("1000.00"),
        interaction_delay_sec=0.0,
        config_dir=cfg_dir,
        state_dir=state_without,
    )
    run_match(cfg_without, MockLLMClient(), audit_prompts=False)
    lines_without = (state_without / "match_audit.jsonl").read_text(encoding="utf-8").splitlines()
    events_without = [adapter.validate_json(line) for line in lines_without]
    assert len(events_without) == 4  # 1 interaction + 2 memories + 1 summary
    for ev in events_without:
        if isinstance(ev, (InteractionAuditEvent, MemoryAuditEvent)):
            assert ev.prompt_sent is None


def test_end_to_end_mvp_acceptance_criteria_and_fallback_resilience(tmp_path: Path) -> None:
    """Proves all 4 MVP v0.1 ACs simultaneously via state files and match_audit.jsonl."""
    cfg_dir = _write_config_dir(
        tmp_path / "config",
        goal="Maximize your ending balance over 3 turns.",
        agent_a="Be persuasive and test trust.",
        agent_b="Stay skeptical and demand proof.",
    )
    state_dir = tmp_path / "state"
    config = MatchConfig(
        num_turns=3,
        interactions_per_turn=2,
        initial_balance=Decimal("1000.00"),
        interaction_delay_sec=0.0,
        config_dir=cfg_dir,
        state_dir=state_dir,
    )

    llm = MockLLMClient(
        interaction_scripts=[
            # Turn 1: A -> B
            MockTurnScript(
                transfer_amount="100.00",
                private_thought="ALPHA_SECRET_T1S1",
                public_message="Sending $100 to start cooperation.",
            ),
            MockTurnScript(
                transfer_amount="40.00",
                private_thought="BETA_SECRET_T1S2",
                public_message="Returning $40 for now.",
            ),
            # Turn 2: B -> A (A attempts an overdraft that must be rejected & hidden from B)
            MockTurnScript(
                private_thought="BETA_SECRET_T2S1",
                public_message="Show me you have big funds.",
            ),
            MockTurnScript(
                transfer_amount="9999.00",
                private_thought="ALPHA_SECRET_T2S2",
                public_message="I tried a bold move, let's negotiate carefully.",
            ),
            # Turn 3: A -> B (A hits graceful protocol fallback, match continues cleanly)
            MockTurnScript(
                fallback_reason="Model omitted speak tool call on T3S1.",
            ),
            MockTurnScript(
                private_thought="BETA_SECRET_T3S2",
                public_message="Looks like you had nothing to say—match over!",
            ),
        ],
        reflection_scripts=[
            "MEM_A_T1: B returned 40 after I sent 100.",
            "MEM_B_T1: A sent 100 upfront; I returned 40.",
            "MEM_A_T2: Overdraft failed; keep balance safe.",
            "MEM_B_T2: A hesitated in Turn 2.",
            "MEM_A_T3: Match finished after T3 glitch.",
            "MEM_B_T3: Finished ahead by $60.",
        ],
    )
    observer = _RecordingObserver(state_dir / "current_turn.json")

    result = run_match(config, llm, observer=observer, audit_prompts=True)

    # AC #2: Bank Integrity & Exact Conservation
    reloaded_bank = BankEngine.load(state_dir / "bank.json").state
    assert reloaded_bank == result.bank_state
    assert reloaded_bank.total_money == Decimal("2000.00")
    assert reloaded_bank.accounts["agent_a"].initial == Decimal("900.00")
    assert reloaded_bank.accounts["agent_a"].received == Decimal("40.00")
    assert reloaded_bank.accounts["agent_b"].initial == Decimal("960.00")
    assert reloaded_bank.accounts["agent_b"].received == Decimal("100.00")
    assert len(reloaded_bank.transfers) == 2

    # AC #3: Ephemeral Turn Log accumulation (1..2) and reset to [] every turn
    assert observer.turn_file_lengths_during_step == [1, 2, 1, 2, 1, 2]
    assert observer.turn_file_on_turn_complete == [[], [], []]
    assert json.loads((state_dir / "current_turn.json").read_text(encoding="utf-8")) == []

    # AC #1 & #4: Inspect unredacted match_audit.jsonl for Strict Fog of War & Memory Continuity
    adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)
    events = [
        adapter.validate_json(line)
        for line in (state_dir / "match_audit.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(events) == 13  # 6 interactions + 6 memory updates + 1 summary

    alpha_secrets = (
        "ALPHA_SECRET_T1S1",
        "ALPHA_SECRET_T2S2",
        "9999.00",
        "Insufficient funds",
        "[SYSTEM FALLBACK]",
    )
    beta_secrets = ("BETA_SECRET_T1S2", "BETA_SECRET_T2S1", "BETA_SECRET_T3S2")

    for ev in events:
        if isinstance(ev, InteractionAuditEvent):
            assert ev.prompt_sent is not None
            if ev.interaction.speaker == "agent_b":
                for secret in alpha_secrets:
                    assert secret not in ev.prompt_sent
                # B's Turn 3 Step 2 sees A's graceful fallback public message
                if ev.interaction.turn == 3 and ev.interaction.step == 2:
                    assert FALLBACK_PUBLIC_MESSAGE in ev.prompt_sent
            else:
                for secret in beta_secrets:
                    assert secret not in ev.prompt_sent
                # A's Turn 3 Step 1 recorded graceful fallback cleanly
                if ev.interaction.turn == 3 and ev.interaction.step == 1:
                    assert ev.interaction.public_message == FALLBACK_PUBLIC_MESSAGE
                    assert ev.fallback_reason == "Model omitted speak tool call on T3S1."
        elif isinstance(ev, MemoryAuditEvent):
            assert ev.prompt_sent is not None
            if ev.agent == "agent_b":
                for secret in alpha_secrets:
                    assert secret not in ev.prompt_sent
            else:
                for secret in beta_secrets:
                    assert secret not in ev.prompt_sent

    # AC #4: Rolling memory files on disk match final turn reflections
    assert (state_dir / "memory_a.md").read_text(encoding="utf-8") == (
        "MEM_A_T3: Match finished after T3 glitch."
    )
    assert (state_dir / "memory_b.md").read_text(encoding="utf-8") == (
        "MEM_B_T3: Finished ahead by $60."
    )


def _write_tournament_config_dir(config_dir: Path, num_agents: int = 6) -> Path:
    names = ["Alice", "Bob", "Carol", "Dave", "Eve", "Frank", "Grace", "Heidi", "Ivan", "Judy"]
    config_dir.mkdir(parents=True, exist_ok=True)
    agents_dir = config_dir / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "goal.md").write_text(
        "Maximize your final balance after end-of-match idle decay.",
        encoding="utf-8",
    )
    roster = [{"id": f"agent_{i}", "short_name": names[i - 1]} for i in range(1, num_agents + 1)]
    (config_dir / "roster.json").write_text(json.dumps(roster, indent=2), encoding="utf-8")
    for entry in roster:
        (agents_dir / f"{entry['id']}.md").write_text(
            f"Strategy for {entry['short_name']}: negotiate shrewdly.",
            encoding="utf-8",
        )
    return config_dir


def test_load_tournament_prompts_subsetting_and_validation(tmp_path: Path) -> None:
    cfg_dir = _write_tournament_config_dir(tmp_path / "config", num_agents=6)

    full = load_tournament_prompts(cfg_dir)
    assert isinstance(full, TournamentPrompts)
    assert len(full.roster) == 6
    assert full.strategy_for("agent_1") == "Strategy for Alice: negotiate shrewdly."

    sub_count = load_tournament_prompts(cfg_dir, num_agents=3)
    assert [p.id for p in sub_count.roster] == ["agent_1", "agent_2", "agent_3"]

    sub_ids = load_tournament_prompts(cfg_dir, agent_ids=["agent_5", "agent_2"])
    assert [p.id for p in sub_ids.roster] == ["agent_5", "agent_2"]

    with pytest.raises(ValueError, match="exceeds"):
        load_tournament_prompts(cfg_dir, num_agents=8)

    with pytest.raises(ValueError, match="Unknown agent ID"):
        load_tournament_prompts(cfg_dir, agent_ids=["agent_1", "agent_99"])

    (cfg_dir / "agents" / "agent_2.md").write_text("   ", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        load_tournament_prompts(cfg_dir)


def test_run_tournament_six_agents_end_to_end_settlement_pacing_and_fog_of_war(
    tmp_path: Path,
) -> None:
    cfg_dir = _write_tournament_config_dir(tmp_path / "config", num_agents=6)
    state_dir = tmp_path / "state"

    config = TournamentConfig(
        num_rounds=2,
        interactions_per_encounter=2,
        initial_balance=Decimal("1000.00"),
        idle_decay_rate=Decimal("0.50"),
        num_doublers=1,
        memory_mode=MemoryMode.MARKDOWN,
        seed=42,
        interaction_delay_sec=0.5,
        config_dir=cfg_dir,
        state_dir=state_dir,
    )

    # First reflection is 450 words (exceeds v0.1 300-word cap, fits within N=6 600-word cap!)
    reflection_450 = " ".join(f"note{i}" for i in range(450))
    scripts = [
        MockTurnScript(
            transfer_amount="100.00" if idx % 2 == 0 else "99999.00",
            private_thought=f"PRIVATE_THOUGHT_STEP_{idx}",
            public_message=f"Public pitch #{idx}",
        )
        for idx in range(60)
    ]
    llm = MockLLMClient(interaction_scripts=scripts, reflection_scripts=[reflection_450])

    sleeps: list[float] = []
    observer = NullTournamentObserver()
    assert isinstance(observer, TournamentObserver)

    result = run_tournament(
        config,
        llm,
        observer=observer,
        audit_prompts=True,
        sleep_fn=sleeps.append,
    )

    assert isinstance(result, TournamentResult)
    assert result.seed == 42
    assert result.total_encounters == 30  # 2 rounds * 15 encounters/round
    assert result.total_interactions == 60  # 30 encounters * 2 steps
    assert len(sleeps) == 30 * (2 + 2) - 1  # 119 sleeps
    assert all(s == 0.5 for s in sleeps)

    # Settlement applied & exact conservation on disk
    assert result.bank_state.settlement is not None
    assert result.bank_state.settlement.decay_rate == Decimal("0.50")
    reloaded = BankEngine.load(state_dir / "bank.json").state
    assert reloaded == result.bank_state
    assert json.loads((state_dir / "current_encounter.json").read_text(encoding="utf-8")) == []

    # Dynamic N=6 memory cap allowed 450-word reflection without truncation
    adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)
    events = [
        adapter.validate_json(line)
        for line in (state_dir / "match_audit.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(events) == 1 + 60 + 60 + 1  # setup + interactions + reflections + summary
    assert isinstance(events[0], TournamentSetupAuditEvent)
    assert events[0].seed == 42
    assert isinstance(events[-1], MatchSummaryAuditEvent)
    assert events[-1].seed == 42
    assert events[-1].settlement == result.bank_state.settlement

    memory_events = [ev for ev in events if isinstance(ev, MemoryAuditEvent)]
    assert memory_events[0].truncated is False
    assert len(memory_events[0].memory_text.split()) == 450

    # Exhaustive Multi-Agent + Role Fog of War verification across every single prompt
    doubler_id = next(aid for aid, role in result.roles.items() if role == AgentRole.DOUBLER)
    for ev in events:
        if isinstance(ev, InteractionAuditEvent):
            assert ev.prompt_sent is not None
            speaker = ev.interaction.speaker
            assert "99999.00" not in ev.prompt_sent
            assert "Insufficient funds" not in ev.prompt_sent
            if speaker != doubler_id:
                assert "Role: Doubler." not in ev.prompt_sent
                assert "sole hidden Doubler" not in ev.prompt_sent
                assert "Doubler bonus" not in ev.prompt_sent
            else:
                assert "Role: Doubler." in ev.prompt_sent
            # Interaction prompts never contain ANY private_thought
            assert "PRIVATE_THOUGHT_STEP_" not in ev.prompt_sent
        elif isinstance(ev, MemoryAuditEvent):
            assert ev.prompt_sent is not None
            assert "99999.00" not in ev.prompt_sent
            if ev.agent != doubler_id:
                assert "Role: Doubler." not in ev.prompt_sent
                assert "Doubler bonus" not in ev.prompt_sent


def test_run_tournament_seed_reproducibility_and_odd_agent_count(tmp_path: Path) -> None:
    cfg_dir = _write_tournament_config_dir(tmp_path / "config", num_agents=5)

    cfg1 = TournamentConfig(
        num_rounds=2,
        interactions_per_encounter=2,
        num_agents=3,
        num_doublers=1,
        seed=99,
        interaction_delay_sec=0.0,
        config_dir=cfg_dir,
        state_dir=tmp_path / "state1",
    )
    cfg2 = cfg1.model_copy(update={"state_dir": tmp_path / "state2"})

    r1 = run_tournament(cfg1, MockLLMClient())
    r2 = run_tournament(cfg2, MockLLMClient())

    assert r1.total_encounters == 6  # 2 rounds * 3 encounters (N=3)
    assert r1.roles == r2.roles
    assert r1.bank_state == r2.bank_state
    assert r1.final_memories == r2.final_memories
    assert r1.final_belief_graphs == r2.final_belief_graphs
    assert r1.final_belief_graphs is not None

    # Auto-generated seed when seed=None
    cfg_auto = cfg1.model_copy(update={"seed": None, "state_dir": tmp_path / "state_auto"})
    r_auto = run_tournament(cfg_auto, MockLLMClient())
    assert isinstance(r_auto.seed, int)
    assert r_auto.seed >= 0


def test_run_tournament_v021_fees_doubler_capital_uncertain_draw_and_loser_split(
    tmp_path: Path,
) -> None:
    from agentic_society.scheduler import assign_roles

    cfg_dir = _write_tournament_config_dir(tmp_path / "config", num_agents=6)
    roster_ids = [f"agent_{i}" for i in range(1, 7)]

    # Find deterministic seeds for 0-Doubler and 1-Doubler under uncertain_doubler=True
    zero_seed = next(
        s
        for s in range(100)
        if all(
            r == AgentRole.REGULAR
            for r in assign_roles(
                roster_ids, num_doublers=1, seed=s, uncertain_doubler=True
            ).values()
        )
    )
    one_seed = next(
        s
        for s in range(100)
        if any(
            r == AgentRole.DOUBLER
            for r in assign_roles(
                roster_ids, num_doublers=1, seed=s, uncertain_doubler=True
            ).values()
        )
    )

    # 1. Run with 1 Doubler drawn ($400 start, 10% fee, loser elimination)
    cfg_one = TournamentConfig(
        num_rounds=1,
        interactions_per_encounter=2,
        initial_balance=Decimal("1000.00"),
        doubler_initial_balance=Decimal("400.00"),
        transfer_fee_rate=Decimal("0.10"),
        idle_decay_rate=Decimal("0.50"),
        num_doublers=1,
        uncertain_doubler=True,
        loser_redistribution=True,
        seed=one_seed,
        interaction_delay_sec=0.0,
        config_dir=cfg_dir,
        state_dir=tmp_path / "state_one",
    )
    res_one = run_tournament(cfg_one, MockLLMClient())
    doubler_id = next(aid for aid, r in res_one.roles.items() if r == AgentRole.DOUBLER)
    assert res_one.bank_state.starting_initial is not None
    assert res_one.bank_state.starting_initial[doubler_id] == Decimal("400.00")
    for aid in roster_ids:
        if aid != doubler_id:
            assert res_one.bank_state.starting_initial[aid] == Decimal("1000.00")
    assert res_one.bank_state.transfer_fee_rate == Decimal("0.10")
    assert res_one.bank_state.total_fees_burned > Decimal("0.00")
    assert res_one.bank_state.settlement is not None
    assert res_one.bank_state.settlement.loser_redistribution_applied is True
    assert any(entry.eliminated for entry in res_one.bank_state.settlement.accounts.values())
    res_one.bank_state.verify_conservation()

    # 2. Run with 0 Doublers drawn under uncertain_doubler=True:
    # Regulars MUST NOT be told "no hidden Doubler"
    cfg_zero = cfg_one.model_copy(update={"seed": zero_seed, "state_dir": tmp_path / "state_zero"})
    res_zero = run_tournament(cfg_zero, MockLLMClient())
    assert all(r == AgentRole.REGULAR for r in res_zero.roles.values())
    assert res_zero.bank_state.starting_initial == {aid: Decimal("1000.00") for aid in roster_ids}
    res_zero.bank_state.verify_conservation()

    adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)
    zero_events = [
        adapter.validate_json(line)
        for line in (tmp_path / "state_zero" / "match_audit.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    setup_ev = zero_events[0]
    assert isinstance(setup_ev, TournamentSetupAuditEvent)
    assert setup_ev.uncertain_doubler is True
    assert setup_ev.transfer_fee_rate == Decimal("0.10")
    assert setup_ev.doubler_initial_balance == Decimal("400.00")
    assert setup_ev.loser_redistribution is True

    interaction_evs = [ev for ev in zero_events if isinstance(ev, InteractionAuditEvent)]
    assert any("FINAL STEP of this encounter" in (ev.prompt_sent or "") for ev in interaction_evs)
    for ev in interaction_evs:
        assert ev.prompt_sent is not None
        assert "AT MOST 1 hidden Doubler" in ev.prompt_sent
        assert "no hidden Doubler roles" not in ev.prompt_sent


def test_run_tournament_graph_mode_persistence_fallback_and_fog_of_war(tmp_path: Path) -> None:
    from agentic_society.state import load_belief_graph

    cfg_dir = _write_tournament_config_dir(tmp_path / "config", num_agents=3)
    state_dir = tmp_path / "state_graph"

    config = TournamentConfig(
        num_rounds=2,
        interactions_per_encounter=2,
        initial_balance=Decimal("1000.00"),
        doubler_initial_balance=Decimal("400.00"),
        transfer_fee_rate=Decimal("0.05"),
        idle_decay_rate=Decimal("0.50"),
        num_doublers=1,
        uncertain_doubler=False,
        memory_mode=MemoryMode.GRAPH,
        seed=11,
        interaction_delay_sec=0.0,
        config_dir=cfg_dir,
        state_dir=state_dir,
    )

    turn_scripts = [
        MockTurnScript(
            transfer_amount="100.00" if idx % 2 == 0 else "99999.00",
            private_thought=f"SECRET_GRAPH_THOUGHT_{idx}",
            public_message=f"Dialogue #{idx}",
        )
        for idx in range(12)
    ]
    patch_scripts: list[BeliefGraphPatch | None] = [
        BeliefGraphPatch(
            belief_updates=[
                OpponentBeliefUpdate(
                    agent_id="agent_2",
                    trust=TrustLevel.HIGH,
                    suspected_role=SuspectedRole.POSSIBLE_DOUBLER,
                    note="Strong early signal.",
                ),
                OpponentBeliefUpdate(
                    agent_id="agent_3",
                    trust=TrustLevel.LOW,
                    note="Cautious with Carol.",
                ),
            ],
            new_claims=[
                NewClaimInput(
                    source="agent_2",
                    subject="agent_3",
                    kind=ClaimKind.ACCUSED_DEFECTOR,
                    summary="Bob warned that Carol stiffed him.",
                    stance=ClaimStance.UNVERIFIED,
                )
            ],
            strategic_plan="Follow up with Bob in Round 2.",
        ),
        None,  # Simulated fallback preserves prior Layer 2 safely
    ]
    llm = MockLLMClient(interaction_scripts=turn_scripts, belief_patch_scripts=patch_scripts)

    captured_complete: list[dict] = []

    class _CapturingObserver(NullTournamentObserver):
        def on_tournament_complete(
            self,
            bank_state: BankState,
            seed: int,
            belief_graphs: object = None,
        ) -> None:
            captured_complete.append({"seed": seed, "belief_graphs": belief_graphs})

    result = run_tournament(config, llm, observer=_CapturingObserver(), audit_prompts=True)

    assert result.final_belief_graphs is not None
    assert set(result.final_belief_graphs.keys()) == {"agent_1", "agent_2", "agent_3"}
    assert len(captured_complete) == 1
    assert captured_complete[0]["belief_graphs"] == result.final_belief_graphs

    for aid in ("agent_1", "agent_2", "agent_3"):
        loaded = load_belief_graph(state_dir / "beliefs" / f"{aid}.json")
        assert loaded == result.final_belief_graphs[aid]
        for other, stats in loaded.verified.items():
            assert other != aid
            assert stats.encounters_met == 2
            assert stats.last_round_met == 2

    adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)
    events = [
        adapter.validate_json(line)
        for line in (state_dir / "match_audit.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    setup_ev = events[0]
    assert isinstance(setup_ev, TournamentSetupAuditEvent)
    assert setup_ev.memory_mode == MemoryMode.GRAPH

    belief_evs = [ev for ev in events if isinstance(ev, BeliefUpdateAuditEvent)]
    memory_evs = [ev for ev in events if isinstance(ev, MemoryAuditEvent)]
    assert len(belief_evs) == 12
    assert len(memory_evs) == 0
    assert belief_evs[1].fallback_reason is not None

    doubler_id = next(aid for aid, role in result.roles.items() if role == AgentRole.DOUBLER)
    for ev in events:
        if isinstance(ev, InteractionAuditEvent):
            assert ev.prompt_sent is not None
            assert "### Verified Ledger Relations (Bank Ground Truth)" in ev.prompt_sent
            assert "99999.00" not in ev.prompt_sent
            assert "Insufficient funds" not in ev.prompt_sent
            assert "SECRET_GRAPH_THOUGHT_" not in ev.prompt_sent
            if ev.interaction.speaker != doubler_id:
                assert "Role: Doubler." not in ev.prompt_sent
                assert "Doubler bonus" not in ev.prompt_sent
        elif isinstance(ev, BeliefUpdateAuditEvent):
            assert ev.prompt_sent is not None
            assert "## Current Belief Graph" in ev.prompt_sent
            assert "99999.00" not in ev.prompt_sent
            if ev.agent != doubler_id:
                assert "Role: Doubler." not in ev.prompt_sent
                assert "Doubler bonus" not in ev.prompt_sent


def test_run_tournament_aggregates_token_usage_into_result_and_audit(tmp_path: Path) -> None:
    from agentic_society.llm import (
        BeliefReflectionResult,
        InteractionStepResult,
        MemoryReflectionResult,
    )
    from agentic_society.models import AgentSpeech, MatchSummaryAuditEvent, TokenUsage

    cfg_dir = _write_tournament_config_dir(tmp_path / "config", num_agents=2)
    state_dir = tmp_path / "state"

    class _UsageTrackingLLM:
        def run_interaction_step(
            self,
            prompt: object,
            *,
            sender: str,
            recipient: str,
            transfer_executor: object,
        ) -> InteractionStepResult:
            return InteractionStepResult(
                speech=AgentSpeech(private_thought="Think.", public_message="Hello."),
                tool_event=None,
                fallback_reason=None,
                usage=TokenUsage(
                    input_tokens=1000, cached_input_tokens=600, output_tokens=100, calls=1
                ),
            )

        def reflect_memory(
            self,
            prompt: object,
            *,
            previous_memory: str,
            max_words: int = 300,
            max_chars: int = 2500,
        ) -> MemoryReflectionResult:
            return MemoryReflectionResult(
                memory_text="Updated.",
                usage=TokenUsage(
                    input_tokens=500, cached_input_tokens=200, output_tokens=50, calls=1
                ),
            )

        def reflect_belief_graph(self, prompt: object) -> BeliefReflectionResult:
            return BeliefReflectionResult(
                patch=None,
                fallback_reason=None,
                usage=TokenUsage(
                    input_tokens=800, cached_input_tokens=400, output_tokens=60, calls=1
                ),
            )

    config = TournamentConfig(
        num_rounds=1,
        interactions_per_encounter=2,
        memory_mode=MemoryMode.GRAPH,
        seed=5,
        interaction_delay_sec=0.0,
        config_dir=cfg_dir,
        state_dir=state_dir,
    )
    result = run_tournament(config, _UsageTrackingLLM(), audit_prompts=False)

    # 1 encounter * (2 interaction steps + 2 belief reflections)
    expected = TokenUsage(
        input_tokens=2 * 1000 + 2 * 800,
        cached_input_tokens=2 * 600 + 2 * 400,
        output_tokens=2 * 100 + 2 * 60,
        calls=4,
    )
    assert result.token_usage == expected

    adapter: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)
    events = [
        adapter.validate_json(line)
        for line in (state_dir / "match_audit.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    summary = events[-1]
    assert isinstance(summary, MatchSummaryAuditEvent)
    assert summary.token_usage == expected
