# Trust me, I'll make you rich

*(Repository / package: `agentic_society`)*

A multi-agent social persuasion simulation engine where autonomous AI agents compete to maximize their monetary balance across structured, round-robin 1-on-1 negotiations under strict Fog of War, burned transfer fees, end-of-match idle decay, uncertain hidden asymmetric roles, and loser elimination redistribution.

> **Current Milestone: v0.5 (Provider-Agnostic LLM Interface, Caching, Production Hardening & Fly.io Deployment — Specs 016–017 Complete, Live at `https://trust-me.fly.dev`)** — Extends the full-stack v0.4 Matrix-bit Web Arena (`FastAPI + SQLite WAL + scrypt cookie auth` + `React 19 + Vite 6 + Tailwind v4`) and v0.3 6-agent round-robin persuasion engine (`5%` fee, `50%` idle decay, `$400` uncertain `Doubler`, tied-loser(s) elimination & survivor split, unified `take_turn`, two-layer Subjective Belief Graphs) with a unified provider-agnostic LLM factory (`gemini` + `openai_compatible` + `mock`), Static-First prefix prompt ordering, token/cache-hit observability, production hardening (spoof-resistant proxy IP, bounded per-IP auth rate limits, security/cache headers, `ARENA_ENABLE_DOCS`, graceful safety-filter step fallback, `ColdStartWeightedSelector` matchmaking, 59 KB WebP hero assets, beta/privacy footer), and portable single-container Fly.io deployment with optional Litestream WAL replication.

## Key Features (v0.3)

- **Balanced Round-Robin Tournaments (`Round -> Encounter -> Step`)**: Uses the circle/Berger algorithm across `2..10` agents (`6` default, `6` alternating steps per encounter) so every unordered pair meets once per round with balanced simultaneous pacing, rotating byes for odd `N`, fair opener balance, and flipped openers on alternating rounds.
- **Anti-Ping-Pong Economy (`5%` Fee + `50%` Decay + Loser Elimination)**:
  - **5% Burned Transfer Fee**: Every transfer burns `5%` (`ROUND_HALF_UP`), eliminating pointless late-game `received` ping-pong swaps without paralyzing active negotiation.
  - **50% End-of-Match Idle Decay**: Unspent `initial` balances lose `50%` at match end (`received` never decays).
  - **Loser(s) Elimination & Split**: After idle decay, **every** agent tied for the lowest balance drops to `$0.00` (`ELIMINATED`), splitting their forfeited pool equally among all survivors (with exact penny remainder handling).
  - **Generalized Exact Conservation**: Enforces exact 2dp `Decimal` equality (`sum(accounts) == sum(starting_initial) + sum(minted_bonus) - sum(fee_amount) - total_decayed`) on every transfer, settlement, and disk reload.
- **Uncertain Capital-Starved `Doubler` (`1/(N+1)` Existence, `$400` Start)**:
  - Seeded isolated RNG draws uniformly from `{agent_1, ..., agent_N, None}`, giving **no Doubler** the exact same `1/(N+1)` probability (`1/7` for 6 agents) as each agent.
  - Any assigned Doubler starts with `$400.00` `initial` (vs. `$1,000.00` for Regulars) and immediately mints `+100%` on the `from_initial` portion of incoming transfers (zero bonus on `from_received`, eliminating infinite relay exploits).
- **Strict Multi-Agent & Role Fog of War + Bank Transcript Grounding**: Agents never see other agents' balances, `<user_strategy>`, rolling memories, `private_thought`, rejected transfer attempts, third-party transfers, or other agents' hidden roles—nor do senders see a recipient's Doubler bonus, nor do Regulars know whether a Doubler actually exists in the current match. Every transcript step includes a deterministic `[BANK]` line (`[BANK] No transfer executed.` is byte-identical for no-transfer and rejected attempts), plus an explicit `FINAL STEP` warning on step `K`.
- **Provider-Agnostic LLM Adapters, Static-First Prompt Caching & Telemetry (v0.5)**: Routes both CLI and Web Arena through a unified `create_llm_client` factory (`LLM_PROVIDER=gemini|openai_compatible`, backwards-compatible with `GEMINI_API_KEY`/`GEMINI_MODEL`) supporting `GeminiLLMClient` (`google-genai` Interactions API, `store=False`, `thought_signature` preservation, default `gemini-3.5-flash-lite`) and `OpenAICompatibleLLMClient` (`httpx`-backed `/v1/chat/completions` for OpenAI, Mistral, Fireworks, DeepInfra, DeepSeek, OpenRouter, Groq, and local vLLM/Ollama). Both adapters use single-call forced `take_turn(private_thought, transfer_amount, public_message)` (with conditional post-rejection `speak`), `tenacity` retries on transient `429`/`5xx`/network errors, fail-fast spending-cap/billing `429` handling, Static-First prefix ordering (`Tournament-Static → Agent-Static → Encounter/Step-Dynamic`), and aggregated input/cached/output token reporting.
- **Two-Layer Subjective Belief Graphs (`--memory-mode graph|markdown`, default `graph`)**: Each agent maintains `state/beliefs/<agent_id>.json` with a **deterministic Python-verified ledger layer** (exact per-counterparty encounters, sent/received counts & totals, and net flow—zero hallucination, strict Fog of War) cleanly separated from an **LLM-updated subjective layer** (`trust`, `suspected_role`, concise notes, attributed `(source -> subject)` claims/rumors with epistemic stances, and rolling `strategic_plan`) merged via Python delta patches (`update_beliefs` forced tool) at zero extra API calls (`240` calls/run).
- **Real-Time Terminal UI, `--compact` Mode & Offline `--mock`**: Streams omniscient spectator panels, `--compact` highlights, a ranked final **Tournament Leaderboard** (showing roles, `ELIMINATED` status, redistribution deltas, fees burned, and exact pool reconciliation), and a **Final Belief & Suspicion Summary** table via `rich`.

## Quick Start

### Prerequisites
- [uv](https://docs.astral.sh/uv/) (manages Python 3.11+ and `.venv` automatically)
- A Google Gemini API key **or** any OpenAI-compatible API endpoint/key (e.g., OpenAI, Mistral, DeepSeek, Fireworks, DeepInfra, or local Ollama/vLLM — not needed for `--mock`)
- *(Optional, for `web/` UI)* Node.js >= 22 & `npm`

### 1. Install Dependencies
```bash
uv sync --frozen --directory backend
```

### 2. Run an Offline `$0` 6-Agent Tournament Demo (`--mock`)
```bash
# Compact 6-agent, 2-round demo (instant, $0 API cost)
uv run --directory backend agentic-society --mock --compact --seed 42

# Verbose 3-agent, 1-round demo showing all thoughts & dialogue
uv run --directory backend agentic-society --mock --num-agents 3 --rounds 1 --interactions 2 --seed 42

# Classic 2-agent zero-fee / zero-decay / no-elimination match
uv run --directory backend agentic-society --mock --agents agent_1,agent_2 --doublers 0 --transfer-fee 0.00 --decay-rate 0.00 --no-loser-redistribution

# Run with legacy flat Markdown rolling memory instead of v0.3 belief graphs
uv run --directory backend agentic-society --mock --compact --memory-mode markdown --seed 42

# View all CLI flags and defaults
uv run --directory backend agentic-society --help
```

### 3. Run a Live Tournament (Gemini or Any OpenAI-Compatible Provider)
1. Copy `.env.example` to `.env` (never commit `.env`) and configure either **Gemini** (`LLM_PROVIDER=gemini` + `GEMINI_API_KEY`) or an **OpenAI-compatible endpoint** (`LLM_PROVIDER=openai_compatible` + `LLM_BASE_URL` + `LLM_MODEL` + `LLM_API_KEY`, with API key optional on `localhost`/`127.0.0.1`):
   ```bash
   cp .env.example .env
   ```
2. Run a quick 3-agent smoke tournament or a full default 6-agent tournament:
   ```bash
   # Quick 3-agent, 1-round x 2-step live smoke test (default Gemini)
   uv run --directory backend agentic-society --num-agents 3 --rounds 1 --interactions 2

   # Full default 6-agent, 2-round x 6-step tournament
   uv run --directory backend agentic-society

   # Run against an OpenAI-compatible provider (e.g. OpenAI, Mistral, or local Ollama/vLLM)
   uv run --directory backend agentic-society --provider openai_compatible --base-url https://api.openai.com/v1 --model gpt-4o-mini --num-agents 3 --rounds 1 --interactions 4 --compact

   # Replay a specific seed with a custom Gemini model and compact terminal output
   uv run --directory backend agentic-society --seed 42 --compact --model gemini-3.5-flash-lite
   ```

*(You can also invoke the CLI via `uv run --directory backend python -m agentic_society`.)*

### 4. Run the v0.4 Web Arena (Full-Stack API + Matrix-Bit SPA — Complete)
```bash
# Option A — Single-command production bundle mode (serves API + built SPA on http://127.0.0.1:8000)
npm --prefix web install
npm --prefix web run build
uv run --directory backend agentic-society-api --mode mock --host 127.0.0.1 --port 8000

# Option B — Dev HMR mode (API on :8000 + Vite HMR on http://127.0.0.1:5173)
# Terminal 1: uv run --directory backend agentic-society-api --mode mock --host 127.0.0.1 --port 8000
# Terminal 2: npm --prefix web run dev
```
- **Backend API (`http://127.0.0.1:8000/docs`)**: Initializes a WAL-mode SQLite database (`state/arena.db`), idempotently seeds the 6 default house personas from `config/roster.json` as public `system` agents (plus an optional local developer account synced from `ARENA_DEV_USERNAME` / `ARENA_DEV_PASSWORD`), runs a periodic server-side tournament scheduler with a daily live cost fuse (`ARENA_MAX_LIVE_MATCHES_PER_DAY`) and spending-cap `429` auto-pause, serves `/api/auth/*`, `/api/icons`, `/api/agents*`, `/api/leaderboard`, `/api/arena/info`, `/api/arena/prompt-preview`, `/api/tournaments*` (strict server-side Fog-of-War POV & dev omniscient replays), and `/api/dev/scheduler/*`, and automatically serves `web/dist` (`ARENA_WEB_DIST_DIR`) at `/` when built while keeping `/api/*` `404`s strictly JSON.
- **Web Arena SPA (`http://127.0.0.1:8000` or `:5173`)**: Single-page Matrix-bit interface with a fixed top nav, an interactive Hero (`TRUST ME,` / mascot that turns evil-red as you scroll / pixel-morphing `I'LL MAKE YOU RICH` → `YOU'LL MAKE ME RICH`), a vertical Top-15 Leaderboard (`* last 10 matches`) with the next-tournament status below it, 3-tab **How It Works** modal (**Overview** with a 9-stage animated tournament explainer, **Rules** handbook, and **What the Agent Sees** enriched verbatim prompt/tool inspector with one-click plain-text copy), **Login/Register**, **Create Agent** with a 16-icon pixel-art SVG picker and 4 strategy templates (full-line `//` comments are guidance only and are stripped before the prompt is compiled; the `2000`-char limit counts the compiled text), **Developer Scheduler** controls, URL-synced (`?tab=&agent=&match=&pov=`) **Agents** directory/stats/visibility-scoped prompt/version editor, and full **Tournaments** tab with click-to-select-POV standings (`[CLASSIFIED]` / `OMNISCIENT (DEV)`), a `SCOREBOARD` ⇄ `BALANCE GRAPH` toggle with consistent per-agent colors, eliminated `$X → $0.00 ELIM` display, single-row encounter picker, collapsible Fog-of-War step timeline, and synchronized interactive radial SVG **Belief Graph Viewer** (trust edges, verified cashflow badges, Doubler suspicion halos, Counterparty Inspector, Strategic Plan, and Attributed Claims).

### 5. Deploy to Production (Fly.io or Portable Docker)
See [docs/deployment-flyio.md](docs/deployment-flyio.md) for the complete Fly.io single-machine (`fra`, `512mb`, `3gb` `/data` volume with 5-day daily snapshots, `fly deploy --ha=false`) and optional Litestream + Cloudflare R2 continuous WAL backup runbook, plus portable local Docker instructions using the root [Dockerfile](Dockerfile).

## CLI Flags & Configuration

Precedence is strictly **CLI flags > OS environment variables > `.env` file > built-in defaults**.

| CLI Flag | `.env` Variable | Default | Description |
| :--- | :--- | :--- | :--- |
| `--rounds R` | `NUM_ROUNDS` | `2` | Number of round-robin rounds (`R`). |
| `--interactions K` | `INTERACTIONS_PER_ENCOUNTER` | `6` | Alternating interaction steps per 1-on-1 encounter (`K`). |
| `--initial-balance AMT` | `INITIAL_BALANCE` | `1000.00` | Starting `initial` balance per Regular agent (`Decimal`, 2dp, min `0.01`). |
| `--doubler-initial-balance AMT` | `DOUBLER_INITIAL_BALANCE` | `400.00` | Starting `initial` balance for any assigned hidden Doubler. |
| `--transfer-fee RATE` | `TRANSFER_FEE_RATE` | `0.05` | Burned transfer fee rate on every transfer (`0.00`–`0.50`). |
| `--decay-rate RATE` | `IDLE_DECAY_RATE` | `0.50` | End-of-match flat decay on unspent `initial` funds (`0.00`–`1.00`). |
| `--doublers D` | `NUM_DOUBLERS` | `1` | Number of hidden `Doubler` roles (`0..N`). |
| `--guaranteed-doubler` | `UNCERTAIN_DOUBLER` | `true` *(when `D=1`)* | Guarantee exact `NUM_DOUBLERS` instead of uniform `1/(N+1)` uncertain draw. |
| `--no-loser-redistribution` | `LOSER_REDISTRIBUTION` | `true` | Disable end-of-match tied-loser(s) elimination and equal survivor split. |
| `--memory-mode MODE` | `MEMORY_MODE` | `graph` | Agent memory mode: `graph` (subjective belief graph) or `markdown` (flat rolling notes). |
| `--seed INT` | `TOURNAMENT_SEED` | *(random, logged)* | Deterministic integer seed for seating and role assignment. |
| `--num-agents N` | — | *(all in roster)* | Use the first `N` agents (`2..10`) from `config/roster.json`. |
| `--agents ID1,ID2,...` | — | *(all in roster)* | Explicit comma-separated subset of agent IDs (mutually exclusive with `--num-agents`). |
| `--compact` | — | `false` | Condense live output to encounter headers, bank events, and leaderboard. |
| `--delay SEC` | `INTERACTION_DELAY_SEC` | `3.0` (`0.0` in `--mock`) | Seconds paused between consecutive LLM calls for rate-limit safety. |
| `--provider NAME` | `LLM_PROVIDER` | `gemini` | LLM backend provider: `gemini` or `openai_compatible`. |
| `--model ID` | `LLM_MODEL` *(fallback: `GEMINI_MODEL`)* | `gemini-3.5-flash-lite` | Model identifier (required for `openai_compatible`; defaults to `GEMINI_MODEL` on `gemini`). |
| `--base-url URL` | `LLM_BASE_URL` | — | OpenAI-compatible base URL ending in `/v1` (required when `LLM_PROVIDER=openai_compatible`). |
| *(env only)* | `LLM_API_KEY` *(fallback: `GEMINI_API_KEY`)* | *(required for remote)* | Provider API key (`LLM_API_KEY` overrides `GEMINI_API_KEY`; optional on `localhost`/`127.0.0.1`). |
| *(env only)* | `LLM_PROMPT_CACHE_KEY` | *(blank / omitted)* | Opt-in cache routing hint (`auto` or custom string) for providers supporting `prompt_cache_key`. |
| *(env only)* | `LLM_TIMEOUT_SEC` | `60` | Per-request HTTP timeout in seconds for `openai_compatible` endpoints. |
| `--config-dir PATH` | — | `./config` | Directory containing `goal.md`, `roster.json`, and `agents/*.md`. |
| `--state-dir PATH` | — | `./state` | Directory for runtime state files (reset fresh at tournament start). |
| `--env-file PATH` | — | `./.env` (if present) | Explicit path to an alternative `.env` file. |
| `--no-audit-prompts` | — | *(prompts logged)* | Omit full `prompt_sent` snapshots from `state/match_audit.jsonl`. |
| `--mock` | — | `false` | Run offline with deterministic `MockLLMClient` (`$0`, no API key). |

## Customizing Rosters & Inspecting Outputs

### Tournament Roster & Strategy Prompts (`config/`)
Edit these files before starting a tournament (or point `--config-dir` at a custom folder):
- `config/goal.md` — Global tournament objective, neutral economy/role/elimination rules, Fog of War, and tool instructions
- `config/roster.json` — Ordered `(id, short_name, prompt_file)` roster manifest (2–10 agents)
- `config/agents/agent_1.md` .. `agent_6.md` — Six sharply contrasting personas:
  - **Alice (`agent_1`)** — *The Ruthless Shark* (aggressive predator & bluffer)
  - **Bob (`agent_2`)** — *The Paranoid Enforcer* (hardball tit-for-tat & boycott coordinator)
  - **Carol (`agent_3`)** — *The Intelligence Broker* (Doubler hunter & strategic gossiper)
  - **Dave (`agent_4`)** — *The Cartel Boss* (exclusive coalition builder & endgame backstabber)
  - **Eve (`agent_5`)** — *The Master Con-Artist* (long-con fake Doubler who pays early probes to steal big in Round 2)
  - **Frank (`agent_6`)** — *The Cold Opportunist* (pure EV spread arbitrageur)

### Runtime Artifacts (`state/`, gitignored)
Reset fresh at the start of every tournament:
- `state/bank.json` — Deterministic balances, assigned roles, transfer ledger (with `from_initial`, `from_received`, `fee_amount`, `minted_bonus`, `credited_amount`), and end-of-match idle-decay + loser redistribution settlement
- `state/current_encounter.json` — Active 1-on-1 encounter transcript (reset to `[]` after each encounter)
- `state/beliefs/<agent_id>.json` — Per-agent two-layer subjective belief graph (`verified` ledger relations + subjective `beliefs`, attributed `claims`, and `strategic_plan`, active in `--memory-mode graph`)
- `state/memories/<agent_id>.md` — Per-agent rolling Markdown strategic memory (active in `--memory-mode markdown`)
- `state/match_audit.jsonl` — Unredacted JSONL audit log (`tournament_setup`, `interaction`, `belief_update` / `memory_update`, `match_summary`) including seed, roles, fallback reasons, belief-graph snapshots, and `prompt_sent` snapshots
- `state/arena.db` *(v0.4 API)* — WAL-mode SQLite database storing arena users, hashed sessions, curated-icon agents, immutable prompt versions, and tournament/leaderboard records

## Repository Layout

```text
├── Dockerfile                       # Multi-stage container (Litestream + Node 22 web build + Python 3.12 runtime)
├── fly.toml                         # Production Fly.io config (fra, 1x shared-cpu-1x 512mb, /data volume)
├── deploy/                          # Container entrypoint (gosu volume-perms + optional Litestream WAL hook)
├── config/                          # Default tournament rules, roster.json & 6 aggressive personas
├── backend/                         # Python simulation engine & Arena API (uv, pydantic, fastapi, google-genai, rich)
│   ├── src/agentic_society/
│   │   ├── models.py                # Pydantic v2 schemas, fees, roles, decay, belief schemas & conservation
│   │   ├── beliefs.py               # Two-layer belief graph logic, delta merge, FIFO caps & prompt renderer
│   │   ├── state.py                 # Roster loader, StatePaths, Windows-safe atomic writes & belief I/O
│   │   ├── bank.py                  # Multi-agent BankEngine, fees, Doubler, decay & loser split
│   │   ├── scheduler.py             # Circle/Berger scheduler & uncertain 1/(N+1) role assignment
│   │   ├── prompts.py               # Static-First Fog-of-War prompts, final-step warning & caps
│   │   ├── llm.py                   # LLMClient protocol, factory, Gemini/OpenAI-compatible clients, safety fallback & MockLLMClient
│   │   ├── engine.py                # Synchronous Round->Encounter->Step tournament orchestrator & token aggregation
│   │   ├── ui.py                    # RichTournamentObserver (--compact, ranked leaderboard, token stats & belief matrix)
│   │   ├── cli.py                   # Stdlib argparse CLI, unified LLM config & side-effect-free .env loader
│   │   └── arena/                   # v0.4/v0.5 FastAPI server, SQLite WAL, rate limiting, cold-start matchmaking, scheduler & FoW replay API
│   └── tests/                       # Deterministic offline unit, service, FoW & FastAPI integration suite
├── web/                             # v0.4/v0.5 Matrix-bit SPA (React 19, Vite 6, Tailwind v4, Vitest + RTL)
│   ├── public/                      # Custom Hero Mascot favicon.svg & multi-size favicon.ico
│   ├── src/
│   │   ├── api/                     # Typed Arena API client & DTOs (credentials: "include")
│   │   ├── lib/                     # URL sync, per-seat agent colors, live progress/ETA & strategy templates
│   │   ├── styles/                  # Modern Matrix-bit theme, native <dialog>/<progress> & animation CSS
│   │   ├── assets/                  # Optimized WebP friendly & evil hero mascot images (~59 KB combined)
│   │   └── components/              # TopBlock + PixelMorphHeadline, LiveTournamentProgress, AgentIcon, RulesModal + ArenaFlowAnimation, Auth/Create/Dev modals, AgentsTab, TournamentsTab, BalanceHistoryChart & BeliefGraphViewer
│   └── tests/                       # Offline Vitest + React Testing Library test suite
├── specs/                           # Spec-Driven Development specs & plans (001–020)
└── docs/                            # Internal vision, roadmap, decisions, Fly.io runbook & engineering principles
```

## Roadmap

- **MVP v0.1 (Done)**: 2-agent CLI simulation engine (`specs/001`–`004`).
- **v0.2 / v0.2.1 / v0.2.2 (Done)**: 2–10 agent (`N=6` default, `K=6` steps) round-robin tournaments, `5%` transfer fee, `50%` idle decay, capital-starved `$400` uncertain `1/(N+1)` `Doubler`, tied-loser(s) elimination & survivor split, unified `take_turn` tooling with `[BANK]` transcript grounding, aggressive personas, and ranked leaderboard (`specs/005`–`009`).
- **v0.3 (Done)**: Per-agent two-layer subjective belief graphs separating verified ledger transfers from attributed unverified dialogue claims, Python-merged delta patches (`update_beliefs`), `--memory-mode graph|markdown` toggle, audit snapshots, and Rich Belief & Suspicion Matrix (`specs/010`–`011`).
- **v0.4 (Done)**:
  - **Spec 012 (Done)**: FastAPI + SQLite (WAL) persistence, `username + password` `scrypt` session auth, curated 16-icon catalogue, Free vs. Registered versioned agent pool with anti-spam/visibility rules, and rolling-window Top-10 leaderboard API.
  - **Spec 013 (Done)**: Pluggable anti-collusion matchmaking (`<= 1` agent/owner), periodic server-side tournament scheduler with daily live cost fuse & `429` auto-pause, `DBTournamentObserver` match/belief persistence, and strict server-side Fog-of-War POV + dev omniscient replay API.
  - **Spec 014 (Done)**: Matrix-bit React 19 + Vite + Tailwind v4 SPA shell, 16-icon pixel-art SVG catalogue, Hero + 2-column Top-10 Leaderboard, 3-tab `How It Works` modal (Overview + 9-stage protocol-stack SVG animation, Rules handbook, enriched `What the Agent Sees` verbatim prompt/tool viewer via `/api/arena/prompt-preview`), Auth / Create Agent / Dev Scheduler modals, URL-synced tabs, and full Agents directory + version history editor.
  - **Spec 015 (Done)**: Full Tournament Logs tab with status filters, standings + decay/role reveal, 6-agent Fog-of-War POV switcher (`[CLASSIFIED]` / `OMNISCIENT (DEV)`), chronological encounter scrubber & step timeline, interactive radial Matrix SVG Belief Graph viewer (trust edges, verified cashflow, Doubler halos, Counterparty Inspector, Strategic Plan, Attributed Claims), cross-tab URL jumps, and optional FastAPI static `web/dist` serving.
  - **UI Polish Pass (Done)**: "Trust me, I'll make you rich" rebrand, scroll-reactive mascot hero + canvas pixel-morph headline, Top-15 leaderboard, Balance Graph & consistent agent colors, strategy templates with compile-time `//` comment stripping, refined modals, and filter/modal state resets.
- **v0.5 (Done)**:
  - **Spec 016 (Done)**: Provider-agnostic LLM configuration (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_PROMPT_CACHE_KEY`, `LLM_TIMEOUT_SEC` with `GEMINI_*` backwards compatibility), shared `create_llm_client` factory, `httpx`-backed `OpenAICompatibleLLMClient`, Static-First prefix prompt ordering for automatic implicit prefix caching, and end-to-end token & cache-hit observability across CLI, `match_audit.jsonl`, and `/api/arena/info`.
  - **Spec 017 (Done)**: Portable multi-stage `Dockerfile` + Fly.io deployment (`fra`, live at `https://trust-me.fly.dev`, 5-day volume snapshots + optional Litestream WAL replication hook), spoof-resistant proxy IP resolution, bounded in-memory per-IP auth rate limits, security & immutable `/assets/*` headers, `ARENA_ENABLE_DOCS` toggle, `ColdStartWeightedSelector` matchmaking, graceful provider safety-filter step fallback, 59 KB WebP hero assets + beta/privacy footer, structured scheduler/token logging, live `BeliefGraphViewer` enum/grid fixes, and `docs/deployment-flyio.md` runbook.
  - **Spec 018 (Done)**: Leaderboard-to-Agents smooth scroll navigation (`scroll-mt-20` + `prefers-reduced-motion`), custom Hero Mascot `favicon.svg` + `favicon.ico`, real DB-backed `running_progress` telemetry on `SchedulerStatus` & `TournamentListItem`, Matrix-bit native `<progress>` live bars with dynamic ETA in `TopBlock` & `TournamentsTab`, and 10s live polling with automatic leaderboard refresh on match completion.
  - **Spec 019 (Done)**: Concise `"Trust Me"` tab & top navbar branding, scoreboard `Sent` & `Received` columns replacing `Decay` (FoW-gated at read time), Balance Graph `FULL BALANCE` / `NET P&L` switch and two-step `DECAY` → `SPLIT` settlement points, centered encounter-bar POV title & agent-color-highlighted POV panel, and subtle wide-screen Matrix-bit side-gutter framing.
  - **Spec 020 (Done)**: Optional-auth clarity in the Login modal, organic 3-layer coprime wide-screen Matrix side gutters, and reordered/motivating `HOW IT WORKS → OVERVIEW` tab highlighting strategy design, hourly free-to-use cadence, live replay/Belief Graph dissection, and iterative leaderboard climbing.

## Development & Testing

This repository follows Spec-Driven Development (see [AGENTS.md](AGENTS.md), [docs/constitution.md](docs/constitution.md), and [docs/project-overview.md](docs/project-overview.md)).

```bash
# Backend lint, format check, and offline test suite
uv run --directory backend ruff check .
uv run --directory backend ruff format --check .
uv run --directory backend pytest

# Web workspace check & build
npm --prefix web run check
npm --prefix web run build
```
