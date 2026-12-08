# Plan 007: Tournament Engine, CLI & 6-Agent Demo

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

Spec 007 completes **v0.2 (Multi-Agent Tournament Mechanics)** by wiring the multi-agent ledger/roles/decay engine (Spec 005) and round-robin scheduler/prompts (Spec 006) into the orchestrator (`engine.py`), LLM adapter (`llm.py`), Rich terminal observer (`ui.py`), CLI (`cli.py`), and default 6-agent `config/` — with **zero new external dependencies** and **no MCP servers needed**.

### Key Design Choices & Trade-offs

1. **Dedicated `TournamentConfig`, `TournamentSetupAuditEvent` & Dynamic-Cap `reflect_memory`**:
   - Add `TournamentConfig` (`num_rounds=2`, `interactions_per_encounter=4`, `initial_balance=1000.00`, `idle_decay_rate=0.50`, `num_doublers=1`, `seed: int | None`, `num_agents: int | None`, `agent_ids: list[AgentId] | None`, `interaction_delay_sec=3.0`, `gemini_model`, `config_dir`, `state_dir`), rejecting mutually exclusive `num_agents` + `agent_ids` in a Pydantic model validator.
   - Add `encounter: int = Field(default=1, ge=1)` on `TurnInteraction` and `MemoryAuditEvent`, `minted_bonus: str | None = None` on `ToolEvent` (for omniscient spectator display only — `prompts.py` never reads `minted_bonus`), `TournamentSetupAuditEvent` to `AuditEvent`, and optional `seed: int | None = None` on `MatchSummaryAuditEvent`.
   - Extend `LLMClient.reflect_memory` (`MockLLMClient` & `GeminiLLMClient`) with optional `max_words` / `max_chars` so `run_tournament` enforces `memory_limits_for_roster(N)` end-to-end without breaking existing 2-agent callers.

2. **Unified `run_tournament` & Typed `TournamentObserver` (`engine.py`)**:
   - `load_tournament_prompts(config_dir, *, num_agents=None, agent_ids=None)` loads `config/goal.md`, `config/roster.json`, applies subsetting (`2 <= N <= len(roster)`), and validates every agent's strategy file before touching `state/`.
   - `run_tournament` resolves a deterministic non-negative integer seed (`secrets.randbelow(2**31)` when `config.seed is None`), assigns hidden roles via `assign_roles`, generates the balanced round-robin schedule via `generate_round_robin_schedule`, resets `state/` via `initialize_match_state`, logs `TournamentSetupAuditEvent`, executes `Round → Encounter → Step` with per-encounter reflection for the 2 participating agents only (`state/memories/<id>.md`), resets `state/current_encounter.json` to `[]` after each encounter, settles idle decay via `bank.apply_idle_decay(config.idle_decay_rate)`, and logs final `MatchSummaryAuditEvent`.
   - Keep legacy `run_match` intact so existing 2-agent unit tests remain green alongside full multi-agent tournament tests.

3. **Omniscient `RichTournamentObserver` with `--compact` Mode & Ranked Leaderboard (`ui.py`)**:
   - Startup panel displays Mode, Model, Seed, Structure (`N agents | R rounds x E encounters/round x K steps`), Starting Balance, Idle Decay %, and the assigned Doubler agent(s) for live analysis (while strict Role Fog of War remains enforced in every agent prompt and bank report).
   - Default mode streams encounter headers (`Alice (agent_1) vs Bob (agent_2)`), step rules, `SENT`/`REJECTED` bank banners (with spectator-visible Doubler bonus when minted), private thoughts, public dialogue, and per-encounter memory updates. `--compact` condenses output to round/encounter headers, bank transfer banners, and final leaderboard.
   - End-of-match **Tournament Leaderboard** ranks agents deterministically by `(-final_total, -received, agent_id)`, displaying Rank, Agent (`short_name (id)`), Role, Initial (`Before -> After`), Received, Final Total, and Net Gain/Loss, plus aggregate transfers, minted bonus, total decayed, and final system pool.

4. **Clean v0.2 CLI & 6-Agent Default Demo (`cli.py`, `config/`, `.env.example`, `README.md`)**:
   - Upgrade `cli.py` to wire `TournamentConfig`, `RichTournamentObserver`, and `run_tournament`, replacing `--turns` / `NUM_TURNS` with `--rounds` / `NUM_ROUNDS` and adding `--decay-rate`, `--doublers`, `--seed`, `--num-agents`, `--agents`, and `--compact`.
   - Replace `config/agent_a.md` / `config/agent_b.md` with `config/roster.json` and 6 contrasting strategy personas in `config/agents/agent_1.md..agent_6.md`, update `config/goal.md`, `.env.example`, and `README.md`.

## 2. Affected Files

- `backend/`:
  - `backend/src/agentic_society/models.py` — `TournamentConfig`, `TournamentSetupAuditEvent`, `encounter` on `TurnInteraction`/`MemoryAuditEvent`, optional `minted_bonus` on `ToolEvent`, optional `seed` on `MatchSummaryAuditEvent`.
  - `backend/src/agentic_society/llm.py` — `max_words`/`max_chars` parameters on `LLMClient.reflect_memory`, `MockLLMClient.reflect_memory`, `GeminiLLMClient.reflect_memory`; populate `ToolEvent.minted_bonus` when `minted_bonus > 0`.
  - `backend/src/agentic_society/engine.py` — `TournamentPrompts`, `load_tournament_prompts`, `TournamentObserver`, `NullTournamentObserver`, `TournamentResult`, `run_tournament`.
  - `backend/src/agentic_society/ui.py` — `RichTournamentObserver` (`compact` mode, omniscient startup banner, encounter/bank rendering, ranked leaderboard with tie-breaking).
  - `backend/src/agentic_society/cli.py` — v0.2 CLI flags, `.env` keys, `RuntimeSettings`, `resolve_runtime_settings`, `run_cli` wired to `run_tournament`.
  - `backend/tests/test_models.py`, `test_llm.py`, `test_engine.py`, `test_ui.py`, `test_cli.py`.
- Repo root & `config/`:
  - `config/goal.md`, `config/roster.json`, `config/agents/agent_1.md..agent_6.md` (remove `config/agent_a.md`, `config/agent_b.md`).
  - `.env.example`, `README.md`.
- `web/`: None.

## 3. TDD Test Strategy

All tests execute offline at $0 cost via `uv run --no-sync --directory backend pytest` using `MockLLMClient`, `tmp_path`, injectable `Console(record=True)`, and injectable `sleep_fn`.

- `backend/tests/test_models.py` & `test_llm.py`: `TournamentConfig` validation (including mutual exclusion of `num_agents`/`agent_ids` and `num_doublers` bounds), `TournamentSetupAuditEvent` round-trip, `ToolEvent.minted_bonus` population, and dynamic `max_words`/`max_chars` enforcement in `MockLLMClient.reflect_memory` & `GeminiLLMClient.reflect_memory`.
- `backend/tests/test_engine.py`: `load_tournament_prompts` subsetting & error guards, 6-agent 2-round `run_tournament` end-to-end (exact encounter count `30`, per-encounter memory reflection for active pair only with `N=6` caps, `current_encounter.json` reset, end-of-match idle decay + exact generalized conservation, exact sleep count `30 * (K + 2) - 1`, deterministic `--seed` replay, and exhaustive audit-log Fog-of-War scan across all 6 agents!).
- `backend/tests/test_ui.py`: `RichTournamentObserver` omniscient startup banner (shows seed + Doubler), verbose vs. `--compact` rendering, spectator Doubler bonus transfer banner, markup safety, and deterministic ranked leaderboard with tie-breaking.
- `backend/tests/test_cli.py`: `--rounds`, `--decay-rate`, `--doublers`, `--seed`, `--num-agents`, `--agents`, `--compact`, mutual exclusion error, precedence `CLI > OS env > .env > defaults`, `--mock` `0.0`s delay, clean API/config/interrupt exit codes, and end-to-end smoke test against the real repo `config/` 6-agent roster.

## 4. Atomic Task Breakdown

- [x] **T1**: Extend `models.py` (`TournamentConfig`, `TournamentSetupAuditEvent`, `encounter`/`minted_bonus`/`seed` fields) and `llm.py` (dynamic `max_words`/`max_chars` on `reflect_memory` + `ToolEvent.minted_bonus`) with TDD tests in `test_models.py` and `test_llm.py` (covers AC-1, AC-2).
- [x] **T2**: Implement `load_tournament_prompts`, `TournamentObserver`, `NullTournamentObserver`, `TournamentResult`, and `run_tournament` in `engine.py` with full 6-agent Fog-of-War, settlement, pacing, and seed-reproducibility TDD tests in `test_engine.py` (covers AC-1, AC-2, AC-3).
- [x] **T3**: Implement `RichTournamentObserver` (`compact` mode, omniscient startup banner, encounter/bank banners, ranked leaderboard with tie-breaking) in `ui.py` with TDD tests in `test_ui.py` (covers AC-5).
- [x] **T4**: Upgrade `cli.py` for v0.2 tournament flags (`--rounds`, `--decay-rate`, `--doublers`, `--seed`, `--num-agents`, `--agents`, `--compact`), `.env` precedence, and `run_tournament` wiring with TDD tests in `test_cli.py` (covers AC-4).
- [x] **T5**: Ship 6-agent default config (`config/roster.json`, `config/agents/agent_1.md..agent_6.md`, updated `config/goal.md`, remove legacy `agent_a.md`/`agent_b.md`), update `.env.example` & `README.md`, and add real-repo 6-agent `--mock` CLI smoke test verifying conservation and Fog of War (covers AC-6).

## 5. Recommended MCP Servers (Optional)
None needed.
