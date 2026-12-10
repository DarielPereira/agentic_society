# Plan 012: v0.4 Arena Persistence, Session Auth, Versioned Agent Pool & Rolling Leaderboard

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

We introduce a cohesive, isolated `agentic_society.arena` subpackage inside `backend/src/agentic_society/arena/` so all web persistence, auth, and HTTP concerns stay cleanly decoupled from the existing CLI simulation engine (`bank.py`, `beliefs.py`, `engine.py`, `llm.py`, `cli.py`).

### Key Architectural Choices & Low-Cost Alternatives Evaluated

1. **Web Framework — FastAPI + Uvicorn** *(added runtime deps: `fastapi`, `uvicorn`; dev dep: `httpx` for `TestClient`)*
   - *Why*: Native Pydantic v2 serialization/validation reuses our existing `pydantic>=2.10` dependency, gives clean OpenAPI schemas for the upcoming `web/` client (Specs 014–015), and supports SSE/async background tasks natively in Spec 013.
   - *Simpler alternative evaluated*: Raw `http.server` / Starlette without FastAPI — rejected because manual routing, validation, and OpenAPI schema handling would add fragile boilerplate.

2. **Database — Stdlib `sqlite3` in WAL Mode (Zero ORM)**
   - *Why*: Six compact relational tables (`users`, `sessions`, `agents`, `agent_versions`, `tournaments`, `tournament_participants`) are crystal clear in parameterized SQL with `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, and `COLLATE NOCASE` unique indexes. Zero Docker setup locally, instant `tmp_path` test isolation, and zero ORM/migration framework bloat.
   - *Alternative evaluated*: SQLAlchemy + Alembic / PostgreSQL — unnecessary overhead for single-node v0.4 arena scale; keeping SQL encapsulated inside `arena/db.py` & `arena/service.py` preserves a clean migration boundary if Postgres is ever needed later.

3. **Password Hashing & Sessions — Stdlib `hashlib.scrypt` + DB-Backed HTTP-Only Cookies**
   - *Why*: `hashlib.scrypt` is memory-hard (OWASP-recommended), built into Python's stdlib (zero native wheel / C-compiler risk on Windows, unlike `argon2-cffi` or deprecated `passlib`), and paired with `hmac.compare_digest` + `secrets.token_urlsafe(32)` (stored SHA-256 hashed in `sessions`). Server-side sessions support instant logout/revocation without JWT secret-rotation headaches.

4. **Exact Money & Rolling-Window Analytics in Python `Decimal`**
   - *Why*: SQLite `AVG()` uses IEEE-754 `float`. Storing balances as 2dp strings (`"1000.00"`) and computing rolling-window averages (`last M` completed tournaments matching `scoring_mode`, across versions of the same agent) in Python `Decimal` (`ROUND_HALF_UP` to `CENT`) guarantees exact parity with `bank.py` and deterministic tie-breaking.

5. **Client IP Rate-Limiting Hygiene**
   - *Why*: Default to `request.client.host`, only honoring `X-Forwarded-For` when `ARENA_TRUST_PROXY_HEADERS=true` is explicitly configured (preventing trivial header-spoofing bypasses on direct connections).

### Module Boundaries (`backend/src/agentic_society/arena/`)
- `config.py` — `ArenaConfig` loaded from env/`.env` (reusing `parse_dotenv`) with repo-root auto-detection and `state/arena.db` default path.
- `icons.py` — Curated 16-icon Matrix-bit catalogue (`ICON_CATALOGUE`, `VALID_ICON_IDS`, default house persona icon mapping).
- `models.py` — Strict Pydantic v2 request/response DTOs (`extra="forbid"` on request inputs).
- `db.py` — `ArenaDatabase` (WAL connection/transaction management, idempotent schema creation, idempotent 6-persona house seeding via `load_roster`, optional dev account bootstrap).
- `auth.py` — `scrypt` hashing/verification + `AuthService` (`register`, `login`, `logout`, `resolve_session`, expired session cleanup).
- `service.py` — `ArenaService` (Free/Registered creation with IP rate limit, active free-agent auto-retirement, max-3 active registered cap, immutable prompt versioning, status toggles, strict prompt/version visibility projection, rolling-window leaderboard, per-version stats, and `/api/arena/info`).
- `app.py` — FastAPI app factory (`create_app`), lifespan init/seeding, CORS, HTTP routes, cookie & error handling, and `agentic-society-api` Uvicorn entrypoint.

## 2. Affected Files

- `backend/`:
  - Modify: `backend/pyproject.toml` (add `fastapi`, `uvicorn`, dev `httpx`, `agentic-society-api` script), `backend/uv.lock`
  - Create:
    - `backend/src/agentic_society/arena/__init__.py`
    - `backend/src/agentic_society/arena/config.py`
    - `backend/src/agentic_society/arena/icons.py`
    - `backend/src/agentic_society/arena/models.py`
    - `backend/src/agentic_society/arena/db.py`
    - `backend/src/agentic_society/arena/auth.py`
    - `backend/src/agentic_society/arena/service.py`
    - `backend/src/agentic_society/arena/app.py`
  - Create tests:
    - `backend/tests/test_arena_config_icons.py`
    - `backend/tests/test_arena_db.py`
    - `backend/tests/test_arena_auth.py`
    - `backend/tests/test_arena_agents.py`
    - `backend/tests/test_arena_leaderboard.py`
    - `backend/tests/test_arena_api.py`
- Root:
  - Modify: `.env.example` (document `ARENA_*` env vars cleanly)
- `web/`:
  - None in Spec 012 (reserved for Specs 014–015).

## 3. TDD Test Strategy

All tests run 100% offline against isolated `tmp_path / "arena.db"` SQLite files and in-process FastAPI `TestClient` (zero network, zero real Gemini calls, zero shared state):

- `backend/tests/test_arena_config_icons.py`: Verifies `ArenaConfig` defaults, env/`.env` overrides, repo-root auto-detection, >=16 unique icon IDs, and house icon mapping validity.
- `backend/tests/test_arena_db.py`: Verifies WAL mode & foreign keys enabled, schema idempotency, idempotent seeding of all 6 house personas from `config/roster.json` (`tier="system"`, `v1` prompt matches `config/agents/*.md`), case-insensitive unique constraints on `users.username` & `agents.name`, and optional developer bootstrap (never duplicating on restart).
- `backend/tests/test_arena_auth.py`: Verifies `scrypt` password hashing (salted, never plaintext, constant-time verify), username/password validation, duplicate case-insensitive registration (`409`), invalid login (`401`), session creation/lookup/logout, and expired session rejection + cleanup.
- `backend/tests/test_arena_agents.py`: Verifies Free agent creation (immutable `v1`, per-IP 24h rate limit -> `429`, active free-agent pool cap auto-retiring oldest/most-played free agent), Registered agent creation (max 3 active -> `409`), prompt length & icon validation (`422`), immutable version creation (`POST /versions` owner-only, rejects no-op `400`, blocks free/system/non-owner `403`, leaves prior version intact), retirement & reactivation (respecting 3-active cap), and strict visibility isolation (list never leaks registered prompts; detail reveals registered prompt + per-version stats **only** to owner or developer, while free/system prompts are public to all).
- `backend/tests/test_arena_leaderboard.py`: Verifies empty-arena zero states, exclusion of `running`/`failed` tournaments, strict `live` vs `mock` scoring-mode isolation, rolling window (`last M` matches across multiple versions of an agent using exact `Decimal` math), per-version stats breakdown for owner/dev, `min_matches` threshold, `active_only` filter, deterministic tie-breakers, and `/api/arena/info` economy & live pool counts.
- `backend/tests/test_arena_api.py`: End-to-end FastAPI `TestClient` integration tests covering cookies (`HttpOnly`, `SameSite=lax`), auth flows, Free vs Registered agent flows, version editing, visibility checks across 3 distinct actors (anonymous, user A, user B, developer), IP rate-limit enforcement (ignoring spoofed `X-Forwarded-For` when `trust_proxy_headers=False`), leaderboard, and `/api/arena/info`.

## 4. Atomic Task Breakdown

- [ ] **T1**: Add `fastapi`, `uvicorn`, dev `httpx`, and `agentic-society-api` entrypoint in `backend/pyproject.toml` + `uv.lock`; document `ARENA_*` vars in `.env.example`; implement `arena/config.py` and `arena/icons.py` with unit tests (`AC-1`, `AC-3`, `AC-6`).
- [ ] **T2**: Implement `arena/db.py` (WAL SQLite schema, transactions, idempotent 6-persona house seeding, optional dev account bootstrap) with TDD tests (`AC-1`).
- [ ] **T3**: Implement `arena/auth.py` (`scrypt` hashing, DB-backed hashed session tokens, `AuthService` lifecycle & expiry cleanup) with TDD tests (`AC-2`).
- [ ] **T4**: Implement `arena/models.py` and agent-pool methods in `arena/service.py` (Free vs Registered creation, IP rate limit, active free-agent pool cap auto-retirement, max-3 active registered cap, immutable prompt versioning, status toggle, strict prompt/version visibility) with TDD tests (`AC-3`, `AC-4`).
- [ ] **T5**: Implement rolling-window leaderboard, per-version/all-time exact `Decimal` statistics, tournament history summary, and `get_arena_info` in `arena/service.py` with TDD tests (`AC-4`, `AC-5`).
- [ ] **T6**: Implement FastAPI `arena/app.py` (all `/api/*` routes, cookies, CORS, IP resolver, error mapping, lifespan, `agentic-society-api` CLI) with full `TestClient` integration tests and run full repo CI gates (`AC-1`–`AC-6`).

## 5. Recommended MCP Servers (Optional)

None needed — Spec 012 is purely local Python/SQLite/FastAPI work with zero external service integrations.
