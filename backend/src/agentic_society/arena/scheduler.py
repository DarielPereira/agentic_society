"""Server-side periodic tournament scheduler with single-run lock and daily cost fuse."""

import asyncio
import json
import logging
import threading
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from agentic_society.arena.config import ArenaConfig
from agentic_society.arena.db import ArenaDatabase, utc_now_iso
from agentic_society.arena.errors import ConflictError, RateLimitError
from agentic_society.arena.matchmaking import (
    ParticipantSelector,
    build_participant_selector,
)
from agentic_society.arena.models import SchedulerStatus, TournamentProgress
from agentic_society.arena.runner import TournamentRunOutcome, execute_arena_tournament
from agentic_society.llm import LLMClient

_LOGGER = logging.getLogger(__name__)


def _iso_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


class ArenaScheduler:
    """Controls periodic and developer-triggered tournament execution safely."""

    def __init__(
        self,
        db: ArenaDatabase,
        config: ArenaConfig,
        *,
        selector: ParticipantSelector | None = None,
    ) -> None:
        self._db = db
        self._config = config
        self._selector: ParticipantSelector = (
            selector
            if selector is not None
            else build_participant_selector(config.matchmaking_strategy)
        )
        self._run_lock = threading.Lock()
        self._running_tournament_id: str | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None

    def _count_live_matches_today(self) -> int:
        day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        day_start_iso = _iso_utc(day_start)
        with self._db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*)
                FROM tournaments
                WHERE mode = 'live' AND started_at >= ?
                """,
                (day_start_iso,),
            ).fetchone()
        return int(row[0]) if row is not None else 0

    def _read_state_row(self) -> tuple[bool, str | None, str | None, str | None]:
        with self._db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT paused, pause_reason, next_run_at, last_run_at
                FROM scheduler_state
                WHERE id = 1
                """
            ).fetchone()
        if row is None:
            return False, None, None, None
        return bool(row["paused"]), row["pause_reason"], row["next_run_at"], row["last_run_at"]

    def _update_state(
        self,
        *,
        paused: bool | None = None,
        pause_reason: str | None = None,
        clear_pause_reason: bool = False,
        next_run_at: str | None = None,
        clear_next_run_at: bool = False,
        last_run_at: str | None = None,
    ) -> None:
        now = utc_now_iso()
        cur_paused, cur_reason, cur_next, cur_last = self._read_state_row()
        new_paused = cur_paused if paused is None else paused
        if clear_pause_reason:
            new_reason: str | None = None
        elif pause_reason is not None:
            new_reason = pause_reason
        else:
            new_reason = cur_reason

        if clear_next_run_at:
            new_next: str | None = None
        elif next_run_at is not None:
            new_next = next_run_at
        else:
            new_next = cur_next

        new_last = cur_last if last_run_at is None else last_run_at
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO scheduler_state (
                    id, paused, pause_reason, next_run_at, last_run_at, updated_at
                )
                VALUES (1, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    paused = excluded.paused,
                    pause_reason = excluded.pause_reason,
                    next_run_at = excluded.next_run_at,
                    last_run_at = excluded.last_run_at,
                    updated_at = excluded.updated_at
                """,
                (1 if new_paused else 0, new_reason, new_next, new_last, now),
            )

    def _read_running_progress(self, tournament_id: str) -> TournamentProgress | None:
        with self._db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT config_json, started_at
                FROM tournaments
                WHERE id = ?
                """,
                (tournament_id,),
            ).fetchone()
            if row is None:
                return None

            n_agents = int(
                conn.execute(
                    """
                    SELECT COUNT(*)
                    FROM tournament_participants
                    WHERE tournament_id = ?
                    """,
                    (tournament_id,),
                ).fetchone()[0]
            )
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

        cfg_data = json.loads(row["config_json"]) if row["config_json"] else {}
        num_rounds = int(cfg_data.get("num_rounds", self._config.num_rounds))
        interactions = int(
            cfg_data.get("interactions_per_encounter", self._config.interactions_per_encounter)
        )
        effective_agents = n_agents if n_agents >= 2 else self._config.agents_per_tournament
        total_encounters = num_rounds * (effective_agents * (effective_agents - 1) // 2)
        total_steps = total_encounters * interactions
        return TournamentProgress(
            completed_steps=completed_steps,
            total_steps=total_steps,
            completed_encounters=completed_encounters,
            total_encounters=total_encounters,
            started_at=str(row["started_at"]),
        )

    def get_status(self) -> SchedulerStatus:
        """Return live scheduler status including pause state, next run, and daily live usage."""
        paused, pause_reason, next_run_at, last_run_at = self._read_state_row()
        running_id = self._running_tournament_id
        running_progress = (
            self._read_running_progress(running_id) if running_id is not None else None
        )
        return SchedulerStatus(
            enabled=self._config.scheduler_enabled,
            paused=paused,
            pause_reason=pause_reason,
            running_tournament_id=running_id,
            running_progress=running_progress,
            next_run_at=next_run_at,
            last_run_at=last_run_at,
            interval_minutes=self._config.tournament_interval_minutes,
            live_matches_today=self._count_live_matches_today(),
            max_live_matches_per_day=self._config.max_live_matches_per_day,
        )

    def pause(self, reason: str | None = None) -> SchedulerStatus:
        """Pause periodic tournament scheduling and persist the pause reason."""
        clean_reason = reason.strip() if reason and reason.strip() else "Paused by developer."
        self._update_state(paused=True, pause_reason=clean_reason, clear_next_run_at=True)
        return self.get_status()

    def resume(self) -> SchedulerStatus:
        """Resume periodic scheduling and clear any pause reason."""
        next_at = (
            _iso_utc(
                datetime.now(UTC) + timedelta(minutes=self._config.tournament_interval_minutes)
            )
            if self._config.scheduler_enabled
            else None
        )
        self._update_state(
            paused=False,
            clear_pause_reason=True,
            next_run_at=next_at,
            clear_next_run_at=next_at is None,
        )
        return self.get_status()

    def run_single_tournament_sync(
        self,
        *,
        seed: int | None = None,
        llm_client: LLMClient | None = None,
        runner_fn: Callable[..., TournamentRunOutcome] | None = None,
    ) -> TournamentRunOutcome:
        """Execute one tournament under the single-run lock, enforcing daily cost fuse."""
        acquired = self._run_lock.acquire(blocking=False)
        if not acquired:
            raise ConflictError("A tournament is already running; wait until it finishes.")

        try:
            if self._config.scoring_mode == "live":
                today_count = self._count_live_matches_today()
                if today_count >= self._config.max_live_matches_per_day:
                    raise RateLimitError(
                        "Daily live tournament limit reached "
                        f"({today_count}/{self._config.max_live_matches_per_day} UTC day)."
                    )

            def _record_running_id(tid: str) -> None:
                self._running_tournament_id = tid

            exec_fn = runner_fn if runner_fn is not None else execute_arena_tournament
            outcome = exec_fn(
                db=self._db,
                config=self._config,
                selector=self._selector,
                llm_client=llm_client,
                seed=seed,
                on_created=_record_running_id,
            )

            self._update_state(last_run_at=utc_now_iso())
            if outcome.is_spending_cap:
                reason = (
                    "Auto-paused: LLM spending cap / billing 429 encountered "
                    f"during tournament {outcome.tournament_id}."
                )
                self._update_state(
                    paused=True,
                    pause_reason=reason,
                    clear_next_run_at=True,
                )
                _LOGGER.warning(
                    "event=scheduler_auto_paused tournament_id=%s reason=%s",
                    outcome.tournament_id,
                    reason,
                )
            return outcome
        finally:
            self._running_tournament_id = None
            self._run_lock.release()

    async def trigger_once(
        self,
        *,
        seed: int | None = None,
        llm_client: LLMClient | None = None,
    ) -> TournamentRunOutcome:
        """Execute one tournament off the asyncio event loop and return its outcome."""
        return await asyncio.to_thread(
            self.run_single_tournament_sync,
            seed=seed,
            llm_client=llm_client,
        )

    async def start(self) -> None:
        """Start the periodic background scheduler loop if enabled in config."""
        if not self._config.scheduler_enabled:
            return
        if self._task is not None and not self._task.done():
            return
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(self._background_loop())

    async def stop(self) -> None:
        """Stop the background scheduler loop cleanly on its owning event loop."""
        task = self._task
        if task is None:
            return
        if task.get_loop() is not asyncio.get_running_loop():
            return
        if self._stop_event is not None:
            self._stop_event.set()
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        self._task = None
        self._stop_event = None

    async def _background_loop(self) -> None:
        assert self._stop_event is not None
        interval_sec = self._config.tournament_interval_minutes * 60
        while not self._stop_event.is_set():
            status = self.get_status()
            if not status.paused:
                next_at = _iso_utc(datetime.now(UTC) + timedelta(seconds=interval_sec))
                self._update_state(next_run_at=next_at)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval_sec)
                break
            except TimeoutError:
                pass

            if self.get_status().paused:
                continue
            try:
                await self.trigger_once()
            except (ConflictError, RateLimitError) as exc:
                _LOGGER.info("Scheduled tournament tick skipped: %s", exc)
            except Exception:
                _LOGGER.exception("Unexpected error in scheduled tournament tick.")
