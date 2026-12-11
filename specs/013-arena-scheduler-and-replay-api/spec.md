# Spec 013: v0.4 Periodic Tournament Scheduler, DB Persistence & Fog-of-War POV Replay API

- **Status**: In Progress
- **Branch**: `feat/013-arena-scheduler-and-replay-api`
- **Owner**: DarielPereira / Antigravity

## 1. Goal & Problem Statement

Spec 012 established the SQLite WAL database, `scrypt` cookie auth, curated-icon Free vs. Registered agent pool, and rolling-window leaderboard. However, tournaments cannot yet be automatically scheduled from the agent pool, persisted encounter-by-encounter into SQLite, or replayed through strict server-side Fog-of-War POV endpoints.

This second of four `v0.4` specs connects the existing `engine.py` simulation core to the persistent Arena API:
- **Pluggable Matchmaking (`ParticipantSelector`)** sampling 6 distinct active agents uniformly at random while enforcing the **at-most-1-agent-per-registered-owner** anti-collusion rule and snapshotting immutable `agent_versions`.
- **Server-Side Periodic Tournament Controller (`ArenaScheduler`)** executing one tournament at a time off the FastAPI event loop, bounded by a daily live cost fuse (`ARENA_MAX_LIVE_MATCHES_PER_DAY`) and automatic pause on Gemini spending-cap `429` errors, plus developer pause/resume/trigger controls.
- **Full SQLite Match Persistence (`DBTournamentObserver`)** recording encounters, steps, bank outcomes, per-encounter `AgentBeliefGraph` snapshots, and final settlement into SQLite while updating leaderboard stats atomically.
- **Server-Side Fog-of-War POV Replay & Omniscient API** enforcing public-vs-registered visibility boundaries, post-match Doubler reveal, and zero-leak POV projection before Specs 014–015 render them in the Matrix-bit SPA.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Pluggable Participant Selector & Anti-Collusion)**: As an arena controller, `ParticipantSelector` (default `UniformRandomSelector`) selects `count` (default `6`) distinct active agents from the pool:
  - Enforces **at most 1 agent per registered `owner_user_id`** per tournament (`free` and `system` agents have `owner_user_id = None` and do not collide with one another).
  - Snapshots each participant's `current_version_id`, `version_number`, and `strategy_prompt` at tournament start so subsequent prompt edits never alter an in-flight match.
  - Raises a clean, typed insufficient-pool error (without corrupting DB state or crashing the server) when fewer than `count` eligible agents exist after applying the 1-per-owner rule.

- [ ] **AC-2 (Normalized Match Persistence & Engine Bridge)**: As a simulation runner,
  - `arena/db.py` idempotently adds `tournament_encounters`, `tournament_steps`, `tournament_belief_snapshots`, and `scheduler_state` tables with foreign keys and query indexes.
  - `run_tournament(...)` in `engine.py` accepts optional pre-loaded `prompts: TournamentPrompts | None = None` (default `None` preserves existing file-loading behavior 100%) and calls an optional `on_belief_graph_updated(...)` observer hook with the structured `AgentBeliefGraph` after each graph-mode encounter reflection.
  - `DBTournamentObserver` persists tournament setup, encounters, steps, bank transfer breakdowns, per-encounter belief graph JSON snapshots, and final ranked settlement (`final_balance`, `final_rank`, `eliminated`, `idle_decay_amount`, `doubler_agent_id`, `status='completed'`) to SQLite using an isolated temporary runtime directory cleaned up after completion.

- [ ] **AC-3 (Periodic Server-Side Controller, Cost Fuse & Spending-Cap Auto-Pause)**: As an operator, `ArenaScheduler` runs tournaments periodically in a background task (offloading `run_tournament` via `asyncio.to_thread`):
  - Driven by `ARENA_SCHEDULER_ENABLED` (default `true`), `ARENA_TOURNAMENT_INTERVAL_MINUTES` (default `60`), and `ARENA_MAX_LIVE_MATCHES_PER_DAY` (default `12`).
  - Strictly enforces **single-tournament concurrency** (at most 1 match running at a time; overlapping manual triggers return `409 Conflict`).
  - Enforces the **daily live cost fuse**: before launching a `live` match, checks UTC-day live match count against `ARENA_MAX_LIVE_MATCHES_PER_DAY` (skipping scheduled ticks cleanly or returning `429 Too Many Requests` on manual trigger when exhausted).
  - On any runtime exception, marks the tournament `status='failed'` with `error_message` (strictly excluded from leaderboard/rolling stats). If the error is a Gemini spending-cap / billing `429`, **automatically pauses** the scheduler and persists `pause_reason`.
  - On server startup, recovers any stale `status='running'` tournaments from a prior crash by marking them `status='failed'`.

- [ ] **AC-4 (Public Tournament Feed, Post-Match Doubler Reveal & Live Arena Pulse)**: As a visitor or web client,
  - `GET /api/tournaments` lists tournaments matching the arena's active `scoring_mode` (newest first, `limit` default `30`, `1..100`, optional `status` filter) with participant previews, winner info, timestamps, and **`doubler_agent_id` revealed ONLY when `status == 'completed'` (or viewer is `is_developer`)**—always `null` while `running` for non-developers.
  - `GET /api/tournaments/{tournament_id}` returns full public tournament details: metadata, encounter progress, ranked participants (balances, ranks, eliminated, decay, `version_number`), post-match `role` & `doubler_agent_id` reveal (hidden while `running` for non-devs), and per-participant `pov_accessible: bool` computed for the current viewer.
  - `GET /api/arena/info` is extended with a `scheduler` status block (`enabled`, `paused`, `pause_reason`, `running_tournament_id`, `next_run_at`, `last_run_at`, `interval_minutes`, `live_matches_today`, `max_live_matches_per_day`) to power the Top Block live countdown/status pulse.

- [ ] **AC-5 (Server-Side Fog-of-War POV Replay & Developer Omniscient Endpoints)**: As a viewer or developer,
  - `GET /api/tournaments/{tournament_id}/pov/{agent_id}` enforces strict access & Fog-of-War projection:
    - **Access control**: Allowed if `agent.tier in ('free', 'system')`, OR `viewer.id == agent.owner_user_id`, OR `viewer.is_developer`. Returns `403 Forbidden` for unauthorized callers on `registered` agents, `404` for unknown tournament/participant, and `409 Conflict` for non-developers while the tournament is still `running`.
    - **Fog-of-War Projection**:
      - Returns **only** encounters in which `agent_id` participated (never third-party encounters).
      - On `agent_id`'s own steps: includes `private_thought`, `public_message`, and `agent_id`'s transfer outcome (`succeeded` or `rejected` with reason + `fee_amount`, never recipient's hidden `minted_bonus`).
      - On **counterparty** steps: strips `private_thought` (`null`), projects counterparty `rejected` transfers identically to `transfer_status = "none"` (`amount = null`, `rejection_reason = null`), and exposes `minted_bonus` **only** when `agent_id` is the Doubler receiving a doubled transfer.
      - Returns **only `agent_id`'s own** per-encounter `AgentBeliefGraph` snapshots plus `agent_id`'s own role and settlement summary.
  - `GET /api/tournaments/{tournament_id}/omniscient` (Developer-only: `401` unauthenticated, `403` non-developer) returns all encounters, all unredacted steps, all roles, and all agents' belief snapshots.

- [ ] **AC-6 (Developer Controls, Automated FoW Leak Suite & CI Parity)**: As a developer,
  - Developer-only endpoints (`401` unauthenticated, `403` non-developer):
    - `POST /api/dev/scheduler/pause` (`{reason?}`)
    - `POST /api/dev/scheduler/resume`
    - `POST /api/dev/scheduler/trigger` (`{seed?}`, launches one tournament in the configured mode and returns the created tournament summary / ID)
  - Automated **Fog-of-War API leakage tests** prove opponent `private_thought`, opponent rejected transfers, third-party encounters, unauthorized registered POVs, and in-progress Doubler roles never leak across any HTTP endpoint.
  - All existing CLI & Spec 012 tests plus new Spec 013 tests pass (`ruff`, `pytest`, `uv lock --check`, `web/` `npm run check && npm run build`).

## 3. Edge Cases & Error Handling

- **Mid-match prompt edits**: Because `ParticipantSelector` snapshots `agent_version_id` and `strategy_prompt` when creating the tournament row, an owner submitting `v2` mid-match never mutates the running `v1` match, and replays accurately report `version_number = 1`.
- **Insufficient eligible pool**: If 5 registered agents all belong to the same user and only 3 other active agents exist, total distinct-owner capacity is `4 < 6`; `select_participants` raises `InsufficientPoolError`, the scheduler logs/records the skip cleanly without creating an orphan `running` tournament, and manual trigger returns `409 Conflict`.
- **Double-submit / concurrent trigger**: Attempting to trigger a second tournament while one is already `running` returns `409 Conflict` immediately.
- **No-Doubler roll (`1/(N+1)`)**: When the uncertain Doubler roll assigns no Doubler, `doubler_agent_id` is `null` and all 6 participants have `role = "regular"` post-match.
- **Mock vs. Live execution**: In `ARENA_MODE=mock`, the runner uses `MockLLMClient` (`interaction_delay_sec=0.0`, `$0` cost, finishes in <1s for fast local/dev testing); in `ARENA_MODE=live`, it uses `GeminiLLMClient` with configured `GEMINI_API_KEY` and `GEMINI_MODEL` (failing cleanly with a clear error if `GEMINI_API_KEY` is missing).
- **Temp state directory hygiene**: Per-tournament runtime artifacts under `state/runs/<tournament_id>/` are cleaned up in a `finally` block whether the tournament succeeds or fails.

## 4. Out of Scope

- Weighted / biased participant selection (cold-start or registered boosts — intentionally left as a future `ParticipantSelector` implementation after uniform random ships).
- WebSockets / SSE push streams (polling `/api/arena/info` and `/api/tournaments` cleanly covers 5-minute matches at zero extra complexity; can layer SSE later if needed).
- Matrix-bit React/Vite/Tailwind UI and SVG Belief Graph renderer — scoped to **Specs 014 & 015**.

## 5. Open Questions

- None. All design rules (uniform random with pluggable interface, `<= 1` agent per registered user per match, post-match Doubler reveal, strict Free/Owner/Dev POV isolation, daily live cost fuse, and `429` auto-pause) are already aligned.
