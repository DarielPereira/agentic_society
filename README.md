# Agentic Society

A multi-agent social persuasion simulation engine where autonomous AI agents compete to maximize their monetary balance across structured, round-robin 1-on-1 negotiations under strict Fog of War, end-of-match idle decay, and hidden asymmetric roles.

> **Current Milestone: v0.2 (Multi-Agent Tournament Mechanics)** — 2-to-10-agent (`N=6` default) synchronous round-robin tournament engine (`Round -> Encounter -> Step`) with deterministic `Decimal` banking, immediate `initial`-only `Doubler` payouts, 50% flat end-of-match idle decay, dynamic N-scaled rolling memory, strict Fog of War, and real-time `rich` terminal observability.

## Key Features (v0.2)

- **Balanced Round-Robin Tournaments (`Round -> Encounter -> Step`)**: Uses the circle/Berger algorithm across `2..10` agents (`6` default) so every unordered pair meets once per round with balanced simultaneous pacing, rotating byes for odd `N`, fair opener balance, and flipped openers on alternating rounds.
- **Deterministic Bank Engine & Idle Decay**: Enforces exact 2-decimal `Decimal` precision (min `$0.01`), deducts `initial` before `received`, settles configurable flat end-of-match idle decay on remaining `initial` funds (default **50%**; `received` never decays), and enforces exact generalized ledger conservation (`sum(accounts) == sum(starting_initial) + sum(minted_bonus) - total_decayed`) on every transfer, settlement, and disk reload.
- **Hidden Asymmetric Roles (`Doubler`)**: Seeded isolated RNG assigns hidden `Doubler` role(s) (`NUM_DOUBLERS=1` default). Incoming transfers to a `Doubler` immediately mint a `+100%` bonus strictly on the `from_initial` portion (zero bonus on `from_received`, eliminating infinite relay exploits while rewarding multi-round trust probes).
- **Strict Multi-Agent & Role Fog of War**: Agents never see other agents' balances, `<user_strategy>`, rolling memories, `private_thought`, rejected `send_money` attempts, third-party transfers, or other agents' hidden roles—nor do senders ever see a recipient's Doubler bonus.
- **Cost-Efficient Gemini Adapter & Dynamic Memory Caps**: Uses the `google-genai` Interactions API (`store=False`, `thought_signature` preservation, default `gemini-3.5-flash-lite`) with 2-tool forced function calling (`send_money` + `speak`), `tenacity` retries on HTTP 429/5xx & connection errors, graceful protocol fallbacks, and linearly scaled post-encounter memory caps (`200/300/2,500` at `N=2`; `400/600/4,900` at `N=6`).
- **Real-Time Terminal UI, `--compact` Mode & Offline `--mock`**: Streams omniscient spectator panels, `--compact` highlights, and a ranked final **Tournament Leaderboard** via `rich`, with a `$0` offline `--mock` mode for instant demos and CI.

## Quick Start

### Prerequisites
- [uv](https://docs.astral.sh/uv/) (manages Python 3.11+ and `.venv` automatically)
- A Google Gemini API key (only needed for live tournaments; not needed for `--mock`)
- *(Optional, for future `web/` UI)* Node.js >= 22 & `npm`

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

# Classic 2-agent zero-decay match using an explicit agent subset
uv run --directory backend agentic-society --mock --agents agent_1,agent_2 --doublers 0 --decay-rate 0.00

# View all CLI flags and defaults
uv run --directory backend agentic-society --help
```

### 3. Run a Live Gemini Tournament
1. Copy `.env.example` to `.env` (never commit `.env`) and set your `GEMINI_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Run a quick 3-agent smoke tournament or a full default 6-agent tournament:
   ```bash
   # Quick 3-agent, 1-round x 2-step live smoke test
   uv run --directory backend agentic-society --num-agents 3 --rounds 1 --interactions 2

   # Full default 6-agent, 2-round x 4-step tournament
   uv run --directory backend agentic-society

   # Replay a specific seed with a custom model and compact terminal output
   uv run --directory backend agentic-society --seed 42 --compact --model gemini-4-hydrogen
   ```

*(You can also invoke the CLI via `uv run --directory backend python -m agentic_society`.)*

## CLI Flags & Configuration

Precedence is strictly **CLI flags > OS environment variables > `.env` file > built-in defaults**.

| CLI Flag | `.env` Variable | Default | Description |
| :--- | :--- | :--- | :--- |
| `--rounds R` | `NUM_ROUNDS` | `2` | Number of round-robin rounds (`R`). |
| `--interactions K` | `INTERACTIONS_PER_ENCOUNTER` | `4` | Alternating interaction steps per 1-on-1 encounter (`K`). |
| `--initial-balance AMT` | `INITIAL_BALANCE` | `1000.00` | Starting `initial` balance per agent (`Decimal`, 2dp, min `0.01`). |
| `--decay-rate RATE` | `IDLE_DECAY_RATE` | `0.50` | End-of-match flat decay on unspent `initial` funds (`0.00`–`1.00`). |
| `--doublers D` | `NUM_DOUBLERS` | `1` | Number of hidden `Doubler` roles assigned (`0..N`). |
| `--seed INT` | `TOURNAMENT_SEED` | *(random, logged)* | Deterministic integer seed for seating and role assignment. |
| `--num-agents N` | — | *(all in roster)* | Use the first `N` agents (`2..10`) from `config/roster.json`. |
| `--agents ID1,ID2,...` | — | *(all in roster)* | Explicit comma-separated subset of agent IDs (mutually exclusive with `--num-agents`). |
| `--compact` | — | `false` | Condense live output to encounter headers, bank events, and leaderboard. |
| `--delay SEC` | `INTERACTION_DELAY_SEC` | `3.0` (`0.0` in `--mock`) | Seconds paused between consecutive LLM calls for rate-limit safety. |
| `--model ID` | `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model identifier (e.g., `gemini-3.5-flash-lite`, `gemini-4-hydrogen`). |
| `--config-dir PATH` | — | `./config` | Directory containing `goal.md`, `roster.json`, and `agents/*.md`. |
| `--state-dir PATH` | — | `./state` | Directory for runtime state files (reset fresh at tournament start). |
| `--env-file PATH` | — | `./.env` (if present) | Explicit path to an alternative `.env` file. |
| `--no-audit-prompts` | — | *(prompts logged)* | Omit full `prompt_sent` snapshots from `state/match_audit.jsonl`. |
| `--mock` | — | `false` | Run offline with deterministic `MockLLMClient` (`$0`, no API key). |
| *(env only)* | `GEMINI_API_KEY` | *(required in live mode)* | Gemini API key (read from OS env or `.env`). |

## Customizing Rosters & Inspecting Outputs

### Tournament Roster & Strategy Prompts (`config/`)
Edit these files before starting a tournament (or point `--config-dir` at a custom folder):
- `config/goal.md` — Global tournament objective, idle decay, Doubler mechanics, Fog of War, and tool rules
- `config/roster.json` — Ordered `(id, short_name, prompt_file)` roster manifest (2–10 agents)
- `config/agents/agent_1.md` .. `agent_6.md` — Six contrasting default personas (*Alice*, *Bob*, *Carol*, *Dave*, *Eve*, *Frank*)

### Runtime Artifacts (`state/`, gitignored)
Reset fresh at the start of every tournament:
- `state/bank.json` — Deterministic balances, assigned roles, transfer ledger (with `from_initial`, `from_received`, `minted_bonus`, `credited_amount`), and end-of-match idle-decay settlement
- `state/current_encounter.json` — Active 1-on-1 encounter transcript (reset to `[]` after each encounter)
- `state/memories/<agent_id>.md` — Per-agent rolling strategic memory overwritten after each encounter that agent participates in
- `state/match_audit.jsonl` — Unredacted JSONL audit log (`tournament_setup`, `interaction`, `memory_update`, `match_summary`) including seed, roles, fallback reasons, and `prompt_sent` snapshots

## Repository Layout

```text
├── config/                          # Default tournament rules, roster.json & 6 agent personas
├── backend/                         # Python simulation engine (uv, pydantic, google-genai, rich)
│   ├── src/agentic_society/
│   │   ├── models.py                # Pydantic v2 schemas, roles, decay & generalized conservation
│   │   ├── state.py                 # Roster loader, StatePaths, Windows-safe atomic writes
│   │   ├── bank.py                  # Multi-agent BankEngine, Doubler payout & idle decay
│   │   ├── scheduler.py             # Circle/Berger round-robin scheduler & seeded role assignment
│   │   ├── prompts.py               # Multi-agent Fog-of-War prompts & N-scaled memory caps
│   │   ├── llm.py                   # LLMClient protocol, GeminiLLMClient & MockLLMClient
│   │   ├── engine.py                # Synchronous Round->Encounter->Step tournament orchestrator
│   │   ├── ui.py                    # RichTournamentObserver (--compact & ranked leaderboard)
│   │   └── cli.py                   # Stdlib argparse CLI & side-effect-free .env loader
│   └── tests/                       # Deterministic offline unit & E2E test suite
├── web/                             # TypeScript workspace (reserved for v0.4 web UI)
├── specs/                           # Spec-Driven Development specs & plans (001–007)
└── docs/                            # Internal vision, roadmap, decisions & engineering principles
```

## Roadmap

- **MVP v0.1 (Done)**: 2-agent CLI simulation engine (`specs/001`–`004`).
- **v0.2 (Done)**: 2–10 agent (`N=6` default) round-robin tournaments, 50% flat end-of-match idle decay, hidden `Doubler` role, N-scaled memory caps, `--compact` CLI, and ranked leaderboard (`specs/005`–`007`).
- **v0.3**: Per-agent subjective belief graphs separating verified ledger transfers from unverified dialogue claims.
- **v0.4**: Full web platform (`web/`), database persistence, prompt locking, fog-of-war post-match replays, and persistent global leaderboard.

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
