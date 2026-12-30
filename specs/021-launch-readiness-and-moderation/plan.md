# Plan 021: Launch Readiness, OG Social Card, Dev Moderation & Public Repo Polish

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### 1.1 MIT License & Public `README.md` Polish (AC-1, AC-5)
- Add a clean standard MIT `LICENSE` at repo root (`Copyright (c) 2026 Dariel Pereira`).
- Restructure [README.md](../../README.md) so LinkedIn/GitHub visitors immediately see:
  1. One-sentence pitch + live arena link (`https://trust-me.fly.dev`) + MIT badge/link.
  2. Concise "How the Arena Works" bullet summary (6-agent round-robin, 5% fee, 50% idle decay, uncertain `$400` Doubler, loser elimination, Fog-of-War POV + Belief Graphs).
  3. Quick Start (Live Web Arena, Local Full-Stack, Offline `$0` CLI `--mock`, Live CLI, Docker/Fly.io).
  4. Compact Repository Layout, CLI/env reference, and concise Milestones / License section.

### 1.2 `fly.toml` Launch Tuning, Explicit Empty CORS & Human Cadence Labels (AC-2)
- **Config bug fix (`backend/src/agentic_society/arena/config.py`)**: Currently `get_val("ARENA_CORS_ORIGINS")` coerces empty string `""` to `None`, which silently falls back to `("http://localhost:5173", "http://127.0.0.1:5173")`! We will inspect `"ARENA_CORS_ORIGINS"` directly in `env_source` (then `dotenv_values`) before empty-to-`None` coercion so:
  - **Unset** → retains local Vite defaults `("http://localhost:5173", "http://127.0.0.1:5173")`.
  - **Explicitly `""` (empty/whitespace)** → `cors_origins = ()` (disables `CORSMiddleware` completely in `app.py`, which already checks `if cfg.cors_origins:`).
- **`fly.toml` updates**:
  - `ARENA_MAX_ACTIVE_FREE_AGENTS = "48"`
  - `ARENA_CORS_ORIGINS = ""`
  - `ARENA_TOURNAMENT_INTERVAL_MINUTES = "1440"` (1 tournament/day ≈ `$9/mo` on `gemini-3.5-flash-lite`)
  - `ARENA_MAX_LIVE_MATCHES_PER_DAY = "3"` (1 daily scheduled run + up to 2 manual dev runs/day)
- **Frontend cadence formatting (`web/src/components/RulesModal.tsx` & `web/src/components/TopBlock.tsx`)**:
  - Extract a tiny pure helper (or local formatter) so `interval_minutes = 1440` renders as `"once every day"` (`RulesModal`) and `"NEXT TOURNAMENT SCHEDULED DAILY"` (`TopBlock`), exact hour multiples (`120`, `180`, …) render as `"every N hours"` / `"EVERY NH"`, and `next_run_at` countdowns `>= 60` min render as `~HHh MMm` (`~18H 30M` or `~24H`) instead of raw `~1420M`.
- **Trade-off**: Zero new dependencies; reuses `arenaInfo.scheduler.interval_minutes` already returned by `GET /api/arena/info`, preventing copy/config drift.

### 1.3 Open Graph `1200×630` Preview Card & Web Metadata (AC-3)
- Convert the approved Option 3 artwork (`og_option_3_1798635515428.jpg`, `16:9`) via a one-off `uvx --from pillow` center-crop + Lanczos resize to exact `1200×630` JPEG (`quality=90, optimize=True, progressive=True`, target ~120–180 KB) saved at `web/public/og-card.jpg`.
  - **Why JPEG over PNG**: For rich photographic/glowing illustrations, a `1200×630` PNG is typically 800 KB–1.5 MB whereas quality-90 JPEG is ~150 KB with visually identical sharpness—faster for LinkedIn/Slack scrapers and smaller container image size.
- Add standard SEO, Open Graph, and Twitter Card meta tags to `web/index.html` using absolute HTTPS URLs (`https://trust-me.fly.dev/` and `https://trust-me.fly.dev/og-card.jpg`, `og:image:type="image/jpeg"`, `og:image:width="1200"`, `og:image:height="630"`).
- FastAPI's `_mount_web_spa()` already serves root files from `web/dist/` (where Vite copies `web/public/*`), returning `/og-card.jpg` with HTTP `200` and `image/jpeg` without any extra route.

### 1.4 Developer-Only Two-Tier FK-Safe Delete Agent (AC-4)
- **Why two-tier instead of `ON DELETE CASCADE` or schema migration**:
  - `tournament_participants`, `tournament_encounters`, `tournament_steps`, and `tournament_belief_snapshots` enforce `REFERENCES agents(id) ON DELETE RESTRICT` to guarantee historical tournament conservation and replay integrity.
  - A two-tier moderation action requires **zero SQLite schema migrations** and works immediately on the live `/data/arena.db`:
    1. Reject `tier == "system"` with `ForbiddenError` (`403`, `"System house agents cannot be deleted."`).
    2. Reject agents participating in any `status = 'running'` tournament with `ConflictError` (`409`, `"Cannot delete an agent while it is participating in a running tournament."`).
    3. Check `EXISTS` across `tournament_participants` / `tournament_encounters` / `tournament_steps` / `tournament_belief_snapshots` for `agent_id`:
       - **0 references (`hard_deleted`)**: `DELETE FROM agents WHERE id = ?` (cascades `agent_versions`).
       - **≥ 1 reference (`scrubbed_and_retired`)**: Update `agents` (`status = 'retired'`, `name = f"Removed Agent #{agent_id[-6:]}"`, `owner_user_id = NULL`, `created_ip = NULL`, `updated_at = now_iso`) and overwrite all `agent_versions.strategy_prompt = "[Removed by moderator]"` for `agent_id`.
- **API contract**:
  - Endpoint: `DELETE /api/dev/agents/{agent_id}` guarded by `require_developer(request)` (returns `401` if unauthenticated, `403` if non-developer, `404` if missing, `403` if `system`, `409` if in running tournament).
  - Response model (`AgentDeleteResponse` in `arena/models.py`):
    ```json
    { "agent_id": "agt_...", "mode": "hard_deleted" | "scrubbed_and_retired" }
    ```
- **Frontend UX (`web/src/components/AgentsTab.tsx` + `web/src/App.tsx` + `web/src/api/client.ts`)**:
  - Expose `arenaApi.deleteDevAgent(agentId)` returning `AgentDeleteResponse`.
  - In `AgentsTab.tsx`, render a subtle destructive `DELETE AGENT` button next to `RETIRE AGENT` **only** when `user?.is_developer === true && selectedDetail.tier !== "system"`.
  - Clicking `DELETE AGENT` toggles an inline two-step confirmation bar (`CONFIRM DELETE` / `CANCEL`, auto-reset whenever `selectedAgentId` changes) explaining whether deletion removes or scrubs historical matches, avoiding native `window.confirm` dialogs.
  - On completion, `App.tsx` refreshes `agents`, `leaderboard`, and either clears/selects the next agent (for `hard_deleted`) or reloads the scrubbed agent detail (for `scrubbed_and_retired`).

## 2. Affected Files

- Root:
  - `LICENSE` *(new — MIT)*
  - `fly.toml` *(update free pool cap `48`, `ARENA_CORS_ORIGINS=""`, daily interval `1440`, daily max `3`)*
  - `README.md` *(public launch polish)*
- `backend/`:
  - `backend/src/agentic_society/arena/config.py` *(explicit empty `ARENA_CORS_ORIGINS=""` handling)*
  - `backend/src/agentic_society/arena/models.py` *(add `AgentDeleteMode`, `AgentDeleteResponse`)*
  - `backend/src/agentic_society/arena/service.py` *(add `ArenaService.delete_agent_as_developer`)*
  - `backend/src/agentic_society/arena/app.py` *(add `DELETE /api/dev/agents/{agent_id}` route)*
  - `backend/tests/test_arena_hardening.py` *(assert new `fly.toml` env values, empty `ARENA_CORS_ORIGINS=""` config behavior, and `/og-card.jpg` static serving)*
  - `backend/tests/test_arena_api.py` *(TDD coverage for dev-only delete authZ, system guard, running-match `409`, hard-delete at 0 matches, scrub-and-retire at >=1 match + replay continuity)*
- `web/`:
  - `web/public/og-card.jpg` *(new — exact `1200×630` cropped/resized Option 3 artwork)*
  - `web/index.html` *(SEO, Open Graph, and Twitter Card metadata)*
  - `web/src/api/types.ts` *(add `AgentDeleteMode`, `AgentDeleteResponse`)*
  - `web/src/api/client.ts` *(add `arenaApi.deleteDevAgent`)*
  - `web/src/components/RulesModal.tsx` *(clean day/hour cadence formatting for `1440`m)*
  - `web/src/components/TopBlock.tsx` *(clean `~HHh MMm` countdown & `DAILY` schedule pulse formatting)*
  - `web/src/components/AgentsTab.tsx` *(developer-only `DELETE AGENT` + inline 2-step confirmation)*
  - `web/src/App.tsx` *(wire `onDeleteAgent` callback & post-delete refresh)*
  - `web/tests/Modals.test.tsx` *(verify daily cadence formatting in `RulesModal`)*
  - `web/tests/App.test.tsx` *(verify OG metadata in `index.html`, daily countdown formatting in `TopBlock`, and developer-only `DELETE AGENT` visibility/confirmation/API flow in `AgentsTab`)*

## 3. TDD Test Strategy

All tests run 100% offline with `$0` API calls (`MockLLMClient` / mocked `fetch`):

- `backend/tests/test_arena_hardening.py`:
  - `load_arena_config(environ={"ARENA_CORS_ORIGINS": ""})` produces `cors_origins == ()` (while omitted retains localhost defaults), and `create_app()` omits `Access-Control-Allow-Origin` when `cors_origins == ()`.
  - `fly.toml` invariant test checks `ARENA_MAX_ACTIVE_FREE_AGENTS == "48"`, `ARENA_CORS_ORIGINS == ""`, `ARENA_TOURNAMENT_INTERVAL_MINUTES == "1440"`, and `ARENA_MAX_LIVE_MATCHES_PER_DAY == "3"`, plus root `LICENSE` exists and contains `MIT License`.
  - `_mount_web_spa` serves `/og-card.jpg` with HTTP `200` and `image/jpeg`.
- `backend/tests/test_arena_api.py`:
  - `DELETE /api/dev/agents/{id}` returns `401` unauthenticated, `403` for regular user, `404` for unknown ID, `403` for `system` house agent, and `409` if agent is in a `running` tournament.
  - Agent with `0` matches is hard-deleted (`mode == "hard_deleted"`), subsequent `GET /api/agents/{id}` returns `404`, and its original name can be re-registered.
  - Agent with `>= 1` completed match is scrubbed & retired (`mode == "scrubbed_and_retired"`), `status == "retired"`, name becomes `Removed Agent #<last6>` (freeing original name), all `agent_versions.strategy_prompt == "[Removed by moderator]"`, `owner_user_id` cleared, and `GET /api/tournaments/{tid}` + `GET /api/tournaments/{tid}/pov/{id}` still return `200` cleanly.
- `web/tests/Modals.test.tsx` & `web/tests/App.test.tsx`:
  - `web/index.html?raw` contains `og:title`, `og:description`, `og:url="https://trust-me.fly.dev/"`, `og:image="https://trust-me.fly.dev/og-card.jpg"`, `og:image:width="1200"`, `og:image:height="630"`, and `twitter:card="summary_large_image"`.
  - `RulesModal` renders `"once every day"` when `interval_minutes === 1440` and `"every 4 hours"` when `240`; `TopBlock` renders `~18H 30M` / `DAILY` cleanly for multi-hour intervals.
  - `AgentsTab` hides `DELETE AGENT` for anonymous users, non-dev users, and `system` agents; displays it for developers on `free`/`registered` agents, requires clicking `CONFIRM DELETE` in the inline bar before issuing `DELETE /api/dev/agents/{id}`, and refreshes state afterward.

## 4. Atomic Task Breakdown

- [x] **T1**: Add MIT `LICENSE`, fix empty `ARENA_CORS_ORIGINS=""` handling in `config.py`, and update `fly.toml` (`48` free agents, `CORS=""`, daily `1440`m interval, `3`/day cap) with TDD tests in `backend/tests/test_arena_hardening.py`.
- [x] **T2**: Implement developer-only two-tier FK-safe agent moderation (`AgentDeleteResponse`, `ArenaService.delete_agent_as_developer`, `DELETE /api/dev/agents/{agent_id}`) with full backend TDD suite in `backend/tests/test_arena_api.py`.
- [ ] **T3**: Generate exact `1200×630` `web/public/og-card.jpg` from Option 3, add SEO/Open Graph/Twitter metadata to `web/index.html`, and add Vitest + static-serving verification tests.
- [ ] **T4**: Update frontend daily/hour cadence formatting (`RulesModal.tsx`, `TopBlock.tsx`) and add developer-only inline-confirmed `DELETE AGENT` UI (`client.ts`, `types.ts`, `AgentsTab.tsx`, `App.tsx`) with Vitest + RTL tests.
- [ ] **T5**: Polish public [README.md](../../README.md) for LinkedIn/GitHub launch visitors and run full CI-parity checks (`ruff`, `pytest`, `npm run check`, `npm run build`).

## 5. Recommended MCP Servers (Optional)

None needed. *(Google AI Studio does not publish a billing/usage MCP or API-key-accessible spend endpoint; exact per-tournament token & thought-token telemetry is best persisted directly in our own SQLite DB in a future Spec 022.)*
