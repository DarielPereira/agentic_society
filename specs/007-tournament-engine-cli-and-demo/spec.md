# Spec 007: Tournament Engine, CLI & 6-Agent Demo

- **Status**: In Progress
- **Branch**: `feat/007-tournament-engine-cli-and-demo`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement
Specs 005 and 006 delivered the multi-agent ledger/roles/decay engine (`models.py`, `state.py`, `bank.py`), the circle/Berger round-robin scheduler + seeded role assignment (`scheduler.py`), and N-scaled fog-of-war prompt assembly (`prompts.py`). However, `engine.py`, `llm.py`, `ui.py`, `cli.py`, and `config/` still run only a fixed 2-agent v0.1 match.

Spec 007 wires the full **v0.2 Multi-Agent Tournament Platform** end-to-end:
- Upgrades `engine.py` into a unified 2–10 agent `Round → Encounter → Step` tournament orchestrator with per-encounter rolling memory reflection (using dynamic N-scaled caps), seeded role assignment, and end-of-match flat idle-decay settlement.
- Upgrades `llm.py` (`LLMClient`, `MockLLMClient`, `GeminiLLMClient`) to enforce caller-specified dynamic memory caps.
- Upgrades `ui.py` and `cli.py` with `--rounds`, `--num-agents`/`--agents`, `--decay-rate`, `--doublers`, `--seed`, `--compact`, and a final ranked **Tournament Leaderboard** revealing hidden roles and pre/post-decay balance breakdowns.
- Ships a ready-to-run 6-agent default roster (`config/roster.json` + `config/agents/agent_1.md..agent_6.md`), updated tournament `config/goal.md`, `.env.example`, and `README.md`.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Unified 2–10 Agent Tournament Orchestrator)**: As a tournament operator, when I run a tournament via `run_tournament` with `N` agents (`2..10`), `R` rounds, and `K` steps per encounter, then the engine validates `config/goal.md`, `config/roster.json`, and all selected agent strategy files before touching `state/`, initializes fresh state (`state/bank.json`, `state/current_encounter.json`, `state/memories/<id>.md`, `state/match_audit.jsonl`), assigns hidden roles via a deterministic seed, executes all `R × (N*(N-1)/2)` encounters in balanced Berger order with `K` alternating steps each, updates only the 2 participating agents' memories after each encounter using `memory_limits_for_roster(N)`, resets `state/current_encounter.json` to `[]` after every encounter, and settles end-of-match idle decay via `BankEngine.apply_idle_decay(config.idle_decay_rate)`.
- [ ] **AC-2 (Dynamic Memory Limits in `LLMClient` & Pacing)**: As the orchestrator, when I call `llm_client.reflect_memory(..., max_words=..., max_chars=...)` on either `MockLLMClient` or `GeminiLLMClient`, then the returned memory enforces those dynamic N-scaled limits cleanly; and when `interaction_delay_sec > 0`, the engine sleeps between LLM calls (`total_encounters * (K + 2) - 1` sleeps, skipping after the final reflection of the tournament).
- [ ] **AC-3 (End-to-End Multi-Agent & Role Fog of War Audit)**: As an auditor inspecting `state/match_audit.jsonl` after a completed 6-agent tournament with `audit_prompts=True`, the log records tournament setup (`seed`, `roster`, `roles`, rules), every interaction step, every post-encounter memory update, and final settled balances/roles; and NO prompt sent to any agent EVER leaks another agent's `private_thought`, another agent's hidden role, any rejected `send_money` event, any third-party transfer, or any recipient Doubler `minted_bonus`.
- [ ] **AC-4 (Tournament CLI Configuration & Subsetting)**: As a CLI user running `agentic-society`, I can configure `--rounds` (`NUM_ROUNDS`, default `2`), `--interactions` (`INTERACTIONS_PER_ENCOUNTER`, default `4`), `--initial-balance` (`INITIAL_BALANCE`, default `1000.00`), `--decay-rate` (`IDLE_DECAY_RATE`, default `0.50`), `--doublers` (`NUM_DOUBLERS`, default `1`), `--seed` (`TOURNAMENT_SEED`, optional int), `--num-agents` or `--agents` (mutually exclusive roster subsetting), `--compact`, `--delay`, `--model`, `--config-dir`, `--state-dir`, `--env-file`, `--no-audit-prompts`, and `--mock` (defaulting `--delay` to `0.0`s), with strict precedence `CLI > OS env > .env > defaults` and clean stderr error handling (`exit 1` / `exit 130`).
- [ ] **AC-5 (Live Tournament Observability, `--compact` Mode & Final Leaderboard)**: As a spectator running a tournament in the terminal, `RichMatchObserver` renders an omniscient startup summary banner (showing seed, roster, structure, decay rate, and the assigned hidden Doubler agent(s) for live analysis), live round/encounter/step headers with `short_name (id)` labels, bank transfer banners (including spectator-visible Doubler bonus), private thought & public dialogue panels (condensed in `--compact` mode to encounter/bank/round highlights), and a final ranked **Tournament Leaderboard** table showing each agent's Role, Initial (`Before -> After`), Received, Final Total, and Net Gain/Loss.
- [ ] **AC-6 (Out-of-the-Box 6-Agent Demo & Updated Docs)**: As a developer cloning the repo, running `uv run --directory backend agentic-society --mock` runs a complete 6-agent, 2-round tournament using `config/roster.json`, 6 contrasting personas in `config/agents/agent_1.md..agent_6.md`, and the updated `config/goal.md`, finishing with exact ledger conservation, verified Fog of War, and a ranked leaderboard; `.env.example` and `README.md` accurately document v0.2 flags and mechanics.

## 3. Edge Cases & Error Handling
- **Invalid Roster Subsetting**: Passing both `--num-agents` and `--agents` fails cleanly with a CLI error; `--num-agents < 2` or `> len(roster)`, unknown IDs in `--agents`, duplicate IDs in `--agents`, or `--doublers > N` fail cleanly before creating or mutating `state/`.
- **Missing or Empty Strategy Files**: If `config/goal.md`, `config/roster.json`, or any selected agent's prompt file is missing or blank, fail before touching `state/`.
- **Zero-Doubler & 2-Agent Tournaments**: `--num-agents 2 --doublers 0 --decay-rate 0.00` works seamlessly as a classic 2-agent match; odd agent counts (`--num-agents 3` or `5`) run cleanly with balanced Berger byes.
- **Reproducible Seed Logging**: When `--seed` is omitted, the engine generates a non-negative integer seed and records it in the startup banner, `TournamentResult`, and `match_audit.jsonl` so any interesting match can be replayed identically via `--seed <value>`.
- **Windows Terminal Safety**: All `rich` panels, rules, tables, and default mock/config outputs remain ASCII-border and markup-safe (using `box.ASCII` and `Text(...)`) with zero crashes on Windows consoles.
- **Deterministic Leaderboard Tie-Breaking**: Leaderboard ranks agents descending by `final_total`, breaking ties descending by `received`, then ascending by `agent_id`.

## 4. Out of Scope
- Subjective belief graph memory (deferred to **v0.3**).
- Web API, database persistence, authentication, async parallel workers, and `web/` replay UI (deferred to **v0.4**).
- Additional asymmetric roles beyond `regular` and `doubler`.

## 5. Open Questions
- None.
