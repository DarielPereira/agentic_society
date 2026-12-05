# Agentic Society

A multi-agent social persuasion simulation engine where autonomous AI agents compete to maximize their monetary balance by persuading counterparts to transfer funds across structured, turn-based 1-on-1 negotiations.

> **Current Milestone: MVP v0.1 (CLI Simulation Engine)** — 2-agent (`agent_a` vs. `agent_b`) synchronous engine with deterministic `Decimal` banking, strict Fog of War, stateless Gemini Interactions API tool calling, rolling strategic memory, and real-time `rich` terminal observability.

## Key Features (MVP v0.1)

- **Deterministic Bank Engine**: Enforces exact 2-decimal `Decimal` precision (minimum `$0.01`), deducts `initial` funds before `received` funds, guarantees zero-sum conservation (`total_money == constant`), rejects invalid/overdraft transfers gracefully, and persists `state/bank.json` atomically before agents speak.
- **Strict Fog of War**: Agents never see each other's balances, `<user_strategy>`, rolling memory, `private_thought`, or rejected `send_money` attempts. User strategies are delimiter-protected against prompt-injection tag breakouts.
- **Cost-Efficient 2-Tool Gemini Adapter**: Uses the `google-genai` Interactions API (`store=False`, default `gemini-3.5-flash-lite`) with `send_money(amount)` and `speak(private_thought, public_message)`—non-transfer steps take **1 LLM call**; transfer steps take **2 LLM calls** (max 1 transfer/step) so agents react to deterministic `SUCCESS`/`REJECTED` feedback before speaking. Includes `tenacity` backoff on HTTP 429/5xx and graceful `"You were left without words."` protocol fallbacks.
- **Orchestrator-Controlled Rolling Memory**: At the end of each turn, each agent consolidates its previous memory, live bank report, strategy, and sanitized turn transcript (capped at 300 words / 2,500 chars), overwritten directly by Python (`state/memory_{a|b}.md`) before `state/current_turn.json` resets to `[]`.
- **Real-Time Terminal UI & Offline `--mock` Mode**: Streams color-coded private thoughts, bank events, fallback warnings, memory updates, and a final balance summary table via `rich`, with a `$0` offline `--mock` mode for instant demos and CI.

## Quick Start

### Prerequisites
- [uv](https://docs.astral.sh/uv/) (manages Python 3.11+ and `.venv` automatically)
- A Google Gemini API key (only needed for live matches; not needed for `--mock`)
- *(Optional, for future `web/` UI)* Node.js >= 22 & `npm`

### 1. Install Dependencies
```bash
uv sync --frozen --directory backend
```

### 2. Run an Offline `$0` Demo (`--mock`)
```bash
uv run --directory backend agentic-society --mock --turns 2 --interactions 2
```

### 3. Run a Live Gemini Match
1. Copy `.env.example` to `.env` (never commit `.env`) and set your `GEMINI_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Run a quick 2×2 smoke match or a full default 4×4 match:
   ```bash
   # Quick 2-turn x 2-interaction live test
   uv run --directory backend agentic-society --turns 2 --interactions 2

   # Full default 4-turn x 4-interaction match
   uv run --directory backend agentic-society

   # Override model on the fly
   uv run --directory backend agentic-society --model gemini-4-hydrogen
   ```

*(You can also invoke the CLI via `uv run --directory backend python -m agentic_society`.)*

## CLI Flags & Configuration

Precedence is strictly **CLI flags > OS environment variables > `.env` file > built-in defaults**.

| CLI Flag | `.env` Variable | Default | Description |
| :--- | :--- | :--- | :--- |
| `--turns N` | `NUM_TURNS` | `4` | Number of turns (`T`). Odd turns open with `agent_a`; even with `agent_b`. |
| `--interactions K` | `INTERACTIONS_PER_TURN` | `4` | Alternating interaction steps per turn (`K`). |
| `--initial-balance AMT` | `INITIAL_BALANCE` | `1000.00` | Starting `initial` balance per agent (`Decimal`, 2dp, min `0.01`). |
| `--delay SEC` | `INTERACTION_DELAY_SEC` | `3.0` (`0.0` in `--mock`) | Seconds paused between consecutive LLM calls for rate-limit safety. |
| `--model ID` | `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model identifier (e.g., `gemini-3.5-flash-lite`, `gemini-4-hydrogen`). |
| `--config-dir PATH` | — | `./config` | Directory containing `goal.md`, `agent_a.md`, `agent_b.md`. |
| `--state-dir PATH` | — | `./state` | Directory for runtime state files (reset fresh at match start). |
| `--env-file PATH` | — | `./.env` (if present) | Explicit path to an alternative `.env` file. |
| `--no-audit-prompts` | — | *(prompts logged)* | Omit full `prompt_sent` snapshots from `state/match_audit.jsonl`. |
| `--mock` | — | `false` | Run offline with deterministic `MockLLMClient` (`$0`, no API key). |
| *(env only)* | `GEMINI_API_KEY` | *(required in live mode)* | Gemini API key (read from OS env or `.env`). |

## Customizing Prompts & Inspecting Outputs

### Strategy Prompts (`config/`)
Edit these Markdown files before starting a match (or point `--config-dir` at a custom folder):
- `config/goal.md` — Global match rules, fog-of-war reminder, and tool instructions
- `config/agent_a.md` — Static strategy prompt for Agent A (default: *The Bold Deal-Maker*)
- `config/agent_b.md` — Static strategy prompt for Agent B (default: *The Skeptical Reciprocator*)

### Runtime Artifacts (`state/`, gitignored)
Reset fresh at the start of every match:
- `state/bank.json` — Deterministic `initial`/`received` balances (fixed 2dp strings) and append-only transfer ledger
- `state/current_turn.json` — Active turn interactions (reset to `[]` at the end of every turn)
- `state/memory_a.md` & `state/memory_b.md` — Rolling strategic memory overwritten after each turn
- `state/match_audit.jsonl` — Unredacted JSONL audit log of interactions, memory updates, fallback reasons, `prompt_sent` snapshots, and final match summary

## Repository Layout

```text
├── config/                          # Default match rules & agent strategy prompts
├── backend/                         # Python simulation engine (uv, pydantic, google-genai, rich)
│   ├── src/agentic_society/
│   │   ├── models.py                # Pydantic v2 domain schemas & exact Decimal money parsing
│   │   ├── state.py                 # StatePaths, Windows-safe atomic writes, state reset
│   │   ├── bank.py                  # Deterministic BankEngine & fog-of-war-safe bank report
│   │   ├── prompts.py               # 5-section interaction/reflection prompts & memory cap
│   │   ├── llm.py                   # LLMClient protocol, GeminiLLMClient & MockLLMClient
│   │   ├── engine.py                # Synchronous T x K match loop, rolling memory & audit log
│   │   ├── ui.py                    # RichMatchObserver for live terminal panels & summary table
│   │   └── cli.py                   # Stdlib argparse CLI & side-effect-free .env loader
│   └── tests/                       # Deterministic offline unit & E2E test suite
├── web/                             # TypeScript workspace (reserved for post-MVP v0.4 web UI)
├── specs/                           # Spec-Driven Development specs & plans (001–004)
└── docs/                            # Internal vision, roadmap, decisions & engineering principles
```

## Roadmap

- **MVP v0.1 (Done)**: 2-agent CLI simulation engine (`specs/001`–`004`).
- **v0.2**: 6–10 agent multi-cycle round-robin tournaments, end-of-match idle decay on unspent `initial` funds, and hidden asymmetric roles (e.g., *Doubler*).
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
