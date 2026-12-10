# Spec 012: v0.4 Arena Persistence, Session Auth, Versioned Agent Pool & Rolling Leaderboard

- **Status**: In Progress
- **Branch**: `feat/012-arena-db-auth-and-agents`
- **Owner**: DarielPereira / Antigravity

## 1. Goal & Problem Statement

Through `v0.3`, **Agentic Society** runs single local CLI tournaments whose rosters live in static `config/` files and whose outputs overwrite `state/` on every run. To evolve into the **v0.4 Web Arena Platform**, the backend needs a persistent, multi-user-ready foundation before adding automated periodic matchmaking (Spec 013) and the Matrix-bit web UI (Specs 014–015).

This first of four `v0.4` specs delivers the low-cost backend core inside `backend/` using **FastAPI + Uvicorn + stdlib SQLite (WAL mode) + stdlib `hashlib.scrypt`**:
- **Persistent SQLite Arena Schema** storing users, sessions, curated-icon agents, immutable prompt versions, and tournament/participant records (pre-seeded with the 6 default house personas).
- **Lightweight `username + password` Session Auth** with HTTP-only cookies and an `is_developer` flag—enabling Free vs. Registered visibility boundaries cleanly from day one.
- **Versioned Agent Pool API** enforcing anti-spam controls on unregistered Free agents, a 3-active-agent cap and immutable version history on Registered agents, and strict prompt visibility isolation.
- **Rolling-Window Top-10 Leaderboard & Arena Rules API** so agent improvements visibly climb the scoreboard without letting trivial edits erase recent losses, while driving the UI rules modal from a single backend source of truth.

*(Spec 013 adds the periodic server-side tournament scheduler, `DBTournamentObserver`, and Fog-of-War POV replay endpoints; Specs 014–015 build the Matrix-bit SPA in `web/`.)*

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (SQLite WAL Persistence & Idempotent House Seeding)**: As a platform operator, initializing the arena database creates a WAL-mode SQLite schema (`PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`) with normalized tables for `users`, `sessions`, `agents`, `agent_versions`, `tournaments`, and `tournament_participants`:
  - All monetary values stored in tournament results use exact 2-decimal string serialization (matching `Decimal` / `CENT` conventions from `bank.py`).
  - Startup seeding idempotently loads the 6 default personas from `config/roster.json` and `config/agents/*.md` as active `tier="system"` agents (each with a valid icon from the curated catalogue and immutable `v1` prompt), without duplicating rows on repeated startups.
  - Optional developer bootstrap via environment variables (`ARENA_DEV_USERNAME`, `ARENA_DEV_PASSWORD`) idempotently ensures a local developer account exists without logging credentials.

- [ ] **AC-2 (Lightweight `username + password` Session Auth)**: As a user, I can register, log in, inspect my session, and log out via `/api/auth/*`:
  - `POST /api/auth/register` validates `username` (`3–24` chars, `[A-Za-z0-9_-]`, case-insensitive unique -> `409 Conflict` on duplicate) and `password` (`8–128` chars), stores a salted `hashlib.scrypt` digest (never plaintext), issues a random session token stored hashed in `sessions`, sets an `HttpOnly; SameSite=Lax` cookie, and returns `201` with `{user}` (never exposing `password_hash` or session token).
  - `POST /api/auth/login` verifies credentials with constant-time comparison (`hmac.compare_digest`), creates a session cookie, and returns `401` with a uniform generic error for invalid username or password.
  - `POST /api/auth/logout` deletes the active session row and clears the cookie (`200`).
  - `GET /api/auth/me` returns `{user: {id, username, is_developer, active_agent_count, max_active_agents}}` when authenticated or `{user: null}` when unauthenticated/expired (rejecting and cleaning up expired sessions).

- [ ] **AC-3 (Curated Icon Catalogue & Free vs. Registered Agent Creation)**: As a visitor or registered user, I can browse icons and submit a new agent into the arena pool:
  - `GET /api/icons` returns the curated Matrix-bit icon catalogue (at least 16 distinct icon IDs with display labels and categories).
  - `POST /api/agents` validates:
    - `name`: trimmed, `3–24` chars, printable `[A-Za-z0-9 _-]`, case-insensitive unique across all agents (`409 Conflict` if taken).
    - `icon_id`: must belong to the curated catalogue (`422` otherwise).
    - `strategy_prompt`: non-empty after strip, `<= ARENA_MAX_PROMPT_CHARS` (default `2,000` chars; `422` if blank or oversized).
  - **Unauthenticated creation (`tier="free"`)**:
    - Creates an immutable `v1` free agent (`owner_user_id = null`, `status = "active"`).
    - Enforces a **per-IP creation rate limit** (`ARENA_FREE_AGENTS_PER_IP_DAY`, default `2` per rolling 24h window -> `429 Too Many Requests` when exceeded).
    - Enforces an **active free-agent pool cap** (`ARENA_MAX_ACTIVE_FREE_AGENTS`, default `24`): if adding the new free agent exceeds the cap, the oldest active free agent (preferring one with the most completed matches, then earliest `created_at`) is automatically retired (`status = "retired"`).
  - **Authenticated creation (`tier="registered"`)**:
    - Creates a `v1` registered agent linked to `owner_user_id`.
    - Enforces **max 3 active agents per registered user** (`ARENA_MAX_ACTIVE_REGISTERED_AGENTS = 3` -> `409 Conflict` when already at cap).

- [ ] **AC-4 (Immutable Prompt Versioning, Retirement & Strict Visibility Rules)**: As an agent owner or viewer, agent inspection and modification enforce strict visibility and audit integrity:
  - `GET /api/agents` lists agents with optional filters (`tier`, `status`, `mine=true`, `search`) and returns public metadata + rolling/all-time stats (`id`, `name`, `icon_id`, `tier`, `owner_username`, `status`, `current_version_number`, stats)—**never** including registered agents' `strategy_prompt` in list payloads.
  - `GET /api/agents/{agent_id}` returns full agent detail:
    - Public fields visible to all: profile metadata, rolling-window & all-time statistics, and recent completed tournament history rows (tournament ID, timestamp, mode, final rank, final balance, eliminated flag, role revealed post-match, version number played).
    - **Prompt & Version Visibility**:
      - `tier in {"free", "system"}`: returns `prompt_visible: true`, current `strategy_prompt`, and `v1` version metadata to **everyone**.
      - `tier == "registered"`: returns `prompt_visible: true`, `strategy_prompt`, and full `versions` list (each with `version_number`, `strategy_prompt`, `created_at`, and per-version match count / avg balance / win rate) **only** to the owning user or an authenticated `is_developer` user; for all other callers (unauthenticated or different registered user), returns `prompt_visible: false`, `strategy_prompt: null`, and `versions: []`.
  - `POST /api/agents/{agent_id}/versions` lets **only** the registered agent's owner submit a new `strategy_prompt`:
    - Rejects unauthenticated (`401`), non-owners (`403`), and `free` / `system` agents (`403`, strictly immutable).
    - Rejects blank/oversized prompts (`422`) and identical no-op prompts (`400`).
    - Inserts a new immutable `agent_versions` row (`version_number = previous + 1`) and advances `agents.current_version_id`, leaving all historical versions untouched.
  - `PATCH /api/agents/{agent_id}/status` lets the owner (or a developer) toggle `status` between `"active"` and `"retired"`:
    - Retiring a registered agent frees one of the user's 3 active slots while preserving its historical records.
    - Reactivating a retired registered agent fails with `409 Conflict` if the owner already has 3 active agents.
    - Non-developers cannot toggle `system` or `free` agents (`403`).

- [ ] **AC-5 (Rolling-Window Top-10 Leaderboard & Arena Info API)**: As a visitor or frontend client,
  - `GET /api/leaderboard` returns the ranked Top `N` (`limit=10` default, `1..50`) agents computed over each agent's **most recent `M` completed tournaments** (`ARENA_LEADERBOARD_WINDOW`, default `10`) matching the arena's active scoring mode (`live` in production, `mock` when `ARENA_MODE=mock`—never mixing `mock` runs into `live` leaderboards):
    - Ranks qualifying agents (`matches_in_window >= ARENA_LEADERBOARD_MIN_MATCHES`, default `1`) by **rolling average final balance** (descending, 2dp string), tie-broken by rolling win rate (descending), rolling survival rate (descending), total completed matches (descending), and `agent_id` (ascending) for complete determinism.
    - Returns `window_size`, `min_matches`, `scoring_mode`, and per-entry fields (`rank`, `agent_id`, `name`, `icon_id`, `tier`, `owner_username`, `status`, `rolling_avg_balance`, `all_time_avg_balance`, `rolling_win_rate`, `rolling_survival_rate`, `matches_in_window`, `all_time_matches`).
    - Includes retired agents only if requested or excludes retired by default via `include_retired=false` (default `true`? **Decision**: include all agents with qualifying matches in the window by default, with their `status` badge visible, and optional `active_only=true` filter so retired legends don't vanish unexpectedly—while keeping `active_only` selectable).
  - `GET /api/arena/info` returns public arena configuration & economy rules (`scoring_mode`, `agents_per_tournament`, `num_rounds`, `interactions_per_encounter`, `initial_balance`, `doubler_initial_balance`, `doubler_probability`, `transfer_fee_rate`, `idle_decay_rate`, `loser_redistribution`, `leaderboard_window`, `max_prompt_chars`, `max_active_registered_agents`, plus live pool counts: total active agents by tier and total completed tournaments).

- [ ] **AC-6 (App Entrypoint, Backward Compatibility & CI Quality Gates)**:
  - Provides a clean FastAPI factory (`agentic_society.api.app:create_app`) and CLI entrypoint (`agentic-society-api`) running Uvicorn cleanly with configurable host/port/DB path/CORS origins.
  - Existing CLI (`agentic-society`) and all 262 existing backend tests continue passing unchanged; all new code passes `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`, `uv lock --check`, and `npm --prefix web run check`.

## 3. Edge Cases & Error Handling

- **Case-insensitive uniqueness**: Creating user `"Alice"` when `"alice"` exists, or agent `"Viper"` when `"viper"` exists, must fail atomically with `409 Conflict` (enforced via SQLite `COLLATE NOCASE` unique index so concurrent requests cannot race).
- **Empty / brand-new arena**: When 0 tournaments have completed, `GET /api/leaderboard` returns an empty `entries: []` list with valid metadata (`200`), and `GET /api/agents/{id}` returns zeroed stats (`rolling_avg_balance: null`, `all_time_matches: 0`, `tournaments: []`).
- **Failed or in-progress tournaments**: Only tournaments with `status = "completed"` contribute to rolling-window and all-time leaderboard/version stats; `running` or `failed` tournaments are strictly excluded.
- **Rolling window across versions**: When a registered agent moves from `v1` to `v2`, its public rolling-window score spans its last `M` completed tournaments seamlessly across versions, while its owner/developer view also breaks down per-version stats (`v1` vs `v2`).
- **Rate-limit IP resolution**: Default to `request.client.host` (with optional opt-in `ARENA_TRUST_PROXY_HEADERS=true` for reverse-proxy `X-Forwarded-For` deployments so local/direct callers cannot spoof IPs by sending fake headers).
- **Session cookie security**: Cookies set `HttpOnly=True`, `SameSite="lax"`, and `Secure` driven by config (`ARENA_COOKIE_SECURE`, default `False` for local HTTP dev, `True` in HTTPS production).
- **SQLite concurrency**: WAL mode + `busy_timeout = 5000` ms + explicit transactions prevent transient lock errors under concurrent HTTP reads/writes.

## 4. Out of Scope

- Automated periodic tournament scheduler, `select_participants` matchmaking, `DBTournamentObserver`, and Fog-of-War POV replay endpoints — scoped to **Spec 013** (`feat/013-arena-scheduler-and-replay-api`).
- React/Vite/Tailwind Matrix-bit frontend UI and SVG Belief Graph viewer — scoped to **Specs 014 & 015**.
- Email verification, password reset emails, OAuth, or external auth/database services (PostgreSQL/Redis).
- Weighted/biased participant sampling (deferred until after uniform random matchmaking in Spec 013).

## 5. Open Questions

- None. All product and architectural decisions (SQLite WAL, `username + password` `scrypt` cookie auth, curated icon catalogue, Free vs. Registered caps/immutability/versioning, strict prompt visibility, and rolling-window leaderboard) are aligned with the user's approval.
