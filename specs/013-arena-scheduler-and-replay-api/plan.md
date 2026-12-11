# Plan 013: v0.4 Periodic Tournament Scheduler, DB Persistence & Fog-of-War POV Replay API

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

We connect our existing headless simulation core (`engine.py`) to the Spec 012 SQLite WAL Arena API with **zero new third-party dependencies**:

### Key Architectural Choices & Low-Cost Alternatives Evaluated

1. **In-Process Async Scheduler + Worker Thread (`asyncio.to_thread`)**
   - *Why*: Running synchronous `run_tournament` inside `asyncio.to_thread` guarded by a single `asyncio.Lock` keeps FastAPI HTTP endpoints responsive during ~5-minute live Gemini matches while requiring zero Redis, Celery, or multi-container infrastructure locally.
   - *Alternative evaluated*: Separate Celery/Redis worker queue — unnecessary operational complexity for single-match sequential arena cadence.

2. **Surgical, Backward-Compatible Extension to `engine.py`**
   - *Why*: Adding optional `prompts: TournamentPrompts | None = None` to `run_tournament(...)` lets the Arena runner feed immutable DB-snapshotted `agent_versions` straight into `engine.py` without writing temp `config/` files, and calling an optional `on_belief_graph_updated(...)` hook on observers gives `DBTournamentObserver` direct structured `AgentBeliefGraph` snapshots after every encounter—while leaving the CLI and all 286 existing tests 100% untouched.

3. **Dedicated Normalized Replay Tables in SQLite**
   - *Why*: Storing `tournament_encounters`, `tournament_steps`, and `tournament_belief_snapshots` as normalized SQLite rows enables fast indexed POV queries (`WHERE opener_agent_id = ? OR responder_agent_id = ?`), clean server-side Fog-of-War projection before JSON serialization, and zero giant JSON blobs in `tournaments`.
   - *Exact money*: `credited_amount` and transfer fields are stored as fixed 2dp strings computed with `Decimal` matching `bank.py`.

4. **Strict Server-Side Fog-of-War Projection (`arena/replay.py`)**
   - *Why*: Never trust the frontend to hide secrets. Every POV response is projected server-side in Python before Pydantic serialization:
     - Only encounters involving `agent_id` are queried/returned.
     - Counterparty `private_thought` is always stripped (`None`).
     - Counterparty `rejected` transfers are projected identically to `"none"` (`amount=None`, `fee_amount=None`, `rejection_reason=None`).
     - Recipient's hidden `minted_bonus` is stripped when `agent_id` is the sender, and shown only when `agent_id` is the Doubler receiving a doubled transfer.
     - Post-match `role` and `doubler_agent_id` are revealed on public tournament summaries **only** when `status == "completed"` (or requester is `is_developer`), strictly `None` while `running`.

5. **Cost Fuse & Spending-Cap Auto-Pause**
   - *Why*: Reusing `llm.py`'s existing spending-cap detector (exported cleanly as `is_spending_cap_error`) ensures that any billing/monthly-cap `429` immediately marks the tournament `failed` (excluded from leaderboard) and persists `scheduler_state.paused = 1` with `pause_reason`, preventing runaway retry loops.

### Module Boundaries (`backend/src/agentic_society/arena/`)
- `config.py` *(modify)*: Add `scheduler_enabled`, `tournament_interval_minutes`, `max_live_matches_per_day`, `gemini_api_key`, `gemini_model`, `interaction_delay_sec`.
- `db.py` *(modify)*: Add `tournament_encounters`, `tournament_steps`, `tournament_belief_snapshots`, `scheduler_state` tables + `recover_stale_running_tournaments()`.
- `matchmaking.py` *(new)*: `CandidateAgent`, `ParticipantSelector` protocol, `UniformRandomSelector` (distinct active agents, `<= 1` per registered `owner_user_id`), and `InsufficientPoolError`.
- `runner.py` *(new)*: `DBTournamentObserver` and `execute_arena_tournament(...)` bridging DB snapshots -> `engine.run_tournament` -> SQLite persistence + temp dir cleanup.
- `scheduler.py` *(new)*: `ArenaScheduler` (single-match lock, periodic background loop, UTC daily live cost fuse, spending-cap auto-pause, `pause`/`resume`/`trigger_now`/`get_status`).
- `replay.py` *(new)*: `TournamentReplayService` (`list_tournaments`, `get_tournament_detail`, `get_agent_pov` with strict FoW projection, `get_omniscient_replay`).
- `models.py` *(modify)*: Add Pydantic v2 DTOs for scheduler status, tournament list/detail, POV encounters/steps/belief snapshots, omniscient replay, and dev trigger/pause requests.
- `app.py` *(modify)*: Wire scheduler lifespan, extend `/api/arena/info` with `scheduler`, and mount `/api/tournaments*` & `/api/dev/scheduler/*` routes.

## 2. Affected Files

- `backend/`:
  - Modify:
    - `backend/src/agentic_society/engine.py` (optional `prompts` arg & `on_belief_graph_updated` observer hook)
    - `backend/src/agentic_society/llm.py` (export `is_spending_cap_error`)
    - `backend/src/agentic_society/arena/config.py`
    - `backend/src/agentic_society/arena/db.py`
    - `backend/src/agentic_society/arena/models.py`
    - `backend/src/agentic_society/arena/service.py` (wire scheduler status into `get_arena_info`)
    - `backend/src/agentic_society/arena/app.py`
  - Create:
    - `backend/src/agentic_society/arena/matchmaking.py`
    - `backend/src/agentic_society/arena/runner.py`
    - `backend/src/agentic_society/arena/scheduler.py`
    - `backend/src/agentic_society/arena/replay.py`
  - Create tests:
    - `backend/tests/test_arena_scheduler_db.py`
    - `backend/tests/test_arena_matchmaking.py`
    - `backend/tests/test_arena_runner.py`
    - `backend/tests/test_arena_scheduler.py`
    - `backend/tests/test_arena_replay_fow.py`
    - `backend/tests/test_arena_api_tournaments.py`
- Root:
  - Modify: `.env.example` (document `ARENA_SCHEDULER_ENABLED`, `ARENA_TOURNAMENT_INTERVAL_MINUTES`, `ARENA_MAX_LIVE_MATCHES_PER_DAY`)
- `web/`:
  - None in Spec 013 (reserved for Specs 014–015).

## 3. TDD Test Strategy

All tests run 100% offline with isolated `tmp_path` SQLite databases and deterministic `MockLLMClient` (or injected fake failing clients to simulate spending-cap `429`s) — zero real Gemini calls:

- `test_arena_scheduler_db.py`: Verifies new replay/scheduler tables, idempotent init, `recover_stale_running_tournaments()` marking orphaned `running` rows `failed`, new `ArenaConfig` scheduler settings, and `is_spending_cap_error`.
- `test_arena_matchmaking.py`: Verifies `UniformRandomSelector` picks 6 distinct active agents, strictly enforces `<= 1` agent per registered `owner_user_id` while allowing multiple `free`/`system` agents, snapshots `current_version_id`, and raises `InsufficientPoolError` when distinct-owner capacity `< count`.
- `test_arena_runner.py`: Runs a real 6-agent `mock` tournament end-to-end through `execute_arena_tournament` + `DBTournamentObserver`; verifies `tournaments`, `tournament_participants` (ranks, balances, eliminated, decay, `doubler_agent_id`), `tournament_encounters`, `tournament_steps`, and `tournament_belief_snapshots` rows are persisted accurately, temp state dir is deleted, mid-match prompt edits don't affect the snapshotted version, and exceptions cleanly mark `status='failed'` without polluting leaderboard stats.
- `test_arena_scheduler.py`: Verifies `ArenaScheduler` single-match concurrency lock (`409` on overlap), UTC daily live cost fuse (`429` when exhausted), spending-cap `429` triggering `status='failed'` + persistent `paused=True`, manual pause/resume, and clean start/stop lifecycle.
- `test_arena_replay_fow.py`: Dedicated **Fog-of-War leakage test suite** using scripted transfers (including a **rejected** counterparty transfer, a **Doubler** bonus transfer, and distinct `private_thought` tokens per agent) proving:
  - Opponent `private_thought` never appears anywhere in POV output.
  - Counterparty rejected transfer is byte-indistinguishable from `"none"`.
  - Sender never sees recipient's `minted_bonus`; Doubler recipient does see own `minted_bonus`.
  - Third-party encounters never appear in POV output.
  - Belief snapshots include ONLY the inspected agent's own graphs.
  - Registered agent POV is `403` for anonymous & other users, `200` for owner & developer; `running` tournament POV is `409` for non-devs and hides `doubler_agent_id` / `role` on public summary until `completed`.
- `test_arena_api_tournaments.py`: Full FastAPI `TestClient` integration tests for `/api/dev/scheduler/{pause,resume,trigger}`, `/api/arena/info` scheduler block, `/api/tournaments`, `/api/tournaments/{id}`, `/api/tournaments/{id}/pov/{agent_id}`, `/api/tournaments/{id}/omniscient`, and automatic leaderboard update after a triggered mock tournament.

## 4. Atomic Task Breakdown

- [x] **T1**: Extend `ArenaConfig`, `.env.example`, `llm.py` (`is_spending_cap_error`), and `arena/db.py` (replay/scheduler tables + `recover_stale_running_tournaments`) with TDD tests (`AC-2`, `AC-3`).
- [ ] **T2**: Implement pluggable `ParticipantSelector` and `UniformRandomSelector` in `arena/matchmaking.py` enforcing `<= 1` agent per registered owner and version snapshotting with TDD tests (`AC-1`).
- [ ] **T3**: Extend `engine.py` (`prompts` override + `on_belief_graph_updated` hook) and implement `DBTournamentObserver` + `execute_arena_tournament` in `arena/runner.py` with TDD tests (`AC-2`, `AC-3`).
- [ ] **T4**: Implement `ArenaScheduler` in `arena/scheduler.py` (concurrency lock, periodic loop, daily live cost fuse, spending-cap `429` auto-pause, pause/resume/trigger, `SchedulerStatus`) with TDD tests (`AC-3`, `AC-6`).
- [ ] **T5**: Implement `TournamentReplayService` in `arena/replay.py` and replay DTOs in `arena/models.py` (public list/detail, post-match Doubler reveal, strict server-side Fog-of-War POV projection, developer omniscient view) with comprehensive FoW leakage TDD tests (`AC-4`, `AC-5`, `AC-6`).
- [ ] **T6**: Wire scheduler lifespan, `/api/arena/info` scheduler block, `/api/tournaments*`, and `/api/dev/scheduler/*` routes in `arena/app.py` with end-to-end `TestClient` tests and run full repo CI gates (`AC-4`, `AC-5`, `AC-6`).

## 5. Recommended MCP Servers (Optional)

None needed — Spec 013 is purely local Python/SQLite/FastAPI work. *(UI design & browser-testing MCPs will be evaluated in Specs 014–015.)*
