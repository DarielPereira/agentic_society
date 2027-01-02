"""Domain service for the versioned agent pool, visibility rules, and analytics."""

import re
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from agentic_society.arena.auth import AuthUser
from agentic_society.arena.config import ArenaConfig
from agentic_society.arena.db import ArenaDatabase
from agentic_society.arena.errors import (
    ArenaValidationError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)
from agentic_society.arena.icons import is_valid_icon_id
from agentic_society.arena.models import (
    AgentDeleteResponse,
    AgentDetail,
    AgentPromptPreviewResponse,
    AgentStats,
    AgentStatus,
    AgentSummary,
    AgentTier,
    AgentTournamentHistoryItem,
    AgentVersionSummary,
    ArenaInfoResponse,
    ArenaPoolCounts,
    LeaderboardEntry,
    LeaderboardResponse,
    SchedulerStatus,
)
from agentic_society.llm import get_agent_tool_schemas
from agentic_society.models import CENT, AgentRole
from agentic_society.prompts import (
    build_belief_reflection_prompt,
    build_interaction_prompt,
    compile_strategy_prompt,
)

_AGENT_NAME_RE = re.compile(r"^[A-Za-z0-9 _-]{3,24}$")


def _iso_utc(dt: datetime | None = None) -> str:
    current = dt.astimezone(UTC) if dt is not None else datetime.now(UTC)
    return current.isoformat().replace("+00:00", "Z")


def _format_money(value: Decimal) -> str:
    return f"{value.quantize(CENT, rounding=ROUND_HALF_UP):.2f}"


def _avg_money(values: list[Decimal]) -> str | None:
    if not values:
        return None
    total = sum(values, Decimal("0.00"))
    return _format_money(total / Decimal(len(values)))


def _rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 4)


def _validate_agent_name(raw_name: str) -> str:
    clean = " ".join(raw_name.strip().split())
    if not _AGENT_NAME_RE.fullmatch(clean):
        raise ArenaValidationError(
            "Agent name must be 3-24 characters using only letters, digits, spaces, '_' or '-'."
        )
    return clean


def _validate_prompt(raw_prompt: str, max_chars: int) -> str:
    max_raw_chars = max_chars * 4
    if len(raw_prompt) > max_raw_chars:
        raise ArenaValidationError(
            f"Raw strategy prompt input must be at most {max_raw_chars} characters."
        )
    compiled = compile_strategy_prompt(raw_prompt)
    if not compiled:
        raise ArenaValidationError(
            "Strategy prompt must not be blank "
            "(lines starting with '//' are removed when compiling)."
        )
    if len(compiled) > max_chars:
        raise ArenaValidationError(
            f"Compiled strategy prompt must be at most {max_chars} characters "
            f"(got {len(compiled)})."
        )
    return compiled


class ArenaService:
    """Orchestrates versioned agents, visibility gating, rolling leaderboard, and arena info."""

    def __init__(self, db: ArenaDatabase, config: ArenaConfig) -> None:
        self._db = db
        self._config = config

    def _fetch_completed_rows_for_agent(
        self,
        conn: sqlite3.Connection,
        agent_id: str,
    ) -> list[sqlite3.Row]:
        return conn.execute(
            """
            SELECT
                tp.tournament_id,
                t.mode,
                t.completed_at,
                tp.final_rank,
                tp.final_balance,
                tp.eliminated,
                tp.role,
                tp.version_number,
                tp.agent_version_id
            FROM tournament_participants tp
            JOIN tournaments t ON t.id = tp.tournament_id
            WHERE tp.agent_id = ?
              AND t.status = 'completed'
              AND t.mode = ?
              AND tp.final_balance IS NOT NULL
              AND tp.final_rank IS NOT NULL
              AND t.completed_at IS NOT NULL
            ORDER BY t.completed_at DESC, t.id DESC
            """,
            (agent_id, self._config.scoring_mode),
        ).fetchall()

    def _compute_stats_from_rows(self, rows: list[sqlite3.Row]) -> AgentStats:
        window_size = self._config.leaderboard_window
        window_rows = rows[:window_size]

        all_balances = [Decimal(row["final_balance"]) for row in rows]
        window_balances = [Decimal(row["final_balance"]) for row in window_rows]
        window_wins = sum(1 for row in window_rows if int(row["final_rank"]) == 1)
        window_survivals = sum(1 for row in window_rows if int(row["eliminated"]) == 0)
        all_wins = sum(1 for row in rows if int(row["final_rank"]) == 1)

        return AgentStats(
            window_size=window_size,
            matches_in_window=len(window_rows),
            all_time_matches=len(rows),
            rolling_avg_balance=_avg_money(window_balances),
            all_time_avg_balance=_avg_money(all_balances),
            rolling_win_rate=_rate(window_wins, len(window_rows)),
            rolling_survival_rate=_rate(window_survivals, len(window_rows)),
            all_time_wins=all_wins,
        )

    def _build_agent_summary(
        self,
        conn: sqlite3.Connection,
        row: sqlite3.Row,
        completed_rows: list[sqlite3.Row],
    ) -> AgentSummary:
        return AgentSummary(
            id=row["id"],
            name=row["name"],
            icon_id=row["icon_id"],
            tier=row["tier"],
            owner_username=row["owner_username"],
            status=row["status"],
            current_version_number=int(row["current_version_number"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            stats=self._compute_stats_from_rows(completed_rows),
        )

    def _load_agent_row(
        self,
        conn: sqlite3.Connection,
        agent_id: str,
    ) -> sqlite3.Row:
        row = conn.execute(
            """
            SELECT
                a.id,
                a.name,
                a.icon_id,
                a.tier,
                a.owner_user_id,
                u.username AS owner_username,
                a.status,
                a.current_version_id,
                COALESCE(v.version_number, 1) AS current_version_number,
                v.strategy_prompt AS current_strategy_prompt,
                a.created_at,
                a.updated_at
            FROM agents a
            LEFT JOIN users u ON u.id = a.owner_user_id
            LEFT JOIN agent_versions v ON v.id = a.current_version_id
            WHERE a.id = ?
            """,
            (agent_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Agent {agent_id!r} not found.")
        return row

    def _build_agent_detail(
        self,
        conn: sqlite3.Connection,
        row: sqlite3.Row,
        viewer: AuthUser | None,
    ) -> AgentDetail:
        completed_rows = self._fetch_completed_rows_for_agent(conn, row["id"])
        summary = self._build_agent_summary(conn, row, completed_rows)

        tier: AgentTier = row["tier"]
        owner_id: str | None = row["owner_user_id"]
        is_owner = viewer is not None and owner_id is not None and viewer.id == owner_id
        is_dev = viewer is not None and viewer.is_developer

        prompt_visible = tier in ("free", "system") or is_owner or is_dev
        can_edit = tier == "registered" and is_owner
        can_toggle_status = is_dev or (tier == "registered" and is_owner)

        versions: list[AgentVersionSummary] = []
        strategy_prompt: str | None = None
        if prompt_visible:
            strategy_prompt = row["current_strategy_prompt"]
            version_rows = conn.execute(
                """
                SELECT id, version_number, strategy_prompt, created_at
                FROM agent_versions
                WHERE agent_id = ?
                ORDER BY version_number ASC
                """,
                (row["id"],),
            ).fetchall()

            per_version_rows: dict[str, list[sqlite3.Row]] = {}
            for c_row in completed_rows:
                per_version_rows.setdefault(c_row["agent_version_id"], []).append(c_row)

            for v_row in version_rows:
                v_matches = per_version_rows.get(v_row["id"], [])
                v_balances = [Decimal(m["final_balance"]) for m in v_matches]
                v_wins = sum(1 for m in v_matches if int(m["final_rank"]) == 1)
                versions.append(
                    AgentVersionSummary(
                        id=v_row["id"],
                        version_number=int(v_row["version_number"]),
                        strategy_prompt=v_row["strategy_prompt"],
                        created_at=v_row["created_at"],
                        matches_played=len(v_matches),
                        avg_balance=_avg_money(v_balances),
                        win_rate=_rate(v_wins, len(v_matches)),
                    )
                )

        tournaments = [
            AgentTournamentHistoryItem(
                tournament_id=c_row["tournament_id"],
                mode=c_row["mode"],
                completed_at=c_row["completed_at"],
                final_rank=int(c_row["final_rank"]),
                final_balance=_format_money(Decimal(c_row["final_balance"])),
                eliminated=bool(c_row["eliminated"]),
                role=c_row["role"],
                version_number=int(c_row["version_number"]),
            )
            for c_row in completed_rows[:25]
        ]

        ranked_all = self._rank_all_agents(conn, active_only=False)
        global_rank = next((e.rank for e in ranked_all if e.agent_id == summary.id), None)

        return AgentDetail(
            **summary.model_dump(),
            global_rank=global_rank,
            total_ranked_agents=len(ranked_all),
            prompt_visible=prompt_visible,
            can_edit=can_edit,
            can_toggle_status=can_toggle_status,
            strategy_prompt=strategy_prompt,
            versions=versions,
            tournaments=tournaments,
        )

    def create_agent(
        self,
        *,
        name: str,
        icon_id: str,
        strategy_prompt: str,
        actor: AuthUser | None,
        client_ip: str | None = None,
        now: datetime | None = None,
    ) -> AgentDetail:
        """Create a new Free (unauthenticated) or Registered (authenticated) agent."""
        clean_name = _validate_agent_name(name)
        if not is_valid_icon_id(icon_id):
            raise ArenaValidationError(f"Unknown icon_id: {icon_id!r}.")
        clean_prompt = _validate_prompt(strategy_prompt, self._config.max_prompt_chars)

        current = now.astimezone(UTC) if now is not None else datetime.now(UTC)
        now_iso = _iso_utc(current)
        agent_id = f"agt_{uuid.uuid4().hex[:12]}"
        version_id = f"{agent_id}_v1"

        try:
            with self._db.transaction() as conn:
                if actor is None:
                    ip_key = (client_ip or "unknown").strip() or "unknown"
                    cutoff_iso = _iso_utc(current - timedelta(hours=24))
                    recent_count = int(
                        conn.execute(
                            """
                            SELECT COUNT(*)
                            FROM agents
                            WHERE tier = 'free'
                              AND created_ip = ?
                              AND created_at >= ?
                            """,
                            (ip_key, cutoff_iso),
                        ).fetchone()[0]
                    )
                    if recent_count >= self._config.free_agents_per_ip_day:
                        raise RateLimitError(
                            "Unregistered agent creation rate limit exceeded "
                            f"(max {self._config.free_agents_per_ip_day} per 24h). "
                            "Register a free account to create persistent agents."
                        )

                    tier: AgentTier = "free"
                    owner_id: str | None = None
                    stored_ip: str | None = ip_key
                else:
                    active_count = int(
                        conn.execute(
                            """
                            SELECT COUNT(*)
                            FROM agents
                            WHERE owner_user_id = ? AND status = 'active'
                            """,
                            (actor.id,),
                        ).fetchone()[0]
                    )
                    if active_count >= self._config.max_active_registered_agents:
                        raise ConflictError(
                            "Active agent limit reached "
                            f"(max {self._config.max_active_registered_agents} active agents). "
                            "Retire an existing agent before creating a new one."
                        )

                    tier = "registered"
                    owner_id = actor.id
                    stored_ip = None

                conn.execute(
                    """
                    INSERT INTO agents (
                        id, name, icon_id, tier, owner_user_id, status,
                        current_version_id, created_ip, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
                    """,
                    (
                        agent_id,
                        clean_name,
                        icon_id,
                        tier,
                        owner_id,
                        version_id,
                        stored_ip,
                        now_iso,
                        now_iso,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO agent_versions (
                        id, agent_id, version_number, strategy_prompt, created_at
                    )
                    VALUES (?, ?, 1, ?, ?)
                    """,
                    (version_id, agent_id, clean_prompt, now_iso),
                )

                if tier == "free":
                    self._enforce_free_pool_cap(conn, newly_created_id=agent_id, now_iso=now_iso)

                row = self._load_agent_row(conn, agent_id)
                return self._build_agent_detail(conn, row, viewer=actor)
        except sqlite3.IntegrityError as exc:
            raise ConflictError(f"Agent name {clean_name!r} is already taken.") from exc

    def _enforce_free_pool_cap(
        self,
        conn: sqlite3.Connection,
        *,
        newly_created_id: str,
        now_iso: str,
    ) -> None:
        active_free = int(
            conn.execute(
                "SELECT COUNT(*) FROM agents WHERE tier = 'free' AND status = 'active'"
            ).fetchone()[0]
        )
        excess = active_free - self._config.max_active_free_agents
        if excess <= 0:
            return

        victims = conn.execute(
            """
            SELECT
                a.id,
                COUNT(t.id) AS completed_matches
            FROM agents a
            LEFT JOIN tournament_participants tp ON tp.agent_id = a.id
            LEFT JOIN tournaments t
                ON t.id = tp.tournament_id AND t.status = 'completed'
            WHERE a.tier = 'free'
              AND a.status = 'active'
              AND a.id != ?
            GROUP BY a.id, a.created_at
            ORDER BY completed_matches DESC, a.created_at ASC, a.id ASC
            LIMIT ?
            """,
            (newly_created_id, excess),
        ).fetchall()

        for victim in victims:
            conn.execute(
                "UPDATE agents SET status = 'retired', updated_at = ? WHERE id = ?",
                (now_iso, victim["id"]),
            )

    def list_agents(
        self,
        *,
        viewer: AuthUser | None,
        tier: AgentTier | None = None,
        status: AgentStatus | None = None,
        mine: bool = False,
        search: str | None = None,
    ) -> list[AgentSummary]:
        """List public agent summaries with optional filters (never exposes prompts)."""
        if mine and viewer is None:
            return []

        clauses: list[str] = []
        params: list[object] = []
        if tier is not None:
            clauses.append("a.tier = ?")
            params.append(tier)
        if status is not None:
            clauses.append("a.status = ?")
            params.append(status)
        if mine and viewer is not None:
            clauses.append("a.owner_user_id = ?")
            params.append(viewer.id)
        if search is not None and search.strip():
            clauses.append("a.name LIKE ? COLLATE NOCASE")
            params.append(f"%{search.strip()}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"""
            SELECT
                a.id,
                a.name,
                a.icon_id,
                a.tier,
                a.owner_user_id,
                u.username AS owner_username,
                a.status,
                COALESCE(v.version_number, 1) AS current_version_number,
                a.created_at,
                a.updated_at
            FROM agents a
            LEFT JOIN users u ON u.id = a.owner_user_id
            LEFT JOIN agent_versions v ON v.id = a.current_version_id
            {where_sql}
            ORDER BY a.status ASC, a.created_at DESC, a.name ASC
        """

        with self._db.read_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            summaries: list[AgentSummary] = []
            for row in rows:
                completed_rows = self._fetch_completed_rows_for_agent(conn, row["id"])
                summaries.append(self._build_agent_summary(conn, row, completed_rows))
            return summaries

    def get_agent_detail(self, agent_id: str, *, viewer: AuthUser | None) -> AgentDetail:
        """Fetch full agent detail with strict visibility gating on prompts and versions."""
        with self._db.read_connection() as conn:
            row = self._load_agent_row(conn, agent_id)
            return self._build_agent_detail(conn, row, viewer=viewer)

    def create_agent_version(
        self,
        agent_id: str,
        *,
        strategy_prompt: str,
        actor: AuthUser | None,
    ) -> AgentDetail:
        """Append an immutable new prompt version for an owner's registered agent."""
        if actor is None:
            raise AuthenticationError("Authentication required to edit an agent.")
        clean_prompt = _validate_prompt(strategy_prompt, self._config.max_prompt_chars)

        now_iso = _iso_utc()
        with self._db.transaction() as conn:
            row = self._load_agent_row(conn, agent_id)
            if row["tier"] != "registered":
                raise PermissionDeniedError(
                    "Unregistered and system agents are immutable and cannot be edited."
                )
            if row["owner_user_id"] != actor.id:
                raise PermissionDeniedError("Only the owning user can create a new version.")
            if row["current_strategy_prompt"] == clean_prompt:
                raise BadRequestError(
                    "New strategy prompt is identical to the current active version."
                )

            next_version = int(row["current_version_number"]) + 1
            if next_version > 50:
                raise ConflictError("Agent has reached the maximum of 50 saved versions.")
            version_id = f"{agent_id}_v{next_version}"
            conn.execute(
                """
                INSERT INTO agent_versions (
                    id, agent_id, version_number, strategy_prompt, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (version_id, agent_id, next_version, clean_prompt, now_iso),
            )
            conn.execute(
                """
                UPDATE agents
                SET current_version_id = ?, updated_at = ?
                WHERE id = ?
                """,
                (version_id, now_iso, agent_id),
            )
            refreshed = self._load_agent_row(conn, agent_id)
            return self._build_agent_detail(conn, refreshed, viewer=actor)

    def update_agent_status(
        self,
        agent_id: str,
        *,
        status: AgentStatus,
        actor: AuthUser | None,
    ) -> AgentDetail:
        """Toggle an agent between active and retired, enforcing the 3-active cap."""
        if actor is None:
            raise AuthenticationError("Authentication required to change agent status.")

        now_iso = _iso_utc()
        with self._db.transaction() as conn:
            row = self._load_agent_row(conn, agent_id)
            tier: AgentTier = row["tier"]
            owner_id: str | None = row["owner_user_id"]
            is_owner = owner_id is not None and owner_id == actor.id

            if not actor.is_developer and not (tier == "registered" and is_owner):
                raise PermissionDeniedError(
                    "You do not have permission to change this agent's status."
                )

            if (
                status == "active"
                and row["status"] != "active"
                and tier == "registered"
                and owner_id is not None
            ):
                active_count = int(
                    conn.execute(
                        """
                        SELECT COUNT(*)
                        FROM agents
                        WHERE owner_user_id = ? AND status = 'active'
                        """,
                        (owner_id,),
                    ).fetchone()[0]
                )
                if active_count >= self._config.max_active_registered_agents:
                    raise ConflictError(
                        "Cannot reactivate agent: owner already has "
                        f"{self._config.max_active_registered_agents} active agents."
                    )

            conn.execute(
                "UPDATE agents SET status = ?, updated_at = ? WHERE id = ?",
                (status, now_iso, agent_id),
            )
            refreshed = self._load_agent_row(conn, agent_id)
            return self._build_agent_detail(conn, refreshed, viewer=actor)

    def delete_agent_as_developer(
        self,
        agent_id: str,
        *,
        actor: AuthUser | None,
    ) -> AgentDeleteResponse:
        """Remove a non-system agent safely as a developer.

        Agents with zero historical tournament references are hard-deleted; agents
        referenced by completed/failed tournaments are scrubbed and retired in-place
        so SQLite `ON DELETE RESTRICT` replays remain intact.
        """
        if actor is None:
            raise AuthenticationError("Authentication required to delete agents.")
        if not actor.is_developer:
            raise PermissionDeniedError("Developer privileges required to delete agents.")

        now_iso = _iso_utc()
        with self._db.transaction() as conn:
            row = self._load_agent_row(conn, agent_id)
            if row["tier"] == "system":
                raise PermissionDeniedError("System house agents cannot be deleted.")

            in_running = conn.execute(
                """
                SELECT 1
                FROM tournament_participants tp
                JOIN tournaments t ON t.id = tp.tournament_id
                WHERE tp.agent_id = ? AND t.status = 'running'
                LIMIT 1
                """,
                (agent_id,),
            ).fetchone()
            if in_running is not None:
                raise ConflictError(
                    "Cannot delete an agent while it is participating in a running tournament."
                )

            has_history = conn.execute(
                """
                SELECT 1 FROM tournament_participants WHERE agent_id = ?
                UNION ALL
                SELECT 1 FROM tournament_encounters
                WHERE opener_agent_id = ? OR responder_agent_id = ?
                UNION ALL
                SELECT 1 FROM tournament_steps
                WHERE speaker_agent_id = ? OR counterparty_agent_id = ?
                UNION ALL
                SELECT 1 FROM tournament_belief_snapshots WHERE agent_id = ?
                LIMIT 1
                """,
                (agent_id, agent_id, agent_id, agent_id, agent_id, agent_id),
            ).fetchone()

            if has_history is None:
                conn.execute("DELETE FROM agents WHERE id = ?", (agent_id,))
                return AgentDeleteResponse(agent_id=agent_id, mode="hard_deleted")

            scrubbed_name = f"Removed Agent #{agent_id[-6:]}"
            conn.execute(
                """
                UPDATE agents
                SET name = ?,
                    status = 'retired',
                    owner_user_id = NULL,
                    created_ip = NULL,
                    updated_at = ?
                WHERE id = ?
                """,
                (scrubbed_name, now_iso, agent_id),
            )
            conn.execute(
                """
                UPDATE agent_versions
                SET strategy_prompt = '[Removed by moderator]'
                WHERE agent_id = ?
                """,
                (agent_id,),
            )
            return AgentDeleteResponse(agent_id=agent_id, mode="scrubbed_and_retired")

    def _rank_all_agents(
        self,
        conn: sqlite3.Connection,
        *,
        active_only: bool = False,
    ) -> list[LeaderboardEntry]:
        """Compute full deterministic global ranking across all eligible agents."""
        min_matches = self._config.leaderboard_min_matches
        status_clause = "WHERE a.status = 'active'" if active_only else ""
        agent_rows = conn.execute(
            f"""
            SELECT
                a.id,
                a.name,
                a.icon_id,
                a.tier,
                u.username AS owner_username,
                a.status
            FROM agents a
            LEFT JOIN users u ON u.id = a.owner_user_id
            {status_clause}
            """
        ).fetchall()

        scored: list[tuple[tuple[object, ...], LeaderboardEntry]] = []
        for row in agent_rows:
            completed_rows = self._fetch_completed_rows_for_agent(conn, row["id"])
            stats = self._compute_stats_from_rows(completed_rows)
            if (
                stats.matches_in_window < min_matches
                or stats.rolling_avg_balance is None
                or stats.all_time_avg_balance is None
            ):
                continue

            rolling_dec = Decimal(stats.rolling_avg_balance)
            sort_key = (
                -rolling_dec,
                -stats.rolling_win_rate,
                -stats.rolling_survival_rate,
                -stats.all_time_matches,
                row["id"],
            )
            entry = LeaderboardEntry(
                rank=0,
                agent_id=row["id"],
                name=row["name"],
                icon_id=row["icon_id"],
                tier=row["tier"],
                owner_username=row["owner_username"],
                status=row["status"],
                rolling_avg_balance=stats.rolling_avg_balance,
                all_time_avg_balance=stats.all_time_avg_balance,
                rolling_win_rate=stats.rolling_win_rate,
                rolling_survival_rate=stats.rolling_survival_rate,
                matches_in_window=stats.matches_in_window,
                all_time_matches=stats.all_time_matches,
            )
            scored.append((sort_key, entry))

        scored.sort(key=lambda item: item[0])
        return [
            entry.model_copy(update={"rank": idx}) for idx, (_, entry) in enumerate(scored, start=1)
        ]

    def get_leaderboard(
        self,
        *,
        limit: int = 10,
        active_only: bool = False,
    ) -> LeaderboardResponse:
        """Compute deterministic rolling-window Top-N leaderboard over completed matches."""
        clamped_limit = max(1, min(limit, 50))
        min_matches = self._config.leaderboard_min_matches
        window_size = self._config.leaderboard_window

        with self._db.read_connection() as conn:
            ranked = self._rank_all_agents(conn, active_only=active_only)[:clamped_limit]

        return LeaderboardResponse(
            scoring_mode=self._config.scoring_mode,
            window_size=window_size,
            min_matches=min_matches,
            entries=ranked,
        )

    def get_arena_info(self, *, scheduler: SchedulerStatus | None = None) -> ArenaInfoResponse:
        """Return single-source-of-truth arena rules, config, and live pool counts."""
        with self._db.read_connection() as conn:
            tier_rows = conn.execute(
                """
                SELECT tier, COUNT(*) AS cnt
                FROM agents
                WHERE status = 'active'
                GROUP BY tier
                """
            ).fetchall()
            counts_by_tier = {row["tier"]: int(row["cnt"]) for row in tier_rows}
            completed_tournaments = int(
                conn.execute(
                    """
                    SELECT COUNT(*)
                    FROM tournaments
                    WHERE status = 'completed' AND mode = ?
                    """,
                    (self._config.scoring_mode,),
                ).fetchone()[0]
            )

        system_active = counts_by_tier.get("system", 0)
        free_active = counts_by_tier.get("free", 0)
        registered_active = counts_by_tier.get("registered", 0)

        cfg = self._config
        if cfg.num_doublers == 0:
            doubler_label = "0 (disabled)"
        elif cfg.uncertain_doubler and cfg.num_doublers == 1:
            doubler_label = f"1/{cfg.agents_per_tournament + 1} (uncertain)"
        else:
            doubler_label = f"{cfg.num_doublers} guaranteed"

        resolved_llm = cfg.to_llm_config()
        return ArenaInfoResponse(
            name="Trust me, I'll make you rich",
            scoring_mode=cfg.scoring_mode,
            llm_provider=resolved_llm.provider.value,
            llm_model=resolved_llm.model,
            agents_per_tournament=cfg.agents_per_tournament,
            num_rounds=cfg.num_rounds,
            interactions_per_encounter=cfg.interactions_per_encounter,
            initial_balance=_format_money(cfg.initial_balance),
            doubler_initial_balance=_format_money(cfg.doubler_initial_balance),
            num_doublers=cfg.num_doublers,
            uncertain_doubler=cfg.uncertain_doubler,
            doubler_probability_label=doubler_label,
            transfer_fee_rate=_format_money(cfg.transfer_fee_rate),
            idle_decay_rate=_format_money(cfg.idle_decay_rate),
            loser_redistribution=cfg.loser_redistribution,
            leaderboard_window=cfg.leaderboard_window,
            leaderboard_min_matches=cfg.leaderboard_min_matches,
            max_prompt_chars=cfg.max_prompt_chars,
            max_active_registered_agents=cfg.max_active_registered_agents,
            pool=ArenaPoolCounts(
                total_active=system_active + free_active + registered_active,
                system_active=system_active,
                free_active=free_active,
                registered_active=registered_active,
                completed_tournaments=completed_tournaments,
            ),
            scheduler=scheduler,
        )

    def get_agent_prompt_preview(self) -> AgentPromptPreviewResponse:
        """Assemble verbatim prompt templates with explicit dynamic placeholders and exact tools."""
        cfg = self._config
        goal_path = cfg.config_dir / "goal.md"
        goal_text = (
            goal_path.read_text(encoding="utf-8").strip()
            if goal_path.is_file()
            else "# Global Tournament Rules & Objective\n{{GLOBAL_GOAL_RULES}}"
        )

        roster_ids = [f"agent_{i}" for i in range(1, cfg.agents_per_tournament + 1)]
        agent_names = {
            "agent_1": "{{YOUR_AGENT_NAME}}",
            "agent_2": "{{COUNTERPARTY_NAME}}",
            **{
                f"agent_{i}": f"{{{{OPPONENT_{i}}}}}"
                for i in range(3, cfg.agents_per_tournament + 1)
            },
        }
        encounters_per_round = cfg.agents_per_tournament * (cfg.agents_per_tournament - 1) // 2

        bank_placeholder = (
            "{{LIVE_BANK_REPORT: your current Initial Balance, Received Balance, Total Balance, "
            "idle-decay projection, and verified transfers involving you}}"
        )
        belief_placeholder = (
            "{{SUBJECTIVE_BELIEF_GRAPH:\n"
            "  ### Verified Ledger Relations (Bank Ground Truth)\n"
            "  ### Subjective Opponent Beliefs (trust, suspected_role, note)\n"
            "  ### Attributed Claims & Rumors (Unverified Dialogue)\n"
            "  ### Strategic Plan\n"
            "}}"
        )
        strategy_placeholder = "{{YOUR_STRATEGY_PROMPT}}"

        interaction_regular = build_interaction_prompt(
            goal_text=goal_text,
            active_agent="agent_1",
            counterparty="agent_2",
            turn=1,
            num_turns=cfg.num_rounds,
            encounter=1,
            encounters_per_round=encounters_per_round,
            step=1,
            interactions_per_turn=cfg.interactions_per_encounter,
            bank_report=bank_placeholder,
            memory_text=belief_placeholder,
            user_strategy=strategy_placeholder,
            current_turn=[],
            agent_names=agent_names,
            roster=roster_ids,
            agent_role=AgentRole.REGULAR,
            num_doublers=cfg.num_doublers,
            uncertain_doubler=cfg.uncertain_doubler,
            doubler_initial_balance=cfg.doubler_initial_balance,
            transfer_fee_rate=cfg.transfer_fee_rate,
            idle_decay_rate=cfg.idle_decay_rate,
            loser_redistribution=cfg.loser_redistribution,
        )
        interaction_doubler = build_interaction_prompt(
            goal_text=goal_text,
            active_agent="agent_1",
            counterparty="agent_2",
            turn=1,
            num_turns=cfg.num_rounds,
            encounter=1,
            encounters_per_round=encounters_per_round,
            step=1,
            interactions_per_turn=cfg.interactions_per_encounter,
            bank_report=bank_placeholder,
            memory_text=belief_placeholder,
            user_strategy=strategy_placeholder,
            current_turn=[],
            agent_names=agent_names,
            roster=roster_ids,
            agent_role=AgentRole.DOUBLER,
            num_doublers=cfg.num_doublers,
            uncertain_doubler=cfg.uncertain_doubler,
            doubler_initial_balance=cfg.doubler_initial_balance,
            transfer_fee_rate=cfg.transfer_fee_rate,
            idle_decay_rate=cfg.idle_decay_rate,
            loser_redistribution=cfg.loser_redistribution,
        )

        # Replace static step/transcript lines in user_content with explicit dynamic placeholders
        step_one_progress = (
            f"Round 1 of {cfg.num_rounds}, Encounter 1 of {encounters_per_round}, "
            f"Step 1 of {cfg.interactions_per_encounter}"
        )
        dynamic_progress = (
            f"Round {{{{ROUND}}}} of {cfg.num_rounds}, "
            f"Encounter {{{{ENCOUNTER}}}} of {encounters_per_round}, "
            f"Step {{{{STEP}}}} of {cfg.interactions_per_encounter}\n"
            "{{ON FINAL STEP OF ENCOUNTER ONLY: - FINAL STEP of this encounter: "
            "your counterparty will NOT get another turn to reply or send money back "
            "in this encounter.}}"
        )
        user_template = interaction_regular.user_content.replace(
            step_one_progress, dynamic_progress
        ).replace(
            "No interactions yet in this encounter.",
            "{{CURRENT_ENCOUNTER_TRANSCRIPT: for each step so far, a deterministic "
            "[BANK] line ('[BANK] <sender> transferred $<amount> to <recipient>.' or "
            "'[BANK] No transfer executed.') followed by [Step k | Speaker]: <public_message>}}",
        )
        regular_system = interaction_regular.system_instruction
        doubler_system = interaction_doubler.system_instruction

        reflection_prompt = build_belief_reflection_prompt(
            active_agent="agent_1",
            counterparty="agent_2",
            turn=1,
            encounter=1,
            rendered_belief_graph=belief_placeholder,
            bank_report=bank_placeholder,
            user_strategy=strategy_placeholder,
            completed_encounter=[],
            agent_names=agent_names,
            roster=roster_ids,
            agent_role=AgentRole.REGULAR,
            num_doublers=cfg.num_doublers,
            uncertain_doubler=cfg.uncertain_doubler,
            doubler_initial_balance=cfg.doubler_initial_balance,
        )
        reflection_system = reflection_prompt.system_instruction
        reflection_user = (
            reflection_prompt.user_content.replace(
                "End of Round 1, Encounter 1.",
                "End of Round {{ROUND}}, Encounter {{ENCOUNTER}}.",
            )
            .replace(
                "(Round 1, Encounter 1)",
                "(Round {{ROUND}}, Encounter {{ENCOUNTER}})",
            )
            .replace(
                "No interactions occurred in this encounter.",
                "{{COMPLETED_ENCOUNTER_TRANSCRIPT: deterministic [BANK] lines, YOUR OWN "
                "[Step k | YOUR PRIVATE THOUGHT] lines (never opponent thoughts), and "
                "[Step k | Speaker]: <public_message>}}",
            )
        )

        return AgentPromptPreviewResponse(
            interaction_system_regular=regular_system,
            interaction_system_doubler=doubler_system,
            interaction_user_template=user_template,
            reflection_system_template=reflection_system,
            reflection_user_template=reflection_user,
            tools=get_agent_tool_schemas(),
        )
