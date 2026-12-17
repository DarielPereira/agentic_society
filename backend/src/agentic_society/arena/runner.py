"""Bridge connecting headless engine.run_tournament to persistent SQLite Arena tables."""

import json
import logging
import random
import shutil
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from agentic_society.arena.config import ArenaConfig
from agentic_society.arena.db import ArenaDatabase, utc_now_iso
from agentic_society.arena.matchmaking import (
    CandidateAgent,
    ParticipantSelector,
    build_participant_selector,
    load_active_candidates,
)
from agentic_society.engine import TournamentPrompts, run_tournament
from agentic_society.llm import (
    LLMClient,
    create_llm_client,
    is_spending_cap_error,
)
from agentic_society.models import (
    CENT,
    ZERO,
    AgentBeliefGraph,
    AgentId,
    AgentProfile,
    AgentRole,
    BankState,
    MemoryMode,
    TokenUsage,
    TournamentConfig,
    TurnInteraction,
)
from agentic_society.scheduler import ScheduledEncounter
from agentic_society.ui import rank_tournament_standings


def _fmt_money(value: Decimal) -> str:
    return f"{value.quantize(CENT, rounding=ROUND_HALF_UP):.2f}"


_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class TournamentRunOutcome:
    """Result of a single executed arena tournament run."""

    tournament_id: str
    status: Literal["completed", "failed"]
    seed: int | None
    error_message: str | None = None
    is_spending_cap: bool = False
    duration_sec: float | None = None
    winner_name: str | None = None
    token_usage: TokenUsage | None = None


class DBTournamentObserver:
    """TournamentObserver persisting encounters, steps, beliefs, and settlement to SQLite."""

    def __init__(self, db: ArenaDatabase, tournament_id: str) -> None:
        self._db = db
        self._tournament_id = tournament_id

    def on_tournament_start(
        self,
        config: TournamentConfig,
        bank_state: BankState,
        seed: int,
        encounters_per_round: int,
    ) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE tournaments SET seed = ? WHERE id = ?",
                (seed, self._tournament_id),
            )
            for agent_id, account in bank_state.accounts.items():
                role = bank_state.roles.get(agent_id, AgentRole.REGULAR).value
                conn.execute(
                    """
                    UPDATE tournament_participants
                    SET role = ?, initial_balance = ?
                    WHERE tournament_id = ? AND agent_id = ?
                    """,
                    (role, _fmt_money(account.initial), self._tournament_id, agent_id),
                )

    def on_encounter_start(
        self,
        encounter: ScheduledEncounter,
        encounters_per_round: int,
        agent_names: Mapping[str, str],
    ) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tournament_encounters (
                    tournament_id, round_num, encounter_num,
                    opener_agent_id, responder_agent_id, started_at, completed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    self._tournament_id,
                    encounter.round_num,
                    encounter.encounter_num,
                    encounter.opener,
                    encounter.responder,
                    utc_now_iso(),
                ),
            )

    def on_interaction(
        self,
        interaction: TurnInteraction,
        counterparty: AgentId,
        fallback_reason: str | None,
        agent_names: Mapping[str, str],
    ) -> None:
        ev = interaction.tool_event
        transfer_status = "none"
        transfer_amount: str | None = None
        fee_amount: str | None = None
        minted_bonus: str | None = None
        credited_amount: str | None = None
        rejection_reason: str | None = None

        if ev is not None:
            if ev.status == "succeeded":
                transfer_status = "succeeded"
                amt = Decimal(ev.amount)
                fee = Decimal(ev.fee_amount) if ev.fee_amount is not None else ZERO
                bonus = Decimal(ev.minted_bonus) if ev.minted_bonus is not None else ZERO
                credited = amt - fee + bonus
                transfer_amount = _fmt_money(amt)
                fee_amount = _fmt_money(fee)
                minted_bonus = _fmt_money(bonus)
                credited_amount = _fmt_money(credited)
            else:
                transfer_status = "rejected"
                transfer_amount = ev.amount
                rejection_reason = ev.reason

        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tournament_steps (
                    tournament_id, round_num, encounter_num, step,
                    speaker_agent_id, counterparty_agent_id,
                    private_thought, public_message,
                    transfer_status, transfer_amount, fee_amount,
                    minted_bonus, credited_amount, rejection_reason,
                    fallback_reason, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self._tournament_id,
                    interaction.turn,
                    interaction.encounter,
                    interaction.step,
                    interaction.speaker,
                    counterparty,
                    interaction.private_thought,
                    interaction.public_message,
                    transfer_status,
                    transfer_amount,
                    fee_amount,
                    minted_bonus,
                    credited_amount,
                    rejection_reason,
                    fallback_reason,
                    utc_now_iso(),
                ),
            )

    def on_belief_graph_updated(
        self,
        round_num: int,
        encounter_num: int,
        agent: AgentId,
        belief_graph: AgentBeliefGraph,
        truncated: bool,
        fallback_reason: str | None,
    ) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tournament_belief_snapshots (
                    tournament_id, round_num, encounter_num, agent_id,
                    belief_graph_json, truncated, fallback_reason, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self._tournament_id,
                    round_num,
                    encounter_num,
                    agent,
                    belief_graph.model_dump_json(),
                    1 if truncated else 0,
                    fallback_reason,
                    utc_now_iso(),
                ),
            )

    def on_memory_updated(
        self,
        round_num: int,
        encounter_num: int,
        agent: AgentId,
        memory_text: str,
        truncated: bool,
        fallback_reason: str | None,
        agent_names: Mapping[str, str],
    ) -> None:
        return None

    def on_encounter_complete(
        self,
        encounter: ScheduledEncounter,
        agent_names: Mapping[str, str],
    ) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                UPDATE tournament_encounters
                SET completed_at = ?
                WHERE tournament_id = ? AND round_num = ? AND encounter_num = ?
                """,
                (
                    utc_now_iso(),
                    self._tournament_id,
                    encounter.round_num,
                    encounter.encounter_num,
                ),
            )

    def on_round_complete(self, round_num: int, num_rounds: int) -> None:
        return None

    def on_tournament_complete(
        self,
        bank_state: BankState,
        seed: int,
        belief_graphs: Mapping[AgentId, AgentBeliefGraph] | None = None,
        token_usage: TokenUsage | None = None,
    ) -> None:
        ordered_ids = rank_tournament_standings(bank_state)
        settlement_accounts = (
            bank_state.settlement.accounts if bank_state.settlement is not None else {}
        )
        doubler_ids = [aid for aid, role in bank_state.roles.items() if role == AgentRole.DOUBLER]
        doubler_agent_id = doubler_ids[0] if doubler_ids else None
        completed_at = utc_now_iso()

        with self._db.transaction() as conn:
            for rank_idx, agent_id in enumerate(ordered_ids, start=1):
                account = bank_state.accounts[agent_id]
                agent_settlement = settlement_accounts.get(agent_id)
                decayed = agent_settlement.decayed_amount if agent_settlement is not None else ZERO
                eliminated = agent_settlement.eliminated if agent_settlement is not None else False
                conn.execute(
                    """
                    UPDATE tournament_participants
                    SET final_balance = ?,
                        final_rank = ?,
                        eliminated = ?,
                        idle_decay_amount = ?
                    WHERE tournament_id = ? AND agent_id = ?
                    """,
                    (
                        _fmt_money(account.total),
                        rank_idx,
                        1 if eliminated else 0,
                        _fmt_money(decayed),
                        self._tournament_id,
                        agent_id,
                    ),
                )
            conn.execute(
                """
                UPDATE tournaments
                SET status = 'completed',
                    seed = ?,
                    doubler_agent_id = ?,
                    completed_at = ?
                WHERE id = ?
                """,
                (seed, doubler_agent_id, completed_at, self._tournament_id),
            )


def _create_running_tournament_rows(
    db: ArenaDatabase,
    *,
    tournament_id: str,
    config: ArenaConfig,
    participants: list[CandidateAgent],
    seed: int | None,
) -> None:
    started_at = utc_now_iso()
    config_snapshot = json.dumps(
        {
            "agents_per_tournament": len(participants),
            "num_rounds": config.num_rounds,
            "interactions_per_encounter": config.interactions_per_encounter,
            "initial_balance": _fmt_money(config.initial_balance),
            "doubler_initial_balance": _fmt_money(config.doubler_initial_balance),
            "num_doublers": config.num_doublers,
            "uncertain_doubler": config.uncertain_doubler,
            "transfer_fee_rate": _fmt_money(config.transfer_fee_rate),
            "idle_decay_rate": _fmt_money(config.idle_decay_rate),
            "loser_redistribution": config.loser_redistribution,
            "memory_mode": MemoryMode.GRAPH.value,
            "llm_provider": config.llm_provider.value,
            "llm_model": config.to_llm_config().model,
        },
        sort_keys=True,
    )
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO tournaments (
                id, mode, status, seed, doubler_agent_id, config_json,
                started_at, completed_at, error_message
            )
            VALUES (?, ?, 'running', ?, NULL, ?, ?, NULL, NULL)
            """,
            (tournament_id, config.scoring_mode, seed, config_snapshot, started_at),
        )
        for seat, candidate in enumerate(participants):
            conn.execute(
                """
                INSERT INTO tournament_participants (
                    tournament_id, seat_index, agent_id, agent_version_id,
                    version_number, role, initial_balance, final_balance,
                    final_rank, eliminated, idle_decay_amount
                )
                VALUES (?, ?, ?, ?, ?, 'regular', ?, NULL, NULL, 0, NULL)
                """,
                (
                    tournament_id,
                    seat,
                    candidate.id,
                    candidate.current_version_id,
                    candidate.version_number,
                    _fmt_money(config.initial_balance),
                ),
            )


def _mark_tournament_failed(
    db: ArenaDatabase,
    tournament_id: str,
    error_message: str,
) -> None:
    with db.transaction() as conn:
        conn.execute(
            """
            UPDATE tournaments
            SET status = 'failed',
                completed_at = ?,
                error_message = ?
            WHERE id = ?
            """,
            (utc_now_iso(), error_message[:1000], tournament_id),
        )


def _build_llm_client(config: ArenaConfig) -> LLMClient:
    return create_llm_client(config.to_llm_config(), mock=config.scoring_mode == "mock")


def execute_arena_tournament(
    db: ArenaDatabase,
    config: ArenaConfig,
    *,
    selector: ParticipantSelector | None = None,
    llm_client: LLMClient | None = None,
    seed: int | None = None,
    tournament_id: str | None = None,
    rng: random.Random | None = None,
    on_created: object | None = None,
) -> TournamentRunOutcome:
    """Select participants, run one tournament synchronously, and persist full state to SQLite."""
    active_selector = (
        selector
        if selector is not None
        else build_participant_selector(config.matchmaking_strategy)
    )
    candidates = load_active_candidates(db, scoring_mode=config.scoring_mode)
    participants = active_selector.select_participants(
        candidates,
        count=config.agents_per_tournament,
        rng=rng,
    )

    goal_path = config.config_dir / "goal.md"
    if not goal_path.is_file():
        raise FileNotFoundError(f"Required tournament goal file not found: {goal_path}")
    goal_text = goal_path.read_text(encoding="utf-8").strip()

    tid = tournament_id or f"trn_{uuid.uuid4().hex[:12]}"
    _create_running_tournament_rows(
        db,
        tournament_id=tid,
        config=config,
        participants=participants,
        seed=seed,
    )
    if callable(on_created):
        on_created(tid)

    prompts = TournamentPrompts(
        goal=goal_text,
        roster=[AgentProfile(id=c.id, short_name=c.name) for c in participants],
        strategies={c.id: c.strategy_prompt for c in participants},
    )
    temp_state_dir = config.db_path.parent / "runs" / tid
    delay = 0.0 if config.scoring_mode == "mock" else config.interaction_delay_sec
    resolved_llm = config.to_llm_config()
    tournament_cfg = TournamentConfig(
        num_rounds=config.num_rounds,
        interactions_per_encounter=config.interactions_per_encounter,
        initial_balance=config.initial_balance,
        doubler_initial_balance=config.doubler_initial_balance,
        transfer_fee_rate=config.transfer_fee_rate,
        idle_decay_rate=config.idle_decay_rate,
        num_doublers=config.num_doublers,
        uncertain_doubler=config.uncertain_doubler,
        loser_redistribution=config.loser_redistribution,
        memory_mode=MemoryMode.GRAPH,
        seed=seed,
        interaction_delay_sec=delay,
        llm_provider=resolved_llm.provider,
        gemini_model=resolved_llm.model,
        config_dir=config.config_dir,
        state_dir=temp_state_dir,
    )
    observer = DBTournamentObserver(db, tid)

    started_monotonic = time.monotonic()
    _LOGGER.info(
        "event=tournament_start tournament_id=%s mode=%s provider=%s model=%s agents=%d",
        tid,
        config.scoring_mode,
        resolved_llm.provider.value,
        resolved_llm.model,
        len(participants),
    )

    owned_client: LLMClient | None = None
    try:
        if llm_client is not None:
            client = llm_client
        else:
            owned_client = _build_llm_client(config)
            client = owned_client
        result = run_tournament(
            tournament_cfg,
            client,
            observer=observer,
            audit_prompts=False,
            prompts=prompts,
        )
        duration_sec = round(time.monotonic() - started_monotonic, 2)
        ordered = rank_tournament_standings(result.bank_state)
        winner_id = ordered[0] if ordered else None
        winner_name = (
            result.bank_state.agent_names.get(winner_id, winner_id)
            if winner_id is not None
            else None
        )
        usage = result.token_usage if result.token_usage.calls > 0 else None
        _LOGGER.info(
            "event=tournament_complete tournament_id=%s seed=%s duration_sec=%.2f "
            "winner=%s input_tokens=%d cached_tokens=%d cache_hit_pct=%.1f%% "
            "output_tokens=%d llm_calls=%d",
            tid,
            result.seed,
            duration_sec,
            winner_name or "unknown",
            usage.input_tokens if usage is not None else 0,
            usage.cached_input_tokens if usage is not None else 0,
            (usage.cache_hit_rate * 100.0) if usage is not None else 0.0,
            usage.output_tokens if usage is not None else 0,
            usage.calls if usage is not None else 0,
        )
        return TournamentRunOutcome(
            tournament_id=tid,
            status="completed",
            seed=result.seed,
            duration_sec=duration_sec,
            winner_name=winner_name,
            token_usage=usage,
        )
    except Exception as exc:
        duration_sec = round(time.monotonic() - started_monotonic, 2)
        err_msg = str(exc) or exc.__class__.__name__
        spending_cap = is_spending_cap_error(exc)
        _mark_tournament_failed(db, tid, err_msg)
        _LOGGER.error(
            "event=tournament_failed tournament_id=%s duration_sec=%.2f spending_cap=%s error=%s",
            tid,
            duration_sec,
            spending_cap,
            err_msg[:300],
        )
        return TournamentRunOutcome(
            tournament_id=tid,
            status="failed",
            seed=seed,
            error_message=err_msg,
            is_spending_cap=spending_cap,
            duration_sec=duration_sec,
        )
    finally:
        if owned_client is not None:
            close_fn = getattr(owned_client, "close", None)
            if callable(close_fn):
                close_fn()
        shutil.rmtree(temp_state_dir, ignore_errors=True)
