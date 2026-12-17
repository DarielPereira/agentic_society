# Spec 017: Fly.io Deployment, Production Hardening & Cold-Start Matchmaking

- **Status**: In Progress
- **Branch**: `feat/017-flyio-deployment-and-hardening`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

The v0.5 Arena is functionally complete locally (FastAPI + SQLite WAL + React 19 SPA + provider-agnostic LLM factory), but before hosting it openly on the public internet (targeting **Fly.io** single-machine 512 MB + persistent volume in Europe), several concrete production gaps must be closed:

1. **Deployment packaging & Fly.io config:** There is no multi-stage `Dockerfile`, `.dockerignore`, `fly.toml`, or optional Litestream entrypoint hook for off-box SQLite replication, nor a concise deploy runbook.
2. **Proxy IP spoofing & auth abuse:** `_resolve_client_ip` currently trusts the leftmost `X-Forwarded-For` header (easily spoofed by attackers to bypass the 2-free-agents/IP/day limit), and `/api/auth/register` + `/api/auth/login` have no per-IP rate limiting (exposing the single-worker `scrypt` server to CPU-DoS and account/pool flooding).
3. **Production HTTP hygiene & asset weight:** Public `/docs`/`/redoc`/`/openapi.json` are exposed unconditionally, security headers and immutable caching on hashed `/assets/*` are missing, and the two hero mascot JPGs weigh ~1.2 MB combined (~600 KB each), hurting LCP and egress cost.
4. **Public-prompt safety resilience:** If an open-arena user submits a prompt that triggers a provider safety filter (e.g., HTTP `400` content/safety block), the entire tournament currently aborts (`status='failed'`) instead of degrading that step gracefully.
5. **Cold-start matchmaking starvation:** Under `UniformRandomSelector`, once dozens of agents exist in the pool, newly created user agents can wait 8–12+ hours for their first hourly match and bounce before ever seeing a replay.
6. **Beta/privacy disclosure:** Open users need a brief, transparent footer note explaining that no email is collected and that submitted strategies and match dialogue are sent to the configured LLM provider.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Portable Multi-Stage Docker Packaging & Fly.io Config)**: As an operator, I can build a single self-contained container image (`Dockerfile` + `.dockerignore`) that compiles `web/dist` (Node 22) and runs the Python `uv`-locked `agentic-society-api` server (single Uvicorn worker, non-root user, `/data/arena.db` persistent path, `/api/health` readiness check), paired with a production-ready `fly.toml` targeting Europe (`mad` primary region, `512mb` `shared-cpu-1x`, `auto_stop_machines = "off"`, `min_machines_running = 1`, `max_machines_running = 1` / single persistent volume mount at `/data`, `force_https = true`, `ARENA_COOKIE_SECURE=true`, `ARENA_TRUST_PROXY_HEADERS=true`, `ARENA_ENABLE_DOCS=false`).
- [ ] **AC-2 (Optional Litestream SQLite Replication Hook)**: As an operator, the container entrypoint starts cleanly on Fly.io's built-in persistent volume with zero extra configuration by default (relying on Fly's automatic daily volume snapshots), and when `LITESTREAM_REPLICA_URL` is configured, automatically restores a missing `/data/arena.db` on boot and replicates WAL frames continuously via Litestream (e.g., to Cloudflare R2 / S3 / GCS) without code changes.
- [ ] **AC-3 (Spoof-Resistant Proxy Client IP Resolution)**: As an operator behind Fly.io / Cloudflare / reverse proxies (`ARENA_TRUST_PROXY_HEADERS=true`), `_resolve_client_ip` prioritizes trusted edge headers (`Fly-Client-IP`, `CF-Connecting-IP`) and falls back to the **rightmost** (proxy-appended) address in `X-Forwarded-For` rather than the attacker-spoofable leftmost address. When `ARENA_TRUST_PROXY_HEADERS=false`, forwarded headers are ignored completely.
- [ ] **AC-4 (In-Memory Per-IP Auth Rate Limiting)**: As an operator protecting a single-worker 512 MB server from `scrypt` CPU-DoS and account spam, `/api/auth/register` and `/api/auth/login` enforce configurable sliding-window per-IP rate limits (e.g., `ARENA_AUTH_REGISTER_PER_IP_HOUR` default `5`, `ARENA_AUTH_LOGIN_PER_IP_MINUTE` default `10`) returning HTTP `429` with an actionable error message and `Retry-After` header when exceeded—with zero external dependencies (no Redis).
- [ ] **AC-5 (Production Security Headers, Immutable Static Cache & Optional Docs Toggle)**: As a user/operator:
  - Responses include baseline security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`).
  - Hashed Vite assets under `/assets/*` are served with `Cache-Control: public, max-age=31536000, immutable`, while `index.html` is served with `Cache-Control: no-cache` so deployments take effect immediately.
  - FastAPI OpenAPI docs (`/docs`, `/redoc`, `/openapi.json`) are controlled by `ARENA_ENABLE_DOCS` (default `true` locally for DX, set `false` in `fly.toml`).
- [ ] **AC-6 (Cold-Start Weighted Matchmaking)**: As a player who just created or updated an agent, the default Arena participant selector (`ColdStartWeightedSelector`, configurable via `ARENA_MATCHMAKING_STRATEGY=cold_start|uniform`, default `cold_start`) strongly prioritizes active agents with the fewest completed matches on their current version (especially `0`-match newcomers) while still preserving randomness and the strict anti-collusion `<= 1` agent per registered owner invariant.
- [ ] **AC-7 (Graceful Provider Safety-Filter Step Fallback)**: As an arena operator hosting public user prompts, if an LLM provider rejects a single interaction or belief-reflection request due to a safety/content-policy filter (e.g., OpenAI HTTP `400` safety flag or Gemini safety/blocked response), the client degrades that step cleanly via `fallback_reason` (emitting fallback speech or `patch=None`) instead of crashing the entire tournament—while still failing fast on auth (`401`/`403`), quota/spending-cap (`429`), or model-not-found (`404`) errors.
- [ ] **AC-8 (Hero Asset Optimization & Beta/Privacy Footer)**: As a visitor, the two hero mascot images (`web/src/assets/mascot-hero*.webp`) are optimized WebP assets sized for display (reducing combined hero image weight from ~1.2 MB down to `< 200 KB`), and the SPA displays a compact, unobtrusive footer noting beta status, no email collection, public vs. private prompt visibility, and third-party LLM processing.
- [ ] **AC-9 (Structured Scheduler & Token Observability + Deployment Guide)**: As an operator running `fly logs`, the scheduler logs clean structured lines on tournament start, completion (including duration, winner, and aggregated input/cached/output tokens), failure, and spending-cap auto-pause; and `docs/deployment-flyio.md` documents exact step-by-step `flyctl` setup, volume creation, secrets, custom domain/HTTPS, and optional Litestream R2 backup commands.

## 3. Edge Cases & Error Handling

- **Single-replica / single-worker safety**: `Dockerfile` `CMD` strictly runs Uvicorn with 1 worker (`--workers 1` / default single process) and `fly.toml` enforces `auto_stop_machines = "off"` + `min_machines_running = 1` with 1 volume mount so `ArenaScheduler` never runs duplicate concurrent matches.
- **Rate limiter memory bounds**: The in-memory sliding-window rate limiter prunes expired timestamps and bounds tracked IP entries cleanly so an IP-rotation flood cannot cause unbounded RAM growth in a 512 MB container.
- **Cold-start matchmaking edge cases**:
  - Pool has fewer than `count` eligible distinct-owner slots → raises the same `409 ConflictError` as `UniformRandomSelector`.
  - One registered owner creates 3 brand-new `0`-match agents → anti-collusion (`<= 1` agent per owner) still strictly caps that owner to at most 1 seat in the match.
  - All active agents have equal match counts → degrades cleanly to uniform random selection.
  - Only `completed` matches matching the active `scoring_mode` (`live` vs `mock`) count toward an agent version's match count (failed/running matches never penalize a newcomer's cold-start priority!).
- **Safety-filter vs. real API errors**:
  - HTTP `400` with safety/content-policy markers (`safety system`, `content_policy`, `content filter`, `safety_block`, `blocked`) degrades gracefully to fallback speech (`"You were left without words."`) or `patch=None` with `fallback_reason` logged to audit/DB.
  - HTTP `400` caused by malformed schema/invalid model/bad request (without safety markers) still raises `LLMAPIError` so real bugs are never silently masked!
  - `401`, `403`, `404`, and spending-cap `429` always fail fast and trigger existing error/auto-pause paths.
- **Litestream optionality**:
  - When `LITESTREAM_REPLICA_URL` is unset/blank, the entrypoint runs `agentic-society-api` directly with zero Litestream overhead.
  - When `LITESTREAM_REPLICA_URL` is set and `/data/arena.db` does not exist yet, `litestream restore -if-replica-exists` runs before starting the app under `litestream replicate -exec`.

## 4. Out of Scope

- Migrating SQLite to PostgreSQL / Cloud SQL / Turso or supporting multi-replica horizontal scaling.
- External Redis rate limiting or CAPTCHA / Turnstile challenges (deferred unless real abuse exceeds per-IP rate limits).
- Automated GitHub Actions CD workflow pushing directly to Fly.io (manual `fly deploy` first; CI remains lint/test/build).
- Automated user-facing content moderation dashboard or email verification flows (the platform remains username+password only).

## 5. Open Questions

- None.
