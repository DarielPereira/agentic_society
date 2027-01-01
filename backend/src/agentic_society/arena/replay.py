"""Server-side tournament feed, post-match reveal, and strict Fog-of-War POV replay service."""

import json
import sqlite3
from decimal import Decimal

from agentic_society.arena.auth import AuthUser
from agentic_society.arena.config import ArenaConfig
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from agentic_society.arena.models import (
    AgentBalanceSeries,
    AgentTier,
    BeliefSnapshotRecord,
    OmniscientEncounter,
    ParticipantRole,
    ReplayEncounter,
    ReplayStep,
    TournamentDetail,
    TournamentListItem,
    TournamentOmniscientReplay,
    TournamentParticipantSummary,
    TournamentPovReplay,
    TournamentStatus,
)
from agentic_society.models import CENT, ZERO, AgentBeliefGraph


def _is_pov_accessible(
    *,
    tier: AgentTier,
    owner_user_id: str | None,
    viewer: AuthUser | None,
) -> bool:
    if tier in ("free", "system"):
        return True
    if viewer is None:
        return False
    if viewer.is_developer:
        return True
    return owner_user_id is not None and viewer.id == owner_user_id


def _should_reveal_roles(status: TournamentStatus, viewer: AuthUser | None) -> bool:
    if status in ("running", "completed"):
        return True
    return viewer is not None and viewer.is_developer


class TournamentReplayService:
    """Queries persisted tournaments and projects strict server-side Fog-of-War POV replays."""

    def __init__(self, db: ArenaDatabase, config: ArenaConfig) -> None:
        self._db = db
        self._config = config

    def _load_participants(
        self,
        conn: sqlite3.Connection,
        tournament_id: str,
        *,
        tournament_status: TournamentStatus,
        viewer: AuthUser | None,
    ) -> tuple[list[TournamentParticipantSummary], dict[str, sqlite3.Row]]:
        rows = conn.execute(
            """
            SELECT
                tp.seat_index,
                tp.agent_id,
                a.name,
                a.icon_id,
                a.tier,
                a.owner_user_id,
                u.username AS owner_username,
                tp.version_number,
                tp.role,
                tp.initial_balance,
                tp.final_balance,
                tp.final_rank,
                tp.eliminated,
                tp.idle_decay_amount
            FROM tournament_participants tp
            JOIN agents a ON a.id = tp.agent_id
            LEFT JOIN users u ON u.id = a.owner_user_id
            WHERE tp.tournament_id = ?
            ORDER BY
                CASE WHEN tp.final_rank IS NULL THEN 1 ELSE 0 END ASC,
                tp.final_rank ASC,
                tp.seat_index ASC
            """,
            (tournament_id,),
        ).fetchall()

        reveal_roles = _should_reveal_roles(tournament_status, viewer)
        sent_by_agent: dict[str, Decimal] = {}
        received_by_agent: dict[str, Decimal] = {}
        pre_elim_by_agent: dict[str, str] = {}
        if reveal_roles:
            all_ids = {str(row["agent_id"]) for row in rows}
            sent_by_agent = {aid: ZERO for aid in all_ids}
            received_by_agent = {aid: ZERO for aid in all_ids}
            step_rows = conn.execute(
                """
                SELECT speaker_agent_id, counterparty_agent_id, transfer_amount, credited_amount
                FROM tournament_steps
                WHERE tournament_id = ? AND transfer_status = 'succeeded'
                """,
                (tournament_id,),
            ).fetchall()
            for step_row in step_rows:
                speaker_id = str(step_row["speaker_agent_id"])
                counterparty_id = str(step_row["counterparty_agent_id"])
                if speaker_id in sent_by_agent and step_row["transfer_amount"] is not None:
                    sent_by_agent[speaker_id] += Decimal(str(step_row["transfer_amount"]))
                if counterparty_id in received_by_agent and step_row["credited_amount"] is not None:
                    received_by_agent[counterparty_id] += Decimal(str(step_row["credited_amount"]))
            if tournament_status == "completed":
                for row in rows:
                    if not bool(row["eliminated"]):
                        continue
                    aid = str(row["agent_id"])
                    initial = Decimal(str(row["initial_balance"]))
                    decay = (
                        Decimal(str(row["idle_decay_amount"]))
                        if row["idle_decay_amount"] is not None
                        else ZERO
                    )
                    pre_elim = (
                        initial - sent_by_agent[aid] + received_by_agent[aid] - decay
                    ).quantize(CENT)
                    pre_elim_by_agent[aid] = f"{pre_elim:.2f}"

        summaries: list[TournamentParticipantSummary] = []
        raw_by_agent: dict[str, sqlite3.Row] = {}

        for row in rows:
            aid = str(row["agent_id"])
            raw_by_agent[aid] = row
            role: ParticipantRole | None = row["role"] if reveal_roles else None
            live_balance: str | None = None
            if tournament_status == "running" and reveal_roles:
                initial = Decimal(str(row["initial_balance"]))
                cur = (initial - sent_by_agent[aid] + received_by_agent[aid]).quantize(CENT)
                live_balance = f"{cur:.2f}"
            summaries.append(
                TournamentParticipantSummary(
                    seat_index=int(row["seat_index"]),
                    agent_id=aid,
                    name=row["name"],
                    icon_id=row["icon_id"],
                    tier=row["tier"],
                    owner_username=row["owner_username"],
                    version_number=int(row["version_number"]),
                    initial_balance=row["initial_balance"],
                    current_balance=live_balance,
                    final_balance=row["final_balance"],
                    pre_elimination_balance=pre_elim_by_agent.get(aid),
                    total_sent=(
                        f"{sent_by_agent[aid].quantize(CENT):.2f}" if reveal_roles else None
                    ),
                    total_received=(
                        f"{received_by_agent[aid].quantize(CENT):.2f}" if reveal_roles else None
                    ),
                    final_rank=int(row["final_rank"]) if row["final_rank"] is not None else None,
                    eliminated=bool(row["eliminated"]),
                    idle_decay_amount=row["idle_decay_amount"],
                    role=role,
                    pov_accessible=_is_pov_accessible(
                        tier=row["tier"],
                        owner_user_id=row["owner_user_id"],
                        viewer=viewer,
                    ),
                )
            )

        if tournament_status == "running" and reveal_roles:
            summaries.sort(
                key=lambda p: (
                    -Decimal(p.current_balance or p.initial_balance),
                    p.seat_index,
                )
            )

        return summaries, raw_by_agent

    def list_tournaments(
        self,
        *,
        viewer: AuthUser | None,
        limit: int = 30,
        status: TournamentStatus | None = None,
    ) -> list[TournamentListItem]:
        """List newest tournaments matching the active scoring mode."""
        clamped_limit = max(1, min(limit, 100))
        clauses = ["mode = ?"]
        params: list[object] = [self._config.scoring_mode]
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        params.append(clamped_limit)

        with self._db.read_connection() as conn:
            t_rows = conn.execute(
                f"""
                SELECT
                    id, mode, status, seed, doubler_agent_id, config_json,
                    started_at, completed_at
                FROM tournaments
                WHERE {" AND ".join(clauses)}
                ORDER BY started_at DESC, id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()

            items: list[TournamentListItem] = []
            for row in t_rows:
                t_status: TournamentStatus = row["status"]
                participants, _ = self._load_participants(
                    conn,
                    row["id"],
                    tournament_status=t_status,
                    viewer=viewer,
                )
                cfg_data = json.loads(row["config_json"]) if row["config_json"] else {}
                num_rounds = int(cfg_data.get("num_rounds", self._config.num_rounds))
                interactions = int(
                    cfg_data.get(
                        "interactions_per_encounter",
                        self._config.interactions_per_encounter,
                    )
                )
                n_agents = len(participants)
                total_encounters = num_rounds * (n_agents * (n_agents - 1) // 2)
                total_steps = total_encounters * interactions
                completed_encounters = int(
                    conn.execute(
                        """
                        SELECT COUNT(*)
                        FROM tournament_encounters
                        WHERE tournament_id = ? AND completed_at IS NOT NULL
                        """,
                        (row["id"],),
                    ).fetchone()[0]
                )
                completed_steps = int(
                    conn.execute(
                        """
                        SELECT COUNT(*)
                        FROM tournament_steps
                        WHERE tournament_id = ?
                        """,
                        (row["id"],),
                    ).fetchone()[0]
                )
                winner = next((p for p in participants if p.final_rank == 1), None)
                reveal = _should_reveal_roles(t_status, viewer)
                items.append(
                    TournamentListItem(
                        id=row["id"],
                        mode=row["mode"],
                        status=t_status,
                        seed=row["seed"],
                        started_at=row["started_at"],
                        completed_at=row["completed_at"],
                        total_encounters=total_encounters,
                        completed_encounters=completed_encounters,
                        total_steps=total_steps,
                        completed_steps=completed_steps,
                        doubler_agent_id=row["doubler_agent_id"] if reveal else None,
                        winner_agent_id=winner.agent_id if winner else None,
                        winner_name=winner.name if winner else None,
                        winner_balance=winner.final_balance if winner else None,
                        participants=participants,
                    )
                )
            return items

    def _build_tournament_detail(
        self,
        conn: sqlite3.Connection,
        tournament_id: str,
        *,
        viewer: AuthUser | None,
    ) -> tuple[TournamentDetail, dict[str, sqlite3.Row]]:
        row = conn.execute(
            """
            SELECT
                id, mode, status, seed, doubler_agent_id, config_json,
                started_at, completed_at, error_message
            FROM tournaments
            WHERE id = ?
            """,
            (tournament_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Tournament {tournament_id!r} not found.")

        t_status: TournamentStatus = row["status"]
        participants, raw_by_agent = self._load_participants(
            conn,
            tournament_id,
            tournament_status=t_status,
            viewer=viewer,
        )

        cfg_data = json.loads(row["config_json"]) if row["config_json"] else {}
        num_rounds = int(cfg_data.get("num_rounds", self._config.num_rounds))
        interactions = int(
            cfg_data.get("interactions_per_encounter", self._config.interactions_per_encounter)
        )
        n_agents = len(participants)
        total_encounters = num_rounds * (n_agents * (n_agents - 1) // 2)
        total_steps = total_encounters * interactions

        completed_encounters = int(
            conn.execute(
                """
                SELECT COUNT(*)
                FROM tournament_encounters
                WHERE tournament_id = ? AND completed_at IS NOT NULL
                """,
                (tournament_id,),
            ).fetchone()[0]
        )
        completed_steps = int(
            conn.execute(
                """
                SELECT COUNT(*)
                FROM tournament_steps
                WHERE tournament_id = ?
                """,
                (tournament_id,),
            ).fetchone()[0]
        )

        reveal = _should_reveal_roles(t_status, viewer)
        is_dev = viewer is not None and viewer.is_developer
        error_msg = row["error_message"] if is_dev else None
        balance_history = (
            self._build_balance_history(
                conn,
                tournament_id,
                participants=participants,
                tournament_status=t_status,
            )
            if reveal
            else []
        )

        detail = TournamentDetail(
            id=row["id"],
            mode=row["mode"],
            status=t_status,
            seed=row["seed"],
            started_at=row["started_at"],
            completed_at=row["completed_at"],
            num_rounds=num_rounds,
            interactions_per_encounter=interactions,
            total_encounters=total_encounters,
            completed_encounters=completed_encounters,
            total_steps=total_steps,
            completed_steps=completed_steps,
            doubler_agent_id=row["doubler_agent_id"] if reveal else None,
            error_message=error_msg,
            participants=participants,
            balance_history=balance_history,
        )
        return detail, raw_by_agent

    def _build_balance_history(
        self,
        conn: sqlite3.Connection,
        tournament_id: str,
        *,
        participants: list[TournamentParticipantSummary],
        tournament_status: TournamentStatus,
    ) -> list[AgentBalanceSeries]:
        """Compute each participant's balance after each of their chronological encounters."""
        running: dict[str, Decimal] = {}
        series: dict[str, list[str]] = {}
        for p in participants:
            start_bal = Decimal(p.initial_balance).quantize(CENT)
            running[p.agent_id] = start_bal
            series[p.agent_id] = [f"{start_bal:.2f}"]

        encounter_rows = conn.execute(
            """
            SELECT round_num, encounter_num, opener_agent_id, responder_agent_id
            FROM tournament_encounters
            WHERE tournament_id = ?
            ORDER BY round_num ASC, encounter_num ASC
            """,
            (tournament_id,),
        ).fetchall()

        step_rows = conn.execute(
            """
            SELECT
                round_num,
                encounter_num,
                speaker_agent_id,
                counterparty_agent_id,
                transfer_amount,
                credited_amount
            FROM tournament_steps
            WHERE tournament_id = ? AND transfer_status = 'succeeded'
            """,
            (tournament_id,),
        ).fetchall()

        net_deltas: dict[tuple[int, int, str], Decimal] = {}
        for step_row in step_rows:
            r_num = int(step_row["round_num"])
            e_num = int(step_row["encounter_num"])
            speaker_id = str(step_row["speaker_agent_id"])
            counterparty_id = str(step_row["counterparty_agent_id"])
            if step_row["transfer_amount"] is not None:
                key = (r_num, e_num, speaker_id)
                net_deltas[key] = net_deltas.get(key, ZERO) - Decimal(
                    str(step_row["transfer_amount"])
                )
            if step_row["credited_amount"] is not None:
                key = (r_num, e_num, counterparty_id)
                net_deltas[key] = net_deltas.get(key, ZERO) + Decimal(
                    str(step_row["credited_amount"])
                )

        for enc_row in encounter_rows:
            r_num = int(enc_row["round_num"])
            e_num = int(enc_row["encounter_num"])
            opener_id = str(enc_row["opener_agent_id"])
            responder_id = str(enc_row["responder_agent_id"])
            for aid in (opener_id, responder_id):
                if aid in running:
                    delta = net_deltas.get((r_num, e_num, aid), ZERO)
                    running[aid] = (running[aid] + delta).quantize(CENT)
                    series[aid].append(f"{running[aid]:.2f}")

        result: list[AgentBalanceSeries] = []
        for p in participants:
            points = series[p.agent_id]
            encounter_count = len(points) - 1
            if tournament_status == "completed" and p.final_balance is not None:
                decay = Decimal(p.idle_decay_amount) if p.idle_decay_amount is not None else ZERO
                post_decay = (running[p.agent_id] - decay).quantize(CENT)
                points.append(f"{post_decay:.2f}")
                points.append(f"{Decimal(p.final_balance).quantize(CENT):.2f}")
            result.append(
                AgentBalanceSeries(
                    agent_id=p.agent_id,
                    encounter_count=encounter_count,
                    balances=points,
                )
            )
        return result

    def get_tournament_detail(
        self,
        tournament_id: str,
        *,
        viewer: AuthUser | None,
    ) -> TournamentDetail:
        """Return public tournament details with visibility-gated roles and POV access flags."""
        with self._db.read_connection() as conn:
            detail, _ = self._build_tournament_detail(conn, tournament_id, viewer=viewer)
            return detail

    def _project_pov_step(
        self,
        row: sqlite3.Row,
        *,
        pov_agent_id: str,
        pov_role: ParticipantRole,
        names_by_id: dict[str, str],
    ) -> ReplayStep:
        speaker = row["speaker_agent_id"]
        counterparty = row["counterparty_agent_id"]

        if speaker == pov_agent_id:
            # Agent's own step: show own thought & transfer status, NEVER recipient bonus/credit
            return ReplayStep(
                step=int(row["step"]),
                speaker_agent_id=speaker,
                speaker_name=names_by_id.get(speaker, speaker),
                counterparty_agent_id=counterparty,
                counterparty_name=names_by_id.get(counterparty, counterparty),
                private_thought=row["private_thought"],
                public_message=row["public_message"],
                transfer_status=row["transfer_status"],
                transfer_amount=row["transfer_amount"],
                fee_amount=row["fee_amount"],
                minted_bonus=None,
                credited_amount=None,
                rejection_reason=row["rejection_reason"],
                fallback_reason=row["fallback_reason"],
                created_at=row["created_at"],
            )

        # Counterparty step: ALWAYS strip private_thought & fallback_reason; hide rejected attempts
        raw_status = row["transfer_status"]
        if raw_status == "succeeded":
            raw_bonus = row["minted_bonus"]
            visible_bonus = (
                raw_bonus
                if (pov_role == "doubler" and raw_bonus is not None and Decimal(raw_bonus) > ZERO)
                else None
            )
            return ReplayStep(
                step=int(row["step"]),
                speaker_agent_id=speaker,
                speaker_name=names_by_id.get(speaker, speaker),
                counterparty_agent_id=counterparty,
                counterparty_name=names_by_id.get(counterparty, counterparty),
                private_thought=None,
                public_message=row["public_message"],
                transfer_status="succeeded",
                transfer_amount=row["transfer_amount"],
                fee_amount=row["fee_amount"],
                minted_bonus=visible_bonus,
                credited_amount=row["credited_amount"],
                rejection_reason=None,
                fallback_reason=None,
                created_at=row["created_at"],
            )

        # Both 'none' and 'rejected' by counterparty project identically to 'none'
        return ReplayStep(
            step=int(row["step"]),
            speaker_agent_id=speaker,
            speaker_name=names_by_id.get(speaker, speaker),
            counterparty_agent_id=counterparty,
            counterparty_name=names_by_id.get(counterparty, counterparty),
            private_thought=None,
            public_message=row["public_message"],
            transfer_status="none",
            transfer_amount=None,
            fee_amount=None,
            minted_bonus=None,
            credited_amount=None,
            rejection_reason=None,
            fallback_reason=None,
            created_at=row["created_at"],
        )

    def get_agent_pov(
        self,
        tournament_id: str,
        agent_id: str,
        *,
        viewer: AuthUser | None,
    ) -> TournamentPovReplay:
        """Return strictly Fog-of-War-projected POV replay for one participating agent."""
        with self._db.read_connection() as conn:
            detail, raw_by_agent = self._build_tournament_detail(conn, tournament_id, viewer=viewer)
            participant_row = raw_by_agent.get(agent_id)
            if participant_row is None:
                raise NotFoundError(
                    f"Agent {agent_id!r} did not participate in tournament {tournament_id!r}."
                )

            if not _is_pov_accessible(
                tier=participant_row["tier"],
                owner_user_id=participant_row["owner_user_id"],
                viewer=viewer,
            ):
                raise PermissionDeniedError(
                    "POV logs for registered agents are only visible to their owner and developers."
                )

            is_dev = viewer is not None and viewer.is_developer
            if detail.status == "running" and not is_dev:
                raise ConflictError("POV logs become available once the tournament has finished.")

            names_by_id = {p.agent_id: p.name for p in detail.participants}
            pov_role: ParticipantRole = participant_row["role"]

            enc_rows = conn.execute(
                """
                SELECT
                    round_num, encounter_num, opener_agent_id, responder_agent_id,
                    started_at, completed_at
                FROM tournament_encounters
                WHERE tournament_id = ?
                  AND (opener_agent_id = ? OR responder_agent_id = ?)
                ORDER BY round_num ASC, encounter_num ASC
                """,
                (tournament_id, agent_id, agent_id),
            ).fetchall()

            belief_rows = conn.execute(
                """
                SELECT
                    round_num, encounter_num, agent_id, belief_graph_json,
                    truncated, fallback_reason, created_at
                FROM tournament_belief_snapshots
                WHERE tournament_id = ? AND agent_id = ?
                """,
                (tournament_id, agent_id),
            ).fetchall()
            belief_by_enc: dict[tuple[int, int], BeliefSnapshotRecord] = {
                (int(b["round_num"]), int(b["encounter_num"])): BeliefSnapshotRecord(
                    round_num=int(b["round_num"]),
                    encounter_num=int(b["encounter_num"]),
                    agent_id=b["agent_id"],
                    belief_graph=AgentBeliefGraph.model_validate_json(b["belief_graph_json"]),
                    truncated=bool(b["truncated"]),
                    fallback_reason=b["fallback_reason"],
                    created_at=b["created_at"],
                )
                for b in belief_rows
            }

            encounters: list[ReplayEncounter] = []
            for enc in enc_rows:
                r_num = int(enc["round_num"])
                e_num = int(enc["encounter_num"])
                step_rows = conn.execute(
                    """
                    SELECT *
                    FROM tournament_steps
                    WHERE tournament_id = ? AND round_num = ? AND encounter_num = ?
                    ORDER BY step ASC
                    """,
                    (tournament_id, r_num, e_num),
                ).fetchall()
                projected_steps = [
                    self._project_pov_step(
                        s_row,
                        pov_agent_id=agent_id,
                        pov_role=pov_role,
                        names_by_id=names_by_id,
                    )
                    for s_row in step_rows
                ]
                encounters.append(
                    ReplayEncounter(
                        round_num=r_num,
                        encounter_num=e_num,
                        opener_agent_id=enc["opener_agent_id"],
                        opener_name=names_by_id.get(enc["opener_agent_id"], enc["opener_agent_id"]),
                        responder_agent_id=enc["responder_agent_id"],
                        responder_name=names_by_id.get(
                            enc["responder_agent_id"], enc["responder_agent_id"]
                        ),
                        started_at=enc["started_at"],
                        completed_at=enc["completed_at"],
                        steps=projected_steps,
                        belief_snapshot=belief_by_enc.get((r_num, e_num)),
                    )
                )

            return TournamentPovReplay(
                tournament_id=tournament_id,
                status=detail.status,
                agent_id=agent_id,
                agent_name=participant_row["name"],
                agent_icon_id=participant_row["icon_id"],
                agent_tier=participant_row["tier"],
                version_number=int(participant_row["version_number"]),
                role=pov_role,
                initial_balance=participant_row["initial_balance"],
                final_balance=participant_row["final_balance"],
                final_rank=(
                    int(participant_row["final_rank"])
                    if participant_row["final_rank"] is not None
                    else None
                ),
                eliminated=bool(participant_row["eliminated"]),
                participants=[
                    p.model_copy(
                        update={
                            "total_sent": None,
                            "total_received": None,
                            "current_balance": None,
                        }
                    )
                    for p in detail.participants
                ],
                encounters=encounters,
            )

    def get_omniscient_replay(
        self,
        tournament_id: str,
        *,
        viewer: AuthUser | None,
    ) -> TournamentOmniscientReplay:
        """Return unredacted full tournament replay for authenticated developers only."""
        if viewer is None:
            raise AuthenticationError("Authentication required for omniscient replay.")
        if not viewer.is_developer:
            raise PermissionDeniedError("Omniscient replay is restricted to developers.")

        with self._db.read_connection() as conn:
            detail, _ = self._build_tournament_detail(conn, tournament_id, viewer=viewer)
            names_by_id = {p.agent_id: p.name for p in detail.participants}

            enc_rows = conn.execute(
                """
                SELECT
                    round_num, encounter_num, opener_agent_id, responder_agent_id,
                    started_at, completed_at
                FROM tournament_encounters
                WHERE tournament_id = ?
                ORDER BY round_num ASC, encounter_num ASC
                """,
                (tournament_id,),
            ).fetchall()

            all_beliefs = conn.execute(
                """
                SELECT
                    round_num, encounter_num, agent_id, belief_graph_json,
                    truncated, fallback_reason, created_at
                FROM tournament_belief_snapshots
                WHERE tournament_id = ?
                """,
                (tournament_id,),
            ).fetchall()
            beliefs_by_enc: dict[tuple[int, int], dict[str, BeliefSnapshotRecord]] = {}
            for b in all_beliefs:
                key = (int(b["round_num"]), int(b["encounter_num"]))
                beliefs_by_enc.setdefault(key, {})[b["agent_id"]] = BeliefSnapshotRecord(
                    round_num=key[0],
                    encounter_num=key[1],
                    agent_id=b["agent_id"],
                    belief_graph=AgentBeliefGraph.model_validate_json(b["belief_graph_json"]),
                    truncated=bool(b["truncated"]),
                    fallback_reason=b["fallback_reason"],
                    created_at=b["created_at"],
                )

            encounters: list[OmniscientEncounter] = []
            for enc in enc_rows:
                r_num = int(enc["round_num"])
                e_num = int(enc["encounter_num"])
                step_rows = conn.execute(
                    """
                    SELECT *
                    FROM tournament_steps
                    WHERE tournament_id = ? AND round_num = ? AND encounter_num = ?
                    ORDER BY step ASC
                    """,
                    (tournament_id, r_num, e_num),
                ).fetchall()
                steps = [
                    ReplayStep(
                        step=int(s["step"]),
                        speaker_agent_id=s["speaker_agent_id"],
                        speaker_name=names_by_id.get(s["speaker_agent_id"], s["speaker_agent_id"]),
                        counterparty_agent_id=s["counterparty_agent_id"],
                        counterparty_name=names_by_id.get(
                            s["counterparty_agent_id"], s["counterparty_agent_id"]
                        ),
                        private_thought=s["private_thought"],
                        public_message=s["public_message"],
                        transfer_status=s["transfer_status"],
                        transfer_amount=s["transfer_amount"],
                        fee_amount=s["fee_amount"],
                        minted_bonus=s["minted_bonus"],
                        credited_amount=s["credited_amount"],
                        rejection_reason=s["rejection_reason"],
                        fallback_reason=s["fallback_reason"],
                        created_at=s["created_at"],
                    )
                    for s in step_rows
                ]
                encounters.append(
                    OmniscientEncounter(
                        round_num=r_num,
                        encounter_num=e_num,
                        opener_agent_id=enc["opener_agent_id"],
                        opener_name=names_by_id.get(enc["opener_agent_id"], enc["opener_agent_id"]),
                        responder_agent_id=enc["responder_agent_id"],
                        responder_name=names_by_id.get(
                            enc["responder_agent_id"], enc["responder_agent_id"]
                        ),
                        started_at=enc["started_at"],
                        completed_at=enc["completed_at"],
                        steps=steps,
                        belief_snapshots=beliefs_by_enc.get((r_num, e_num), {}),
                    )
                )

            return TournamentOmniscientReplay(tournament=detail, encounters=encounters)
