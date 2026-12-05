# Spec 004: CLI Entry Point, Live Rich Observability & Demo Config

- **Status**: In Progress
- **Branch**: `feat/004-cli-observability-and-demo`
- **Owner**: Core Team

## 1. Goal & Problem Statement

Complete MVP v0.1 by building the runnable CLI interface, real-time color-coded `rich` terminal observer, `.env` + flag configuration loader, and default `config/` negotiation prompts on top of the tested simulation engine (Specs `001`–`003`).

Users should be able to launch either a zero-cost offline `--mock` match or a live Gemini match with a single command, clearly distinguish private thoughts from bank events and public dialogue in real time, inspect graceful protocol fallbacks if they occur, and see a clear final balance summary table at match end.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (`.env` + Stdlib `argparse` CLI Configuration & Precedence)**: As a match runner, I can run the simulation via `uv run --directory backend agentic-society` (or `python -m agentic_society`) with configuration resolved in strict precedence order: **CLI flags > OS environment variables > `.env` file > `MatchConfig` defaults**:
  - Reads optional `.env` file without overwriting already-exported OS environment variables.
  - Supports env vars: `GEMINI_API_KEY`, `GEMINI_MODEL` (default `"gemini-3.5-flash-lite"`), `NUM_TURNS` (default `4`), `INTERACTIONS_PER_TURN` (default `4`), `INITIAL_BALANCE` (default `"1000.00"`), `INTERACTION_DELAY_SEC` (default `3.0`).
  - Supports CLI flags: `--turns`, `--interactions`, `--initial-balance`, `--delay`, `--model`, `--config-dir`, `--state-dir`, `--env-file`, `--no-audit-prompts`, and `--mock`.
  - When `--config-dir`, `--state-dir`, or `--env-file` are omitted and `./config/goal.md` does not exist in CWD while `../config/goal.md` does (e.g., when invoked via `uv run --directory backend ...`), default relative paths resolve automatically against the repo root (`..`).
  - Fails fast with a clean, user-friendly error message (and non-zero exit code, no raw stack trace) when required config files are missing/empty, numeric flags/env vars are invalid, or `GEMINI_API_KEY` is missing in live mode.

- [ ] **AC-2 (`RichMatchObserver` Real-Time Terminal Rendering)**: As a spectator watching a match in the terminal, `RichMatchObserver` implements `MatchObserver` using `rich` (with an injectable `Console` for testing) and visually distinguishes:
  - **Match Start Header**: Configured turns, interactions per turn, initial balance, active model (or `MOCK` mode), and config/state paths.
  - **Interaction Step Header**: Turn number, Step number, and Active Speaker (`agent_a` / `agent_b`).
  - **Bank Event Banner** (whenever `tool_event` is triggered): Distinct highlighted banner showing `SENT $X.XX` (with tx id / parties) on success or `REJECTED: <reason>` on failure.
  - **Protocol Fallback Warning** (whenever `fallback_reason` is set): Distinct warning banner showing the reason so reviewers immediately understand why `"You were left without words."` appeared.
  - **Private Thought Panel**: Explicitly labeled `[PRIVATE THOUGHT - HIDDEN FROM OPPONENT]` in a distinct panel color/style.
  - **Public Dialogue Panel**: Explicitly labeled `[PUBLIC MESSAGE - VISIBLE TO OPPONENT]` in a distinct panel color/style.
  - **End-of-Turn Memory Update & Reset Indicator**: Confirms `memory_a.md` and `memory_b.md` were updated (flagging truncation or fallback if applicable) and `current_turn.json` was reset to `[]`.
  - **End-of-Match Summary Table**: Renders a `rich.Table` from final `BankState` displaying each agent's `initial`, `received`, and `total` balances formatted to 2 decimal places, total transfers, and winner / tie outcome.

- [ ] **AC-3 (Offline `--mock` Mode)**: As a developer or evaluator without a Gemini API key (or verifying UI/engine wiring at $0 cost), passing `--mock` runs the full `run_match` + `RichMatchObserver` flow using `MockLLMClient` without requiring `GEMINI_API_KEY`, defaulting interaction delay to `0.0`s unless `--delay` is explicitly provided, and producing all runtime files in `state/` and the complete `rich` terminal output.

- [ ] **AC-4 (Default `config/` Demo Prompts & `.env.example`)**: As a user cloning the repository, ready-to-run defaults are included:
  - `config/goal.md`: Clear global match objective, 2-agent turn/interaction rules, and `send_money` / `speak` guidance.
  - `config/agent_a.md` and `config/agent_b.md`: Contrasting starter strategy personas (e.g., an ambitious deal-making persuader vs. a cautious reciprocity-testing negotiator) that actively provoke transfers, negotiations, and memory updates during v0.1 matches.
  - `.env.example`: Documents all 6 supported environment variables with safe defaults and comments (never committing real keys or `.env`).

- [ ] **AC-5 (End-to-End CLI Verification)**: As a maintainer, automated unit and CLI smoke tests verify:
  - `RichMatchObserver` output contains every required label, bank banner (both `SENT` and `REJECTED`), fallback notice, memory update indicator, and final summary table.
  - Running the CLI entry point end-to-end with `--mock` against the real repo-root `config/` directory exits with code `0`, prints the complete match UI, and writes valid `state/bank.json`, `state/current_turn.json` (`[]`), `state/memory_{a|b}.md`, and `state/match_audit.jsonl`.
  - Error paths (missing `GEMINI_API_KEY` in live mode, missing `config/`, invalid `--turns 0`) exit non-zero with clear stderr messages.

## 3. Edge Cases & Error Handling

- **Windows Console Encoding**: Avoid non-ASCII characters that could break legacy Windows codepages (`cp1252`), or keep banners clean ASCII/UTF-8 safe with `rich` so rendering never throws `UnicodeEncodeError`.
- **Missing `.env` File**: If the default `.env` file does not exist, proceed silently using OS env vars and defaults; if the user explicitly passes `--env-file /nonexistent`, fail fast with a clear error message.
- **Invalid Env Var Values**: Non-numeric `NUM_TURNS=abc` or invalid `INITIAL_BALANCE=-50` produce a clear validation error message and non-zero exit code.
- **Keyboard Interrupt (`Ctrl+C`)**: Handle `KeyboardInterrupt` cleanly with a concise `"Match interrupted by user."` message and exit code `130`.

## 4. Out of Scope

- Web UI (`web/`), HTTP/WebSocket servers, databases, and user authentication (Post-MVP v0.4).
- Multi-agent (>2) CLI flags, idle decay, or hidden roles (Post-MVP v0.2).
- Interactive TUI / curses dashboards (standard streaming `rich` panels only for v0.1).

## 5. Open Questions

- None (all open questions resolved before approval: `--mock` defaults delay to `0.0`s unless `--delay` is explicitly set, and default relative `config/`/`state/`/`.env` paths auto-detect the repo root `..` when invoked from `backend/`).
