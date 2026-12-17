"""TDD tests for DBTournamentObserver and execute_arena_tournament persistence."""

from decimal import Decimal
from pathlib import Path

from agentic_society.arena.auth import AuthService
from agentic_society.arena.config import ArenaConfig
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.runner import execute_arena_tournament
from agentic_society.arena.service import ArenaService
from agentic_society.llm import MockLLMClient
from agentic_society.models import AgentBeliefGraph


def _setup_seeded_arena(
    tmp_path: Path,
    *,
    agents_per_tournament: int = 4,
    num_rounds: int = 1,
    interactions_per_encounter: int = 2,
) -> tuple[ArenaDatabase, ArenaConfig, AuthService, ArenaService]:
    config_dir = tmp_path / "config"
    agents_dir = config_dir / "agents"
    agents_dir.mkdir(parents=True)
    (config_dir / "goal.md").write_text("Maximize your final balance.", encoding="utf-8")

    roster_items = []
    for idx, name in enumerate(["Alice", "Bob", "Carol", "Dave", "Eve", "Frank"], start=1):
        rel = f"agents/agent_{idx}.md"
        (config_dir / rel).write_text(f"Strategy for {name}.", encoding="utf-8")
        roster_items.append(
            f'  {{ "id": "agent_{idx}", "short_name": "{name}", "prompt_file": "{rel}" }}'
        )
    (config_dir / "roster.json").write_text(
        "[\n" + ",\n".join(roster_items) + "\n]\n",
        encoding="utf-8",
    )

    cfg = ArenaConfig(
        base_dir=tmp_path,
        config_dir=config_dir,
        db_path=tmp_path / "state" / "arena.db",
        scoring_mode="mock",
        agents_per_tournament=agents_per_tournament,
        num_rounds=num_rounds,
        interactions_per_encounter=interactions_per_encounter,
        interaction_delay_sec=0.0,
    )
    db = ArenaDatabase(cfg.db_path)
    db.initialize()
    db.seed_house_agents(config_dir)
    return db, cfg, AuthService(db), ArenaService(db, cfg)


class _SpendingCapFailingLLM:
    def run_interaction_step(self, *args, **kwargs):
        raise RuntimeError(
            "Error code: 429 - Your project is temporarily rate-limited to prevent "
            "exceeding its monthly spending cap"
        )

    def reflect_memory(self, *args, **kwargs):
        raise AssertionError("Should not reach reflection")

    def reflect_belief_graph(self, *args, **kwargs):
        raise AssertionError("Should not reach belief reflection")


def test_execute_arena_tournament_persists_encounters_steps_beliefs_and_leaderboard(
    tmp_path: Path,
) -> None:
    db, cfg, _, service = _setup_seeded_arena(
        tmp_path,
        agents_per_tournament=4,
        num_rounds=1,
        interactions_per_encounter=2,
    )

    outcome = execute_arena_tournament(
        db,
        cfg,
        llm_client=MockLLMClient(),
        seed=42,
    )
    assert outcome.status == "completed", outcome.error_message
    assert outcome.is_spending_cap is False
    assert outcome.error_message is None

    # Temp runtime dir is cleaned up
    run_dir = cfg.db_path.parent / "runs" / outcome.tournament_id
    assert not run_dir.exists()

    with db.read_connection() as conn:
        t_row = conn.execute(
            "SELECT * FROM tournaments WHERE id = ?", (outcome.tournament_id,)
        ).fetchone()
        p_rows = conn.execute(
            "SELECT * FROM tournament_participants WHERE tournament_id = ? ORDER BY final_rank",
            (outcome.tournament_id,),
        ).fetchall()
        enc_rows = conn.execute(
            "SELECT * FROM tournament_encounters WHERE tournament_id = ?",
            (outcome.tournament_id,),
        ).fetchall()
        step_rows = conn.execute(
            "SELECT * FROM tournament_steps WHERE tournament_id = ?",
            (outcome.tournament_id,),
        ).fetchall()
        belief_rows = conn.execute(
            "SELECT * FROM tournament_belief_snapshots WHERE tournament_id = ?",
            (outcome.tournament_id,),
        ).fetchall()

    assert t_row is not None
    assert t_row["status"] == "completed"
    assert t_row["seed"] == 42
    assert t_row["completed_at"] is not None

    # 4 agents -> 6 encounters/round * 1 round = 6 encounters, 12 steps, 12 belief snapshots
    assert len(p_rows) == 4
    assert [int(r["final_rank"]) for r in p_rows] == [1, 2, 3, 4]
    assert all(Decimal(r["final_balance"]) >= Decimal("0.00") for r in p_rows)
    assert len(enc_rows) == 6
    assert all(r["completed_at"] is not None for r in enc_rows)
    assert len(step_rows) == 12
    assert len(belief_rows) == 12

    # Belief snapshot JSON round-trips cleanly to AgentBeliefGraph
    parsed_graph = AgentBeliefGraph.model_validate_json(belief_rows[0]["belief_graph_json"])
    assert parsed_graph.agent_id == belief_rows[0]["agent_id"]

    # Leaderboard immediately reflects the 4 participating agents
    lb = service.get_leaderboard(limit=10)
    assert len(lb.entries) == 4


def test_execute_arena_tournament_isolates_spending_cap_failure_from_leaderboard(
    tmp_path: Path,
) -> None:
    db, cfg, _, service = _setup_seeded_arena(tmp_path, agents_per_tournament=4)

    outcome = execute_arena_tournament(
        db,
        cfg,
        llm_client=_SpendingCapFailingLLM(),  # type: ignore[arg-type]
        seed=99,
    )
    assert outcome.status == "failed"
    assert outcome.is_spending_cap is True
    assert "spending cap" in (outcome.error_message or "").lower()

    # Temp runtime dir cleaned up even on failure
    assert not (cfg.db_path.parent / "runs" / outcome.tournament_id).exists()

    with db.read_connection() as conn:
        t_row = conn.execute(
            "SELECT status, error_message, completed_at FROM tournaments WHERE id = ?",
            (outcome.tournament_id,),
        ).fetchone()
    assert t_row["status"] == "failed"
    assert t_row["completed_at"] is not None
    assert "spending cap" in t_row["error_message"].lower()

    # Failed tournament MUST NOT pollute leaderboard
    assert service.get_leaderboard().entries == []


def test_arena_runner_uses_provider_factory_and_handles_openai_spending_cap(
    tmp_path: Path,
) -> None:
    import json

    from agentic_society.arena.runner import _build_llm_client
    from agentic_society.llm import LLMAPIError, OpenAICompatibleLLMClient
    from agentic_society.models import LLMProvider

    db, base_cfg, _, service = _setup_seeded_arena(tmp_path, agents_per_tournament=4)
    oai_cfg = ArenaConfig(
        base_dir=base_cfg.base_dir,
        config_dir=base_cfg.config_dir,
        db_path=base_cfg.db_path,
        scoring_mode="live",
        llm_provider=LLMProvider.OPENAI_COMPATIBLE,
        llm_model="mistral-small-latest",
        llm_base_url="https://api.mistral.ai/v1",
        llm_api_key="mistral-secret",
        agents_per_tournament=4,
        num_rounds=1,
        interactions_per_encounter=2,
        interaction_delay_sec=0.0,
    )

    built = _build_llm_client(oai_cfg)
    assert isinstance(built, OpenAICompatibleLLMClient)
    built.close()

    info = service.get_arena_info()
    assert info.llm_provider == LLMProvider.GEMINI.value
    assert info.llm_model == base_cfg.llm_model

    class _OpenAISpendingCapLLM:
        def run_interaction_step(self, *args, **kwargs):
            raise LLMAPIError(
                "OpenAI-compatible API error (429): insufficient_quota",
                status_code=429,
                body='{"error":{"code":"insufficient_quota"}}',
            )

        def reflect_memory(self, *args, **kwargs):
            raise AssertionError("Should not reach reflection")

        def reflect_belief_graph(self, *args, **kwargs):
            raise AssertionError("Should not reach reflection")

    outcome = execute_arena_tournament(
        db,
        oai_cfg,
        llm_client=_OpenAISpendingCapLLM(),  # type: ignore[arg-type]
        seed=12,
    )
    assert outcome.status == "failed"
    assert outcome.is_spending_cap is True

    with db.read_connection() as conn:
        t_row = conn.execute(
            "SELECT config_json FROM tournaments WHERE id = ?",
            (outcome.tournament_id,),
        ).fetchone()
    snapshot = json.loads(t_row["config_json"])
    assert snapshot["llm_provider"] == "openai_compatible"
    assert snapshot["llm_model"] == "mistral-small-latest"


def test_arena_runner_emits_structured_lifecycle_and_token_logs(tmp_path: Path, caplog) -> None:
    import logging

    from agentic_society.llm import (
        BeliefReflectionResult,
        InteractionStepResult,
        MemoryReflectionResult,
    )
    from agentic_society.models import AgentSpeech, TokenUsage

    db, cfg, _, _ = _setup_seeded_arena(
        tmp_path,
        agents_per_tournament=4,
        num_rounds=1,
        interactions_per_encounter=2,
    )

    class _TokenLLM:
        def run_interaction_step(self, *args, **kwargs) -> InteractionStepResult:
            return InteractionStepResult(
                speech=AgentSpeech(private_thought="Think.", public_message="Deal."),
                usage=TokenUsage(
                    input_tokens=1000, cached_input_tokens=500, output_tokens=100, calls=1
                ),
            )

        def reflect_memory(self, *args, **kwargs) -> MemoryReflectionResult:
            return MemoryReflectionResult(memory_text="Memo.")

        def reflect_belief_graph(self, *args, **kwargs) -> BeliefReflectionResult:
            return BeliefReflectionResult(
                patch=None,
                usage=TokenUsage(
                    input_tokens=500, cached_input_tokens=250, output_tokens=50, calls=1
                ),
            )

    with caplog.at_level(logging.INFO, logger="agentic_society.arena"):
        outcome = execute_arena_tournament(
            db,
            cfg,
            llm_client=_TokenLLM(),  # type: ignore[arg-type]
            seed=7,
        )

    assert outcome.status == "completed"
    assert outcome.duration_sec is not None and outcome.duration_sec >= 0.0
    assert outcome.winner_name is not None
    assert outcome.token_usage is not None
    assert outcome.token_usage.calls == 24
    assert outcome.token_usage.cached_input_tokens == 9000

    messages = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "event=tournament_start" in messages
    assert "event=tournament_complete" in messages
    assert "input_tokens=18000" in messages
    assert "cached_tokens=9000" in messages
    assert "cache_hit_pct=50.0%" in messages
