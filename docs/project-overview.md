# Project Overview: Agentic Society (Multi-Agent Social Persuasion Platform)

- **Status**: Active
- **Last Updated**: 2026-12-08
- **Source Brief**: [docs/idea.md](idea.md)

> **Internal Living Document**: Unlike `README.md` (which targets external users and setup), this file captures the global vision, internal rationale, architecture summary, sequential MVP spec plan, and key decisions made over the life of the project. Keep it up to date whenever a meaningful product, scope, or architectural decision is made.

## 1. Vision & Final Goal

- **Problem**: Evaluating and competing on social-persuasion prompt strategies between autonomous AI agents requires strict determinism around scarce resources (money), verifiable information boundaries (fog of war), and repeatable observability—without heavy orchestration frameworks obscuring what each agent actually saw and decided.
- **End Goal (Full Platform)**: A competitive web platform where users write custom strategy prompts for AI agents and enter them into 6-to-10-agent tournaments running on a single standardized, low-cost model with prompts locked during matches. Agents compete across multi-cycle 1-on-1 round-robin negotiations to maximize their balance under fog of war, hidden asymmetric roles (e.g., a *Doubler* role whose received transfers double), and end-of-match idle decay on unspent initial funds—backed by per-agent subjective belief graphs, fog-of-war post-match replays, and a persistent global leaderboard.
- **MVP v0.1 Goal**: Build a CLI-first, single-process Python simulation engine for a 2-agent match (`agent_a` vs. `agent_b`) that proves the deterministic turn loop, exact bank enforcement, strict fog-of-war prompt filtering, orchestrator-controlled rolling memory, and live terminal observability.
- **Internal Context & Constraints**:
  - **Low-cost & lean**: Standard library + minimal dependencies (`google-genai`, `pydantic` v2, `rich`, `tenacity`); explicitly no LangChain, CrewAI, or AutoGen.
  - **Deterministic & testable**: All core logic must be testable offline at $0 API cost via a clean `LLMClient` protocol and deterministic mock client.
  - **Incremental evolution**: Keep the `initial` vs. `received` balance split and clean module boundaries in v0.1 so idle decay, hidden roles, belief graphs, and a web API/UI can layer on without rewrites.

## 2. Target Users & Core Use Cases

- **Primary Users**:
  - *MVP v0.1*: Developers and prompt strategists designing, running, and inspecting 2-agent persuasion matches locally from the terminal.
  - *Post-MVP*: Competitive users submitting locked strategy prompts into multi-agent tournaments and watching fog-of-war match replays.
- **Core Workflows**:
  1. **Configure & Run Tournament (v0.2)**: Edit `config/goal.md`, `config/roster.json`, `config/agents/*.md`, and `.env`/CLI flags (`--rounds`, `--interactions`, `--decay-rate`, `--doublers`, `--seed`, `--num-agents`/`--agents`, `--compact`), run a 2–10 agent tournament (live via Gemini or offline via `--mock`), and watch omniscient spectator panels, bank events, and the ranked final leaderboard stream in real time.
  2. **Audit & Iterate (v0.2)**: Inspect `state/bank.json`, `state/memories/<id>.md`, and `state/match_audit.jsonl` to verify multi-agent & role Fog-of-War integrity, generalized ledger conservation, idle-decay settlement, and strategy effectiveness.
  3. **Web Platform & Replay (Post-v0.2)**: Lock prompts into hosted multi-agent tournaments, add v0.3 subjective belief graphs, update a persistent global leaderboard, and replay matches with toggleable fog-of-war views in `web/`.

## 3. High-Level Architecture & Key Components

The repository uses a monorepo layout separating the Python simulation engine (`backend/`) from the future TypeScript web frontend (`web/`):

- **Backend / Simulation Engine (`backend/src/agentic_society/`)**:
  - Managed with `uv` on Python 3.11+ (synchronous execution loop for v0.1).
  - Module responsibilities:
    - `models.py` *(Spec 001, upgraded in Spec 005)* — Pydantic v2 schemas for dynamic 2–10 agent rosters (`AgentId` slug, `AgentProfile`), hidden roles (`AgentRole`: `regular` | `doubler`), transfer bucket/bonus breakdowns (`from_initial`, `from_received`, `minted_bonus`, `credited_amount`), end-of-match `IdleDecaySettlement`, generalized exact `Decimal` conservation (`BankState.verify_conservation`), turn interactions, audit events, and runtime config.
    - `state.py` *(Spec 001, upgraded in Spec 005)* — `load_roster` (`config/roster.json`), `normalize_agent_profiles`, multi-agent `StatePaths` (`state/memories/<id>.md`, `state/current_encounter.json`, stale memory cleanup), Windows-safe `atomic_write_text`, and `initialize_match_state`.
    - `bank.py` *(Spec 001, upgraded in Spec 005)* — Deterministic multi-agent `BankEngine` (`initial`-before-`received` deduction, immediate `initial`-only `Doubler` payout preventing relay exploits, `apply_idle_decay` with `ROUND_HALF_UP` cent rounding & double-settlement/post-settlement guards, exact conservation enforcement on writes & loads, atomic JSON persistence) and N-agent + role Fog-of-War-safe `render_agent_report`.
    - `scheduler.py` *(implemented in Spec 006)* — Pure circle/Berger round-robin encounter scheduler (`ScheduledEncounter`, `generate_round_robin_schedule` across `2..10` agents with balanced waves, odd-`N` rotating byes, and alternating round openers) plus isolated seeded `assign_roles`.
    - `prompts.py` *(Spec 002, upgraded in Spec 006)* — Multi-agent 5-section interaction & post-encounter reflection prompt assembly (`short_name (id)` labels, tournament roster/progress/decay context, confidential per-agent role briefings, strict N-agent + role Fog-of-War filtering, `<user_strategy>` neutralization) and linearly scaled `memory_limits_for_roster` + deterministic `enforce_memory_limits`.
    - `llm.py` *(Spec 002, upgraded in Spec 007)* — `LLMClient` protocol, `google-genai` Interactions API adapter (`store=False` with `thought_signature` preservation across tool follow-ups, default `gemini-3.5-flash-lite` via `GEMINI_MODEL`, `tenacity` exponential backoff on HTTP 429/5xx and connection errors), 2-tool forced function calling (`send_money` + `speak`, graceful `"You were left without words."` fallback on malformed model output), dynamic caller-supplied memory caps on `reflect_memory`, spectator-only `ToolEvent.minted_bonus`, and deterministic offline `MockLLMClient`.
    - `engine.py` *(Spec 003, upgraded in Spec 007)* — Synchronous multi-agent `Round → Encounter → Step` tournament orchestrator (`run_tournament`, `load_tournament_prompts`, typed `TournamentObserver` protocol, per-encounter memory reflection for active participants with N-scaled caps, `current_encounter.json` resets, end-of-match `apply_idle_decay` settlement, unredacted `match_audit.jsonl` with `tournament_setup` and `audit_prompts=True` default, and injectable step/reflection pacing; preserves legacy 2-agent `run_match` for backward-compatible unit tests).
    - `ui.py` *(Spec 004, upgraded in Spec 007)* — `RichTournamentObserver` implementing `TournamentObserver` with injectable `Console`, Windows-safe ASCII borders, omniscient startup banner (seed & assigned Doubler), verbose & `--compact` rendering, spectator Doubler bonus bank banners, protocol fallback warnings, markup-safe `[PRIVATE THOUGHT]`/`[PUBLIC MESSAGE]` panels, and deterministic ranked **Tournament Leaderboard** table (plus legacy `RichMatchObserver`).
    - `cli.py` / `__main__.py` *(Spec 004, upgraded in Spec 007)* — Stdlib `argparse` CLI (`agentic-society` console script & `python -m agentic_society`), pure-stdlib `.env` loader (`CLI > OS env > .env > defaults`) with v0.2 flags (`--rounds` / `NUM_ROUNDS`, `--interactions` / `INTERACTIONS_PER_ENCOUNTER`, `--decay-rate` / `IDLE_DECAY_RATE`, `--doublers` / `NUM_DOUBLERS`, `--seed` / `TOURNAMENT_SEED`, `--num-agents`, `--agents`, `--compact`, `--mock` with `0.0`s default delay), repo-root auto-detection, and clean error/interrupt exit handling.
- **File Contracts (`config/` & `state/`)**:
  - `config/` (version-controlled defaults, CLI-overridable): `goal.md`, `roster.json`, and 6 contrasting personas in `agents/agent_1.md`..`agent_6.md`.
  - `state/` (gitignored runtime artifacts, reset fresh at tournament start): `bank.json`, `current_encounter.json`, `memories/<id>.md`, `match_audit.jsonl`.
- **Key Security & Simulation Invariants**:
  - **Strict Fog of War**: Opponent `private_thought` fields and opponent **rejected** `send_money` attempts never appear in prompts sent to the other agent (interaction or reflection). Only succeeded transfers appear in opponent-visible history.
  - **Deterministic Bank Authority**: Agents have no `check_balance` tool (live status is injected deterministically each step) and cannot choose `sender`/`recipient` IDs (orchestrator-bound). `state/bank.json` is mutated exclusively via `send_money` and written atomically before the agent speaks.
  - **Memory Control**: Python overwrites `state/memory_{a|b}.md` after reflection (no file-write tool exposed to the LLM). Reflection receives previous memory, live bank summary, sanitized turn transcript, the agent's own `<user_strategy>`, and the agent's own turn `private_thought` (never the opponent's), with a 200-word prompt target and a deterministic Python safety cap (~300 words / 2,500 chars).
- **Web App (`web/`)**:
  - Scaffolding exists (`TypeScript`, `eslint`, `vitest`), intentionally untouched during MVP v0.1; reserved for v0.4 web platform UI.

## 4. Scope, Sequential MVP Specs & Roadmap

### MVP v0.1 Sequential Spec Plan

MVP v0.1 will be delivered through **4 sequential SDD specs**, each built with strict TDD (`sdd-specify` → `sdd-plan` → `sdd-implement` → `sdd-ship`) on its own feature branch:

| Order | Spec | Branch | Status | Scope & Key Deliverables | Acceptance Coverage |
| :---: | :--- | :--- | :--- | :--- | :--- |
| 1 | `specs/001-domain-models-and-bank/spec.md` | `feat/001-domain-models-and-bank` | Done | Pydantic v2 models (`bank.json`, `current_turn.json`, audit records, match settings), `Decimal` bank engine (`send_money`, `initial`-first deduction, atomic save), per-agent live bank report renderer, fresh state initialization, and gitignoring `state/`. | AC #2 (Bank Integrity & conservation) |
| 2 | `specs/002-prompts-and-llm-adapter/spec.md` | `feat/002-prompts-and-llm-adapter` | Done | 5-section interaction prompt builder with fog-of-war sanitization (hiding opponent `private_thought` and rejected `tool_event`s) & `<user_strategy>` framing, memory reflection prompt builder (with own strategy/thoughts + hard length cap), `LLMClient` protocol, `google-genai` Interactions API adapter (`send_money` + `speak`, `store=False`, `tenacity` 429 backoff, graceful fallback), and deterministic mock client. | AC #1 (Fog of War at prompt boundary) |
| 3 | `specs/003-match-engine-and-memory/spec.md` | `feat/003-match-engine-and-memory` | Done | Synchronous `T × K` turn loop (alternating opener, max 1 transfer attempt per step), ephemeral `current_turn.json` accumulation + turn-end reset to `[]`, end-of-turn rolling memory overwrite (`memory_a.md`, `memory_b.md`), unredacted `match_audit.jsonl` (`audit_prompts=True` default), typed `MatchObserver` protocol, and `INTERACTION_DELAY_SEC` pacing. | AC #1, #2, #3, #4 end-to-end |
| 4 | `specs/004-cli-observability-and-demo/spec.md` | `feat/004-cli-observability-and-demo` | Done | Stdlib `argparse` CLI + `.env` config + `--mock` mode (`0.0`s default delay, auto repo-root detection), `rich` live terminal panels (turn/step headers, bank event banners, distinct private thought vs. public message panels, memory-update indicators, final summary table), `.env.example` documentation, and contrasting default `config/` prompts (`goal.md`, `agent_a.md`, `agent_b.md`) that actively exercise transfers in v0.1. | End-to-end runnable CLI & observability |

### MVP v0.1 Acceptance Criteria
1. **Strict Fog of War**: Verified via `state/match_audit.jsonl` and automated prompt-inspection tests that Agent A's `private_thought` and rejected `send_money` attempts never appear in any prompt sent to Agent B (interaction or reflection), and vice versa.
2. **Bank Integrity**: `state/bank.json` is modified solely via `send_money`, rejects invalid/negative/sub-cent/overdraft amounts cleanly without crashing, deducts `initial` before `received`, and preserves exact total system money (`Decimal` equality) on every step.
3. **Ephemeral Turn Log**: `state/current_turn.json` accumulates steps `1..K` within a turn and resets cleanly to `[]` at the end of every turn.
4. **Rolling Memory Continuity**: On turn `t > 1`, each agent's reflection prompt includes turn `t-1`'s `memory_*.md` content and overwrites `memory_*.md` cleanly at turn end within the safety cap.

### v0.2 Sequential Spec Plan (Multi-Agent Tournament Mechanics)

v0.2 evolves the simulation engine from a 2-agent zero-sum match into a **2-to-10-agent (`N=6` default) round-robin tournament (`Round → Encounter → Step`)** with per-encounter rolling memory (scaled dynamically by `N`), **50% flat end-of-match idle decay** on unspent `initial` balances, and a hidden **`Doubler`** role (`initial`-bucket immediate doubling) — delivered across **3 sequential SDD specs**:

| Order | Spec | Branch | Status | Scope & Key Deliverables |
| :---: | :--- | :--- | :--- | :--- |
| 5 | `specs/005-multi-agent-ledger-roles-and-decay/spec.md` | `feat/005-multi-agent-ledger-roles-and-decay` | Done | Dynamic `2..10` agent `(id, short_name)` roster models & `config/roster.json` loader, `StatePaths` (`state/memories/<id>.md`), `AgentRole` (`regular`/`doubler`), exact `from_initial`/`from_received`/`minted_bonus`/`credited_amount` transfer ledger, immediate `initial`-only Doubler payout, end-of-match flat idle decay settlement (`0.50` default), generalized exact `Decimal` conservation invariant, and role/N-agent Fog-of-War-safe bank reports. |
| 6 | `specs/006-round-robin-scheduler-and-prompts/spec.md` | `feat/006-round-robin-scheduler-and-prompts` | Done | Deterministic Berger/circle round-robin encounter scheduler (`Round → Encounter → Step`, balanced ordering, alternating openers, odd-`N` byes), seeded hidden role assignment, multi-agent prompt assembly (`short_name (id)` framing, private role briefing, decay rule notice, dynamic memory target/cap scaling with `N`), and strict N-agent + role Fog of War across encounters. |
| 7 | `specs/007-tournament-engine-cli-and-demo/spec.md` | `feat/007-tournament-engine-cli-and-demo` | Done | Multi-agent `run_tournament` orchestrator (`Round → Encounter → Step` + per-encounter memory reflection + end-of-match decay settlement), multi-agent `MockLLMClient`, `rich` CLI upgrades (`--rounds`, `--num-agents`/`--agents`, `--decay-rate`, `--seed`, `--doublers`, `--compact`, final ranked leaderboard with role reveal & decay breakdown), and 6 default personas (`config/roster.json` + `config/agents/*.md`) + updated `config/goal.md`. |

### Post-v0.2 Roadmap (v0.3+)

| Milestone | Scope |
| :--- | :--- |
| **v0.3 — Subjective Belief Graphs** | Per-agent structured belief graphs distinguishing verified ledger transfers from unverified dialogue claims. |
| **v0.4 — Web Platform & Leaderboard** | Backend API, persistent database, authentication & locked strategy prompts, async match execution workers, `web/` UI with fog-of-war post-match replays, and persistent global leaderboard. |

### Explicit Non-Goals (Out of Scope for MVP v0.1)
- Web UI (`web/`), REST/WebSocket APIs, authentication, async workers, and databases.
- Idle decay formulas, hidden asymmetric roles, and >2-agent round-robin scheduling (only preserve the `initial`/`received` split in `bank.json` for clean v0.2 extension).
- Graph-based memory (flat Markdown rolling memory only in v0.1).
- Heavy orchestration frameworks (LangChain, CrewAI, AutoGen).

## 5. Key Decisions Log

| Date | Decision | Rationale | Spec / Context |
| :--- | :--- | :--- | :--- |
| 2026-12-04 | Build MVP v0.1 as a minimal-dependency Python engine inside `backend/src/` (keeping `config/` at repo root and gitignoring `state/`), with no agent frameworks | Aligns with the monorepo template (`backend/` + `web/`) and `docs/constitution.md` simplicity/low-cost rules; avoids future migration when `web/` is added. | Initial / `docs/idea.md` |
| 2026-12-04 | Hide `REJECTED` `send_money` tool events from the opponent in sanitized transcripts | Exposing failed transfer attempts or overdraft reasons to the counterparty leaks private balance and bluff intent, violating fog of war. | Initial / Fog-of-War hardening |
| 2026-12-04 | Use 2-tool forced function calling (`send_money` + `speak`, `mode="ANY"`) with max 1 transfer attempt per step instead of unconditional two-phase calls | Cuts LLM calls nearly in half on non-transfer steps (1 call instead of 2), preserves post-transfer deterministic feedback before speaking when a transfer occurs, validates speech via Pydantic, and avoids `tools + response_schema` friction. | Initial / Cost & reliability trade-off |
| 2026-12-04 | Use 2-decimal `Decimal` (min transfer `$0.01`) instead of raw IEEE-754 `float` for money | Guarantees exact conservation invariant (`sum == constant`), avoids floating-point drift (`0.1 + 0.2`), and blocks dust transfers (`$0.000001`). | Initial / Bank integrity |
| 2026-12-04 | Include an agent's own `<user_strategy>` and own turn `private_thought` in its memory reflection prompt (never opponent's), with a deterministic hard length safety cap (~300 words / 2,500 chars) | Improves strategic continuity across turns while protecting against opponent prompt-injection memory bloat. | Initial / Memory & security |
| 2026-12-04 | Introduce an `LLMClient` protocol, deterministic mock client (`--mock` CLI flag), stdlib `argparse`, and auditable prompt logging | Keeps unit/integration tests 100% deterministic and $0-cost per `docs/constitution.md`, enables offline UI smoke tests, and makes AC #1 verifiable directly from audit artifacts. | Initial / Testability & YAGNI |
| 2026-12-04 | Craft contrasting sample personas in default `config/agent_a.md` and `config/agent_b.md` | In v0.1's 2-player zero-sum game (before v0.2 idle decay/Doubler), strictly rational agents default to 0 transfers; contrasting demo personas exercise transfers, rejections, and memory updates during manual runs. | Initial / Game-theoretic note |
| 2026-12-04 | Split MVP v0.1 into 4 sequential specs (`001` models/bank → `002` prompts/LLM → `003` engine/memory → `004` CLI/observability/demo) | Keeps each spec cohesive, independently TDD-testable, and cleanly reviewable without over-fragmentation. | Initial / SDD roadmap |
| 2026-12-05 | Serialize monetary `Decimal` values in `state/bank.json` as fixed 2-decimal strings (`"1000.00"`) while accepting strings and valid numbers on read | Guarantees lossless decimal precision across Python and future TypeScript `web/` consumers without JSON float drift. | `specs/001-domain-models-and-bank` |
| 2026-12-05 | Rename starter Python package from `backend/src/app/` to `backend/src/agentic_society/` | Gives clean, self-documenting imports across all backend specs (`001`–`004`) and post-MVP milestones. | `specs/001-domain-models-and-bank` |
| 2026-12-05 | Default `MatchConfig.gemini_model` to `gemini-3.5-flash-lite` and use Gemini Interactions API with `store=False` | `gemini-2.5-flash` was deprecated Dec 1, 2026; `gemini-3.5-flash-lite` is the lowest-cost active model for prototyping (still env-overridable), and `store=False` avoids server-side retention for cleaner fog-of-war privacy. | `specs/002-prompts-and-llm-adapter` |
| 2026-12-05 | Degrade gracefully on model tool/speech protocol glitches (`"You were left without words."` + `fallback_reason` / preserve previous memory on blank reflection) | Prevents occasional LLM schema/tool hiccups from crashing an entire match while keeping audit logs transparent to reviewers; infra/auth/quota errors still fail loudly. | `specs/002-prompts-and-llm-adapter` |
| 2026-12-05 | Decouple `engine.py` from CLI rendering via a typed 5-hook `MatchObserver` protocol, default `audit_prompts=True`, and apply `INTERACTION_DELAY_SEC` pacing between reflection calls too | Keeps simulation core headless and testable (ready for both Spec 004 `rich` CLI and v0.4 WebSockets), makes Fog-of-War verification automatic in `match_audit.jsonl`, and prevents turn-end free-tier 429 bursts. | `specs/003-match-engine-and-memory` |
| 2026-12-05 | Default `--mock` delay to `0.0`s (overridable via `--delay`) and auto-detect repo root `..` for default `config/`/`state/`/`.env` when invoked from `backend/` | Makes zero-cost offline CLI demos instant and lets `uv run --directory backend agentic-society --mock` work out of the box without manual path flags. | `specs/004-cli-observability-and-demo` |
| 2026-12-05 | Use pure-stdlib `.env` parser (`parse_dotenv`) instead of adding `python-dotenv` | Zero extra dependency, avoids mutating global `os.environ`, and makes strict precedence (`CLI > OS env > .env > defaults`) cleanly unit-testable. | `specs/004-cli-observability-and-demo` |
| 2026-12-05 | Preserve `thought` steps (`thought_signature`) in stateless `store=False` tool follow-ups, retry Interactions API connection errors, and surface Gemini API errors cleanly in `cli.py` | Required by Gemini 3.5+ thinking models for stateless multi-step function calling (live-verified on `gemini-3.5-flash-lite`); prevents raw tracebacks on auth/quota/network failures. | `fix/preserve-thought-signatures` |
| 2026-12-08 | Use a 3-level `Round → Encounter → Step` tournament hierarchy (no separate "Cycles") with Berger/circle balanced ordering inside each round, sequential execution, and per-encounter memory reflection | Simpler mental model for users and LLMs, fair simultaneous pacing across all `N` agents, immediate memory freshness before the next opponent, and deterministic CLI/rate-limit behavior. | v0.2 design / `specs/005` |
| 2026-12-08 | Scale rolling memory cap linearly with counterparty count (`target = 150 + 50*(N-1)` words, `hard = 1.5x` words / `8*hard + 100` chars) and default to `N=6` agents | Preserves exact v0.1 caps at `N=2` (`200w` / `300w` / `2,500 chars`) while giving 6–10 agent rosters enough room to track multiple opponents at low token cost. | v0.2 design / `specs/006` |
| 2026-12-08 | Apply 50% flat end-of-match idle decay (`IDLE_DECAY_RATE = 0.50`, configurable `0.0–1.0`) on remaining `initial` balances only; `received` never decays | Strongly penalizes passive hoarding (`$1000 → $500`), rewards reciprocal exchange (`$1000`) and Doubler coalitions (`$1200+`), still punishes gullibility (`-$50` per `$100` scammed), and keeps arithmetic simple for Flash-Lite models. | v0.2 design / `specs/005` |
| 2026-12-08 | Doubler immediately doubles ONLY the `from_initial` portion of incoming transfers (`minted_bonus = from_initial`, `0` on `from_received`); senders never see recipient bonus/role in bank reports | Enables multi-round trust-probe transfers (`$100` probe then `$900` commit), mathematically eliminates exponential multi-agent relay exploits (`(N-1)*initial` ceiling), requires zero extra per-pair state, and preserves role Fog of War. | v0.2 design / `specs/005` |
| 2026-12-08 | Configure agent rosters as `(id, short_name)` pairs via `config/roster.json` + `config/agents/*.md` and split v0.2 into 3 sequential specs (`005` ledger/roles/decay → `006` scheduler/prompts → `007` engine/CLI/demo) | Gives LLMs and humans readable names (`Alice (agent_1)`) with immutable machine IDs, uses stdlib `json` + Pydantic with zero extra deps, and maintains atomic TDD PRs. | v0.2 design / `specs/005` |
| 2026-12-08 | Make the CLI terminal observer consistently omniscient (displaying assigned hidden Doubler(s) in the startup banner alongside private thoughts and live Doubler bonuses) and align v0.2 env vars to `NUM_ROUNDS` / `INTERACTIONS_PER_ENCOUNTER` | Keeps CLI developer/spectator UX consistent for debugging and analysis (leaving toggleable spectator Fog of War for v0.4 replays) and removes stale v0.1 "turn" naming from CLI configuration. | `specs/007-tournament-engine-cli-and-demo` |

## 6. Open Strategic Questions

- **v0.3 Belief Graph Schema**: Compact JSON/edge representation for separating verified ledger facts from unverified dialogue claims without bloating Flash-Lite context windows.
- **v0.4 Persistence & Stack**: Choice of database (SQLite vs. PostgreSQL) and async job queue when transitioning from CLI file-backed state to multi-user web tournaments.
