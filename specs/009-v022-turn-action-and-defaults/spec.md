# Spec 009: v0.2.2 Unified Turn-Action Tooling, Phantom-Transfer Grounding, and Calibrated Defaults

- **Status**: In Progress
- **Branch**: `feat/009-v022-turn-action-and-defaults`
- **Owner**: DarielPereira / Antigravity

## 1. Goal & Problem Statement

A 15-tournament live evaluation of `v0.2.1` on `gemini-3.5-flash-lite` revealed two systemic issues in the default configuration and LLM tool protocol:

1. **The `speak`-before-`send_money` Phantom-Transfer Trap**: Because Turn 1 exposed `send_money(amount)` (no reasoning parameter) alongside `speak(private_thought, public_message)` (the only tool with a scratchpad), fast models deliberating over fees and trust opened `speak(private_thought="...")` first, decided mid-thought to send money, and were already trapped inside `speak`—silently dropping **42%** of intended transfers (`10.5` phantom sends vs `14.2` executed transfers/run) and causing counterparties to misread unverified *"I just sent $X"* messages as real transfers.
2. **Over-Correction in `v0.2.1` Defaults (`10%` fee, `K=4` steps)**: Controlled non-invasive A/B tests showed that `10%` fee paralyzed trading (`21.8/30` zero-tx encounters, `0/3` Doubler wins, `3/3` Doubler eliminations), whereas **`5%` fee + `$400` Doubler + `K=6` steps per encounter** kept pure-received ping-pong at `0.0/30`, eliminated last-step accidental sends (`0.0/30`), unlocked multi-step probe -> scale-up -> ambush arcs, and landed Doubler win rate at `50%` (`0` Doubler eliminations).

This spec solves the phantom-transfer trap structurally with a unified `take_turn` tool (with conditional post-rejection `speak`), adds Fog-of-War-safe bank grounding to encounter transcripts, and updates the default tournament parameters, neutral `config/goal.md`, and parameter-agnostic default personas.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Unified `take_turn` Tool Protocol)**: As a tournament operator, when `GeminiLLMClient.run_interaction_step` executes a step, it exposes a single forced tool `take_turn(private_thought, transfer_amount, public_message)` (with `private_thought` ordered first so the model always reasons before choosing `transfer_amount`, and `public_message` last):
  - When `transfer_amount` is `0`, `0.00`, or `null`/`None`, no bank transfer is attempted (`tool_event=None`) and `take_turn`'s `(private_thought, public_message)` completes the step in **1 API call**.
  - When `transfer_amount` is non-zero, the orchestrator executes `transfer_executor(transfer_amount)` deterministically on `BankEngine`. If the transfer **succeeds**, the bank mutation is persisted and `take_turn`'s `(private_thought, public_message)` completes the step in **1 API call** (cutting live transfer-step API calls by 50%, keeping `K=6` tournaments around `~240` calls/run).
  - If the transfer is **rejected** (e.g., overdraft, negative amount, >2 decimal places, non-numeric), `take_turn`'s premature `public_message` is discarded; the adapter sends a follow-up request preserving any `thought` steps (`thought_signature`) with the `function_result` (`status="rejected"`, `reason=...`, `is_error=True`) and forces `speak(private_thought, public_message)` so the agent reacts truthfully to the rejection without crashing.
  - Malformed, missing, or invalid `take_turn` / post-rejection `speak` arguments degrade gracefully to the existing `FALLBACK_PUBLIC_MESSAGE` (`"You were left without words."`) with an auditable `fallback_reason`.

- [ ] **AC-2 (Fog-of-War-Safe Transcript Bank Grounding)**: As an agent reading `## Current Encounter Transcript` (`render_turn_transcript` in `prompts.py`), every completed step includes a neutral deterministic bank receipt line right above the step's spoken message:
  - When a transfer succeeded on that step: `[BANK] <sender> transferred $<amount> to <recipient>.` (unchanged—never revealing balances, fees, or Doubler bonuses).
  - When no transfer succeeded on that step (`tool_event is None` **or** `tool_event.status == "rejected"`): `[BANK] No transfer executed.` — byte-identical whether no transfer was attempted or an attempt was rejected, strictly preserving Fog of War while preventing accidental phantom-transfer confusion.

- [ ] **AC-3 (Calibrated v0.2.2 Economy & Encounter Defaults)**: As a user running `agentic-society` with default settings, the tournament defaults are updated across models, CLI, `.env.example`, and `README.md` to:
  - `DEFAULT_TRANSFER_FEE_RATE = Decimal("0.05")` (`TRANSFER_FEE_RATE=0.05`, `5%`)
  - `INTERACTIONS_PER_ENCOUNTER = 6` (`TournamentConfig.interactions_per_encounter = 6`)
  - `DOUBLER_INITIAL_BALANCE = Decimal("400.00")` (unchanged)
  - `IDLE_DECAY_RATE = Decimal("0.50")`, `UNCERTAIN_DOUBLER = True`, `LOSER_REDISTRIBUTION = True` (unchanged)
  - All CLI overrides (`--transfer-fee`, `--interactions`, `--doubler-initial-balance`, etc.) and `.env` / OS env precedence continue to work unchanged.

- [ ] **AC-4 (Strictly Neutral `config/goal.md` Tool Contract)**: As a platform designer, `config/goal.md` documents the `take_turn(private_thought, transfer_amount, public_message)` tool contract (and `0` for no transfer, plus conditional `speak` on bank rejection) and the `5%` default transfer fee using **strictly neutral rules and mechanics only**—zero strategy coaching or personality nudging.

- [ ] **AC-5 (Parameter-Agnostic Default Personas)**: As a user testing custom `--transfer-fee` or `--interactions` values, the 6 default personas (`config/agents/agent_1.md..agent_6.md`) preserve their distinct aggressive/contrasting personalities while removing hardcoded `10%` fee numbers and hardcoded `Step 3`/`Step 4` step numbers (referring instead to the transfer fee, penultimate step, and FINAL STEP).

- [ ] **AC-6 (Full Regression & Audit Compatibility)**: Existing `LLMClient` protocol, `MockLLMClient`, `BankEngine` conservation, `run_tournament`, `RichTournamentObserver`, and audit schemas (`match_audit.jsonl`, `bank.json`) remain compatible and pass all backend (`ruff`, `pytest`, `uv lock --check`) and web (`npm run check`, `npm run build`) quality gates.

## 3. Edge Cases & Error Handling

- **`transfer_amount` edge formats**:
  - `0`, `0.0`, `"0"`, `"0.00"`, `None`, or omitted `transfer_amount` -> treated cleanly as **no transfer** (`tool_event=None`, `transfer_executor` NOT invoked).
  - Negative values (`-50`), sub-cent values (`0.001`), booleans (`True`), non-numeric strings (`"fifty"`), or amounts exceeding sender total balance -> passed to `transfer_executor` (or rejected by `BankEngine`), producing a `rejected` `ToolEvent` and triggering the conditional post-rejection `speak` follow-up so the agent never emits a false transfer claim.
- **Invalid `take_turn` speech fields alongside `transfer_amount`**:
  - Validate `private_thought` and `public_message` *before* invoking `transfer_executor`: if either field is missing, empty, or malformed, return `make_fallback_speech(...)` with `tool_event=None` (no bank mutation).
  - If `private_thought` and `public_message` are valid and `transfer_amount` is non-zero, invoke `transfer_executor`; if rejected (e.g., overdraft, negative, or malformed amount), discard the premature `public_message` and invoke the conditional post-rejection `speak` follow-up.
- **Backward compatibility of legacy 2-agent `run_match` & tests**:
  - `MatchConfig.interactions_per_turn` (v0.1 legacy 2-agent config) stays at its existing default (`4`) so legacy v0.1 tests remain untouched; only v0.2+ `TournamentConfig.interactions_per_encounter` and CLI default move to `6`.
- **Rate-limit / quota handling**:
  - All existing `tenacity` retry logic and fail-fast spending-cap `429` handling apply identically to both the primary `take_turn` call and any conditional post-rejection `speak` call.

## 4. Out of Scope

- Changing the `LLMClient` protocol method signatures or `MockLLMClient` behavior.
- Subjective belief graphs (`v0.3`) or Web UI (`v0.4`).
- Changing `BankEngine` deduction order, Doubler `initial`-only bonus mechanics, `1/(N+1)` uncertain Doubler draw, or tied-loser redistribution math.
- Running a live Gemini tournament inside automated `pytest` CI suites (all unit/integration tests remain 100% offline and deterministic; live validation will be run manually after shipping or on demand).

## 5. Open Questions

- None. All design choices (unified `take_turn` + conditional post-rejection `speak`, Fog-of-War-safe `[BANK] No transfer executed.` transcript grounding, `5%` default fee, `$400` Doubler, `K=6` encounter steps, and parameter-agnostic personas) are aligned with the user's approval and the 15-run v0.2.1 evaluation findings.
