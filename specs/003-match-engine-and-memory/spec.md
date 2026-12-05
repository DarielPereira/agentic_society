# Spec 003: Match Engine, Ephemeral Turn Log & Rolling Memory

- **Status**: In Progress
- **Branch**: `feat/003-match-engine-and-memory`
- **Owner**: Core Team

## 1. Goal & Problem Statement

Wire the deterministic Bank Engine (Spec 001) and the Fog-of-War Prompt Assembly / LLM Adapter (Spec 002) into the complete synchronous 2-agent match orchestration loop (`engine.py`).

This spec delivers the runnable, headless simulation core that proves all four MVP v0.1 Acceptance Criteria end-to-end (Strict Fog of War, Bank Integrity, Ephemeral Turn Log lifecycle, and Rolling Memory Continuity) while exposing clean observer hooks so Spec 004 can attach real-time `rich` terminal panels without coupling the engine to UI libraries.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Prompt Config Validation & Fresh Match Initialization)**: As a match runner, when I start a match with a `MatchConfig`, the engine:
  - Loads `goal.md`, `agent_a.md`, and `agent_b.md` from `config.config_dir` **before** resetting runtime state, failing fast with an explicit `FileNotFoundError` (if any file is missing) or `ValueError` (if any file is empty/whitespace-only).
  - Initializes a fresh runtime state directory via `initialize_match_state(config.state_dir, config.initial_balance)` and loads `BankEngine` from `state/bank.json`.

- [ ] **AC-2 (Deterministic `T × K` Turn Loop & Alternating Opening Speakers)**: As a match runner, when a match runs for `T = config.num_turns` turns and `K = config.interactions_per_turn` steps per turn:
  - Odd turns (`1, 3, 5, ...`) open with `agent_a`; even turns (`2, 4, 6, ...`) open with `agent_b`.
  - Within each turn, speakers strictly alternate across steps `1 .. K`.
  - Each step executes via `llm_client.run_interaction_step(...)` with an orchestrator-bound `transfer_executor` locked to `sender=active_agent`, `recipient=counterparty`, and `(turn, step)` (enforcing max 1 transfer attempt per step and zero-sum conservation across the entire match).
  - Returns a typed `MatchResult` summarizing final `BankState`, `StatePaths`, total interactions executed, and final agent memories.

- [ ] **AC-3 (Ephemeral Turn Log Lifecycle)**: As a match auditor, during each turn `t`:
  - After every interaction step `s` (`1 .. K`), the full unredacted `TurnInteraction` is appended to the turn's interaction list and persisted atomically to `state/current_turn.json` (so step `s` sees steps `1 .. s-1` sanitized via Fog of War, and `state/current_turn.json` accumulates length `1 .. K` during the turn).
  - Immediately after both agents finish end-of-turn memory reflection for turn `t`, `state/current_turn.json` is atomically reset to `[]` before turn `t + 1` begins (and remains `[]` after the final turn `T`).

- [ ] **AC-4 (Orchestrator-Controlled Rolling Memory Continuity)**: As a match auditor, at the end of every turn `t` (`1 .. T`), after step `K` completes:
  - For `agent_a` and then `agent_b`, the engine reads the agent's current `state/memory_{a|b}.md`, builds the fog-of-war-sanitized reflection prompt (`build_reflection_prompt`), invokes `llm_client.reflect_memory(...)`, and atomically overwrites `state/memory_{a|b}.md` directly from Python (no LLM file-write tool).
  - On every turn `t > 1`, both the interaction prompts and the end-of-turn reflection prompt for each agent include the exact memory written at the end of turn `t - 1`.
  - If an agent's reflection triggers a graceful fallback (blank model output), its previous memory is preserved intact and `fallback_reason` is audited.

- [ ] **AC-5 (Unredacted Audit Log & End-to-End Fog-of-War Verification)**: As a match auditor, `state/match_audit.jsonl` records every match event sequentially as valid JSON lines (`AuditEvent`):
  - One `InteractionAuditEvent` per interaction step (containing unredacted `TurnInteraction`, `fallback_reason`, and `prompt_sent` when `audit_prompts=True`, which defaults to `True`).
  - One `MemoryAuditEvent` per agent per turn (containing `turn`, `agent`, `memory_text`, `truncated`, `fallback_reason`, and `prompt_sent` when `audit_prompts=True`).
  - One final `MatchSummaryAuditEvent` after Turn `T` completes (containing final `accounts` and `total_transfers`).
  - Every line parses cleanly via `TypeAdapter(AuditEvent)`, and automated end-to-end tests verify that Agent A's `private_thought` and rejected `send_money` attempts never appear in any prompt sent to Agent B (neither interaction nor reflection), and vice versa.

- [ ] **AC-6 (Decoupled `MatchObserver` Protocol & Injectable Pacing Delay)**: As the CLI/observability layer (Spec 004), I can pass an optional typed `MatchObserver` protocol object (defaulting to a no-op `NullMatchObserver`) and an optional `sleep_fn` into the engine so:
  - Real-time lifecycle hooks fire in exact order (`on_match_start`, `on_interaction`, `on_memory_updated`, `on_turn_complete`, `on_match_complete`) without `engine.py` importing `rich` or printing to stdout.
  - Rate-limit pacing sleeps `config.interaction_delay_sec` via `sleep_fn` (default `time.sleep`; skipped when `interaction_delay_sec == 0`) after each interaction step **and** between the two end-of-turn reflection calls (skipping only after the final reflection of Turn `T`).

## 3. Edge Cases & Error Handling

- **Missing or Empty Config Prompts**: Missing `goal.md`, `agent_a.md`, or `agent_b.md` raises `FileNotFoundError` with the exact missing path; empty/whitespace-only prompt file raises `ValueError`; in both cases existing `state/` files are NOT wiped before validation fails.
- **Single-Turn / Single-Step Matches**: `num_turns=1, interactions_per_turn=1` runs cleanly (Agent A speaks once, both agents reflect on Turn 1, `current_turn.json` resets to `[]`, `MatchSummaryAuditEvent` is logged).
- **Graceful Protocol Fallbacks Mid-Match**: If an agent's step falls back to `"You were left without words."` (Spec 002), the match continues uninterrupted, the fallback interaction is stored in `current_turn.json` and `match_audit.jsonl` (with `fallback_reason` populated), and observer hooks receive the fallback metadata so Spec 004 can highlight it in the terminal.
- **Rejected Transfers Mid-Match**: Overdraft or invalid `send_money` attempts are logged unredacted in `current_turn.json` and `match_audit.jsonl`, never crash the loop, never mutate `bank.json`, and never leak to the opponent's subsequent prompts.
- **No-Op Default Observer**: Calling `run_match(config, llm_client)` without passing an observer works silently and returns `MatchResult`.

## 4. Out of Scope

- CLI argument parsing, `.env` file loading, `rich` live terminal rendering, and default `config/*.md` demo prompt files (Spec `004`).
- Multi-agent (>2) round-robin scheduling, idle decay, and hidden asymmetric roles (Post-MVP v0.2).
- Async/concurrent match execution or database persistence (Post-MVP v0.4).

## 5. Open Questions

- None (all open questions resolved before approval: `audit_prompts` defaults to `True`, pacing applies after each interaction step and between reflection calls while skipping after Turn `T`'s final reflection, and observability uses a typed 5-hook `MatchObserver` protocol with a no-op `NullMatchObserver` default).
