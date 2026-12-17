# Plan 017: Fly.io Deployment, Production Hardening & Cold-Start Matchmaking

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### Single-Container Packaging & Fly.io Topology
- **Chosen**: One multi-stage `Dockerfile` (Node 22 building `web/dist` → Python 3.12-slim + `uv sync --frozen --no-dev` serving FastAPI + `web/dist` + SQLite WAL on `/data/arena.db` as a single non-root Uvicorn worker) deployed to a single always-on Fly.io machine (`mad`, `shared-cpu-1x`, `512mb`, `3gb` volume with 5-day snapshots).
- **Alternatives considered**:
  - *Split Vercel/Cloudflare Pages + Separate Backend + Managed Postgres*: Adds cross-origin `SameSite=None` cookie complexity, CORS maintenance, and a DB migration with zero benefit at launch scale.
  - *Cloud Run (`min-instances=1` + CPU always allocated + GCS FUSE)*: Costs ~$20–$30/mo (vs ~$0/mo net on Fly.io under its $5/mo personal credit) and GCS FUSE corrupts SQLite WAL locks.
- **Optional Litestream Hook (`deploy/entrypoint.sh` + `deploy/litestream.yml`)**: Zero runtime overhead when `LITESTREAM_REPLICA_URL` is blank (defaults to Fly.io's daily volume snapshots); when set, restores `/data/arena.db` on empty-volume boot and streams WAL frames continuously to Cloudflare R2 / S3 / GCS.

### Spoof-Resistant Proxy IP & Bounded In-Memory Rate Limiting
- **Client IP (`arena/app.py`)**: When `ARENA_TRUST_PROXY_HEADERS=true`, check authoritative edge headers first (`Fly-Client-IP`, `CF-Connecting-IP`), then fall back to the **rightmost** non-empty hop in `X-Forwarded-For` (`hops[-1]`) so attackers cannot spoof `[0]`.
- **Auth Rate Limiter (`arena/ratelimit.py`)**: Pure-stdlib `SlidingWindowRateLimiter` (`threading.Lock` + `deque` + injectable monotonic `clock`, bounded to `10,000` keys with expired-key pruning to protect 512 MB RAM). Applied to `/api/auth/register` (`5/IP/hour`) and `/api/auth/login` (`10/IP/minute`), returning HTTP `429` + `Retry-After` without needing Redis.
- **HTTP Hygiene (`arena/app.py`)**: Middleware adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: public, max-age=31536000, immutable` on `/assets/*` (`no-cache` on `index.html`). `ARENA_ENABLE_DOCS` (default `true` locally, `false` in `fly.toml`) toggles `/docs`, `/redoc`, and `/openapi.json`.

### Cold-Start Weighted Matchmaking (`arena/matchmaking.py`)
- Extend `CandidateAgent` with `completed_version_matches: int = 0` (backwards-compatible default) populated in `load_active_candidates(db, scoring_mode=...)` via a single `LEFT JOIN` over `status = 'completed'` matches in the active `scoring_mode`.
- `ColdStartWeightedSelector` performs weighted sampling without replacement using `weight = 1.0 / (1.0 + completed_version_matches) ** 2`, removing all remaining agents of a selected `owner_user_id` after each pick so the `<= 1` agent per owner anti-collusion invariant is 100% preserved. Configurable via `ARENA_MATCHMAKING_STRATEGY=cold_start|uniform` (default `cold_start`).

### Safety-Filter Step Fallback (`llm.py`)
- `is_safety_filter_error(exc)` detects safety/content-policy blocks on HTTP `400` OpenAI-compatible responses (`safety system`, `content_policy`, `content_filter`, `content filter`, `safety_block`, `violates our usage policies`) and Gemini safety-blocked API errors—never matching malformed-request `400`s, `401`/`403`/`404`, or spending-cap `429`s.
- Caught inside `run_interaction_step`, `reflect_belief_graph`, and `reflect_memory` on both `OpenAICompatibleLLMClient` and `GeminiLLMClient`, degrading cleanly via `fallback_reason` instead of aborting the tournament.

### Web Asset Optimization & Beta Footer (`web/`)
- Convert `web/src/assets/mascot-hero.jpg` & `mascot-hero-evil.jpg` (~1.2 MB total) to display-sized `744px` WebP (`< 200 KB` combined) via ephemeral `uvx --from pillow` (zero new repo dependencies), updating `TopBlock.tsx`.
- Add a compact, unobtrusive beta/privacy `<footer>` in `web/src/App.tsx`.

### Structured Observability & Deploy Runbook
- Add `duration_sec`, `winner_name`, and `token_usage` to `TournamentRunOutcome`, emit structured `INFO`/`WARNING`/`ERROR` log lines in `arena/runner.py` and `arena/scheduler.py`, initialize logging in `arena/app.py`'s `main()`, and write `docs/deployment-flyio.md`.

## 2. Affected Files

- `backend/`:
  - `backend/src/agentic_society/arena/ratelimit.py` *(new)* — bounded stdlib sliding-window rate limiter.
  - `backend/src/agentic_society/arena/config.py` — add `enable_docs`, `auth_register_per_ip_hour`, `auth_login_per_ip_minute`, `matchmaking_strategy`.
  - `backend/src/agentic_society/arena/app.py` — spoof-resistant `_resolve_client_ip`, auth rate limiting, security/cache headers middleware, `ARENA_ENABLE_DOCS` toggle, `build_participant_selector` wiring, structured logging setup in `main()`.
  - `backend/src/agentic_society/arena/matchmaking.py` — `completed_version_matches` query, `ColdStartWeightedSelector`, `build_participant_selector`.
  - `backend/src/agentic_society/arena/runner.py` & `scheduler.py` — pass `scoring_mode` to `load_active_candidates`, wire default selector from config, attach `duration_sec`/`winner_name`/`token_usage` to `TournamentRunOutcome`, emit structured lifecycle logs.
  - `backend/src/agentic_society/llm.py` — `is_safety_filter_error` and graceful safety-block fallback on both `OpenAICompatibleLLMClient` and `GeminiLLMClient`.
  - `backend/tests/test_arena_hardening.py` *(new)*, `test_arena_matchmaking.py`, `test_arena_runner.py`, `test_arena_config_icons.py`, `test_llm.py`.
- `web/`:
  - `web/src/assets/mascot-hero.webp` & `mascot-hero-evil.webp` *(replace `.jpg`)*
  - `web/src/components/TopBlock.tsx` — import `.webp` mascot assets.
  - `web/src/App.tsx` — add compact beta/privacy footer.
  - `web/tests/App.test.tsx` — assert beta/privacy footer renders cleanly.
- Deployment & Docs:
  - `Dockerfile`, `.dockerignore`, `fly.toml`, `deploy/entrypoint.sh`, `deploy/litestream.yml`, `.env.example`, `docs/deployment-flyio.md`.

## 3. TDD Test Strategy

All tests run 100% offline with zero network/API/Docker daemon dependencies:
- `backend/tests/test_arena_hardening.py`:
  - `_resolve_client_ip`: verifies `Fly-Client-IP` > `CF-Connecting-IP` > rightmost `X-Forwarded-For` when `trust_proxy_headers=True`, rejects spoofed leftmost `X-Forwarded-For`, ignores all headers when `trust_proxy_headers=False`.
  - `SlidingWindowRateLimiter`: window expiration via injected clock, `Retry-After` calculation, and bounded `max_keys` eviction.
  - FastAPI integration: `/api/auth/register` & `/api/auth/login` return `429` + `Retry-After` past threshold; security headers present on API & static routes; immutable `Cache-Control` on `/assets/*` and `no-cache` on `index.html`; `ARENA_ENABLE_DOCS=false` returns `404` on `/docs` and `/openapi.json`.
- `backend/tests/test_arena_matchmaking.py`:
  - `ColdStartWeightedSelector`: verifies `0`-match newcomers are selected at much higher rates than veterans across seeded trials, strictly enforces `<= 1` agent per owner even when one owner has 3 `0`-match agents, ignores `failed`/`running` and opposite-mode matches in `load_active_candidates`, and preserves `409 ConflictError` when eligible slots `< count`.
- `backend/tests/test_llm.py`:
  - `is_safety_filter_error`: verifies safety HTTP `400` degrades to fallback speech (`take_turn`, `speak`) and `patch=None` (`update_beliefs`) on `OpenAICompatibleLLMClient` and Gemini safety errors, while non-safety `400`, `401`, `404`, and spending-cap `429` still raise `LLMAPIError` / fail fast.
- `backend/tests/test_arena_runner.py` & `test_arena_config_icons.py`:
  - Verify new `ArenaConfig` fields, `TournamentRunOutcome` duration/winner/token_usage population, and structured `caplog` entries on completion/failure/auto-pause.
- `web/tests/App.test.tsx`:
  - Verify compact beta/privacy footer renders expected disclosures cleanly and `npm run build` outputs WebP hero assets `< 200 KB` combined.

## 4. Atomic Task Breakdown

- [x] **T1**: Add bounded `SlidingWindowRateLimiter`, spoof-resistant `_resolve_client_ip`, auth rate limiting, security & static cache headers, and `ARENA_ENABLE_DOCS` toggle (`arena/ratelimit.py`, `arena/config.py`, `arena/app.py`, `test_arena_hardening.py`, `test_arena_config_icons.py`).
- [x] **T2**: Implement `ColdStartWeightedSelector` and mode-scoped `completed_version_matches` loading, wired into `ArenaScheduler` and `execute_arena_tournament` (`arena/matchmaking.py`, `arena/runner.py`, `arena/scheduler.py`, `arena/app.py`, `test_arena_matchmaking.py`).
- [x] **T3**: Add `is_safety_filter_error` and graceful safety-block step/reflection fallback on both `OpenAICompatibleLLMClient` and `GeminiLLMClient` (`llm.py`, `test_llm.py`).
- [ ] **T4**: Add structured scheduler/runner lifecycle & token logging and enrich `TournamentRunOutcome` (`arena/runner.py`, `arena/scheduler.py`, `arena/app.py`, `test_arena_runner.py`).
- [ ] **T5**: Convert hero mascot JPGs to display-sized WebP (`< 200 KB` combined), update `TopBlock.tsx`, and add compact beta/privacy footer in `App.tsx` + Vitest check (`web/`).
- [ ] **T6**: Add portable multi-stage `Dockerfile`, `.dockerignore`, optional Litestream `deploy/entrypoint.sh` & `deploy/litestream.yml`, `fly.toml`, `.env.example` updates, and `docs/deployment-flyio.md` runbook.

## 5. Recommended MCP Servers (Optional)

None needed — all backend/web hardening is testable offline via FastAPI `TestClient`, `httpx.MockTransport`, `pytest`, and `vitest`, and Fly.io deployment is driven via standard `flyctl`.
