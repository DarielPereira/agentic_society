# Spec 001: Domain Models & Deterministic Bank Engine

- **Status**: In Progress
- **Branch**: `feat/001-domain-models-and-bank`
- **Owner**: Core Team

## 1. Goal & Problem Statement

Establish the foundational domain models, file-backed state initialization, and deterministic Bank Engine for the 2-agent MVP (`agent_a` vs. `agent_b`).

All monetary balances and transfers must be enforced strictly outside the LLM with exact 2-decimal (`Decimal`) precision, deterministic `initial`-before-`received` deduction, zero-sum conservation, and atomic file persistence. Keeping the `initial` vs. `received` balance split and clean schema contracts in Spec 001 ensures downstream MVP specs (`002`–`004`) and post-MVP mechanics (v0.2 idle decay and hidden asymmetric roles) build on a solid, strictly typed foundation without schema rewrites.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Fresh State Initialization & Git Hygiene)**: As a match runner, when I initialize a fresh runtime state directory with a configured `initial_balance` (e.g., `1000.00`), then:
  - Missing parent directories are created automatically.
  - `state/bank.json` is written with both `agent_a` and `agent_b` initialized to `initial = initial_balance`, `received = 0.00`, and `transfers = []`.
  - `state/current_turn.json` is initialized to `[]`.
  - `state/memory_a.md`, `state/memory_b.md`, and `state/match_audit.jsonl` are initialized as empty files.
  - Any leftover files from a previous match in that state directory are cleanly reset.
  - Runtime `state/` is listed in `.gitignore` so local match artifacts are never accidentally committed.

- [ ] **AC-2 (Valid Transfer & Bucket Deduction Order)**: As the match orchestrator, when I execute a transfer (`send_money`) from `sender` to `recipient` with a valid positive amount and `(turn, step)` metadata, then:
  - Funds are deducted from `sender.initial` first; if `amount > sender.initial`, the remainder is deducted from `sender.received`.
  - The full `amount` is credited to `recipient.received`.
  - A transfer record with sequential 1-based `tx_id`, `turn`, `step`, `sender`, `recipient`, and `amount` is appended to `transfers`.
  - Total system money (`initial_a + received_a + initial_b + received_b`) remains **exactly equal** to `2 * initial_balance` (`Decimal` equality).
  - The returned `TransferResult` reports `status = "succeeded"`, the recorded `TransferRecord`, and the sender's updated `initial`, `received`, and `total` balances.

- [ ] **AC-3 (Validation & Graceful Rejection)**: As the match orchestrator, when `send_money` receives an invalid transfer request, then balances, `transfers`, and `state/bank.json` remain completely unchanged and the engine returns a structured `TransferResult` with `status = "rejected"` and a clear, human-readable `reason` (never crashing the loop) for all of the following cases:
  - Amount is `<= 0`, `NaN`, infinite, boolean, or unparseable.
  - Amount is below `$0.01` or has more than 2 decimal places (e.g., `0.001`, `10.125`).
  - Amount exceeds `sender.initial + sender.received` (overdraft).
  - `sender` or `recipient` is unknown, or `sender == recipient`.

- [ ] **AC-4 (Atomic Persistence & Strict Reload)**: As a match runner, when a valid transfer succeeds, `state/bank.json` is persisted atomically (write to a temporary file in the same directory and replace the target) before `send_money` returns. Monetary values serialize as lossless fixed 2-decimal strings (e.g., `"1000.00"`), while loading accepts both strings and valid numbers and produces an identical validated `BankState`. Malformed JSON, missing required fields, or schema violations raise explicit validation errors rather than silently falling back.

- [ ] **AC-5 (Deterministic Per-Agent Live Bank Report)**: As the prompt assembler (Spec 002), when I request a Bank Status & Transfer Report for `active_agent`, then the rendered report:
  - Displays `active_agent`'s current `initial`, `received`, and `total` balances formatted to 2 decimal places.
  - Lists chronologically all completed transfers sent or received by `active_agent` (showing turn, step, direction, counterparty, and amount), or `"No transfers yet."` if none exist.
  - **Never** exposes the counterparty's `initial`, `received`, or `total` balance, and never includes rejected transfer attempts.

- [ ] **AC-6 (Core Domain Schemas & Package Structure for Downstream Specs)**: As a developer implementing Specs `002`–`004`, the Python package is named `agentic_society` (`backend/src/agentic_society/`), and strictly typed Pydantic v2 models exist with explicit validation rules for:
  - `AgentId` (`"agent_a" | "agent_b"`), `AccountBalance`, `TransferRecord`, `BankState`, and `TransferResult`.
  - `ToolEvent` (status `"succeeded" | "rejected"`, requested amount, optional `tx_id`, optional rejection `reason`, and optional sender balance snapshot — structured so downstream fog-of-war filtering can distinguish public succeeded transfers from private rejected attempts).
  - `AgentSpeech` (`private_thought: str`, `public_message: str` — both required and non-empty after stripping).
  - `TurnInteraction` (`turn`, `step`, `speaker`, `tool_event`, `private_thought`, `public_message`).
  - `MatchConfig` (`num_turns >= 1`, `interactions_per_turn >= 1`, `initial_balance >= 0.01` with <= 2 decimal places, `interaction_delay_sec >= 0`, `gemini_model` non-empty, `config_dir`, `state_dir`).
  - `AuditEvent` schemas supporting interaction records, memory-update records, and match-summary records for `state/match_audit.jsonl`.

## 3. Edge Cases & Error Handling

- **Exact & Boundary Deductions**:
  - `amount == sender.initial` leaves `sender.initial == 0.00` without touching `sender.received`.
  - `amount == sender.initial + 0.01` drains `sender.initial` to `0.00` and deducts `0.01` from `sender.received`.
  - `amount == sender.initial + sender.received` empties both buckets to `0.00`; any subsequent transfer from that sender is rejected as insufficient funds.
- **Fractional Precision**: Repeated fractional transfers (e.g., `0.10`, `0.20`, `33.33`, `66.67`) preserve exact `Decimal` conservation with zero floating-point drift.
- **Tool Input Coercion Safety**: Raw numeric/string inputs arriving from LLM tool calls (e.g., `50`, `50.5`, `"50.00"`) parse cleanly into `Decimal` via string conversion, while `bool` (`True`/`False`), `NaN`, `Infinity`, scientific-notation sub-cent dust (`1e-6`), and >2dp values (`12.345`) are deterministically rejected.
- **Invalid Configuration**: `MatchConfig` fails fast with explicit Pydantic validation errors on non-positive `num_turns`, non-positive `interactions_per_turn`, negative `interaction_delay_sec`, or invalid `initial_balance`.
- **Negative Stored Balances**: `BankState` rejects loading any tampered/corrupted `bank.json` containing negative `initial`/`received` balances or non-positive transfer amounts.

## 4. Out of Scope

- Prompt assembly, `<user_strategy>` framing, fog-of-war transcript rendering, Gemini API integration, and mock LLM client (Spec `002`).
- Turn loop orchestration, appending/resetting `state/current_turn.json` during matches, memory reflection, and `state/match_audit.jsonl` streaming (Spec `003`).
- CLI argument parsing, `.env` loading, `rich` terminal panels, and sample `config/*.md` prompt files (Spec `004`).
- Idle decay calculations, hidden asymmetric roles (e.g., Doubler), and >2-agent accounts (Post-MVP v0.2).

## 5. Open Questions

- None (all open questions resolved before approval: monetary fields serialize as fixed 2-decimal strings `"1000.00"`, and the backend package is renamed from `app` to `agentic_society`).
