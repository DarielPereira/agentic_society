# Plan 003: Match Engine, Ephemeral Turn Log & Rolling Memory

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### Module Architecture (`backend/src/agentic_society/engine.py`)
Wire the existing modules (`models.py`, `state.py`, `bank.py`, `prompts.py`, `llm.py`) into one focused, headless orchestration module with **zero new dependencies**:

1. **Prompt Config Loading**
   - `MatchPrompts(goal: str, agent_a: str, agent_b: str)` frozen dataclass with `strategy_for(agent: AgentId) -> str`.
   - `load_match_prompts(config_dir: Path) -> MatchPrompts`: reads `goal.md`, `agent_a.md`, `agent_b.md`, failing fast with `FileNotFoundError` (naming the missing file) or `ValueError` (if blank) **before** touching runtime `state/`.

2. **Decoupled Observability (`MatchObserver` Protocol)**
   - `@runtime_checkable class MatchObserver(Protocol)` with 5 typed lifecycle hooks:
     - `on_match_start(config: MatchConfig, bank_state: BankState) -> None`
     - `on_interaction(interaction: TurnInteraction, fallback_reason: str | None) -> None`
     - `on_memory_updated(turn: int, agent: AgentId, memory_text: str, truncated: bool, fallback_reason: str | None) -> None`
     - `on_turn_complete(turn: int) -> None`
     - `on_match_complete(bank_state: BankState) -> None`
   - `NullMatchObserver`: no-op default so headless callers and tests need no boilerplate.
   - `MatchResult`: frozen dataclass returning `bank_state`, `state_paths`, `total_interactions`, and `final_memories`.

3. **Deterministic Scheduling, Persistence & Pacing**
   - `opening_speaker_for_turn(turn: int) -> AgentId` (`agent_a` on odd turns, `agent_b` on even turns) and `speaker_for_step(turn: int, step: int) -> AgentId`.
   - `_save_current_turn(path, interactions)`: serializes via `TypeAdapter(list[TurnInteraction])` and writes atomically via `atomic_write_text` after every step (`1..K`) and resets to `"[]\n"` after both agents complete end-of-turn reflection.
   - `_append_audit_event(path, event)`: serializes via `TypeAdapter(AuditEvent)` and appends a single flushed JSON line to `state/match_audit.jsonl`.
   - `_maybe_sleep(delay_sec, sleep_fn)`: sleeps `config.interaction_delay_sec` (when `> 0`) between every consecutive LLM call—after each interaction step (`1..K`), between `agent_a` and `agent_b` reflections, and after `agent_b`'s reflection on turns `1..T-1`, skipping after Turn `T`'s final reflection (`T * K + 2 * T - 1` total sleeps when `delay > 0`).

4. **Core Entry Point (`run_match`)**
   - `run_match(config: MatchConfig, llm_client: LLMClient, *, observer: MatchObserver | None = None, audit_prompts: bool = True, sleep_fn: Callable[[float], None] = time.sleep) -> MatchResult`
   - Validates prompts -> initializes fresh state & `BankEngine` -> fires `on_match_start` -> executes `T × K` turn loop with orchestrator-bound `transfer_executor` -> runs `agent_a` then `agent_b` rolling memory reflection & atomic `memory_{a|b}.md` overwrite -> resets `current_turn.json` to `[]` -> logs `MatchSummaryAuditEvent` & fires `on_match_complete`.

### Design & Cost Trade-offs
- **Function (`run_match`) + focused helpers vs. stateful `MatchEngine` class**:
  - *Alternative*: Stateful `MatchEngine` class holding mutable turn/step counters.
  - *Justification*: A stateless `run_match(...)` entry point keeps match state strictly scoped to one run, prevents accidental cross-run state leakage, and is simpler to test and compose.
- **Zero new dependencies**: Uses only Python stdlib (`time`, `dataclasses`, `pathlib`, `typing`) plus existing internal modules and `pydantic`.

## 2. Affected Files

- `backend/`:
  - Create `backend/src/agentic_society/engine.py`
  - Create `backend/tests/test_engine.py`
- `web/`: None.

## 3. TDD Test Strategy

All tests in `backend/tests/test_engine.py` run 100% offline using `tmp_path`, `MockLLMClient`, and a recording `sleep_fn` (zero network, zero real sleep):

- **Config validation & state safety (AC-1)**:
  - Missing `goal.md`, `agent_a.md`, or `agent_b.md` raises `FileNotFoundError` and leaves any pre-existing `state/` untouched.
  - Blank/whitespace prompt file raises `ValueError` without touching `state/`.
- **Speaker scheduling, turn loop & pacing (AC-2, AC-6)**:
  - Odd turns start with `agent_a`, even turns start with `agent_b`, speakers strictly alternate across steps `1..K` (tested on `1×1` and `3×3` / `2×4` grids).
  - Recording observer verifies exact callback sequence: `on_match_start` -> `K × on_interaction` -> `on_memory_updated(agent_a)` -> `on_memory_updated(agent_b)` -> `on_turn_complete` -> ... -> `on_match_complete`.
  - Recording `sleep_fn` verifies exact sleep count (`T * K + 2 * T - 1` when `delay > 0`, `0` when `delay == 0`).
- **Ephemeral turn log lifecycle (AC-3)**:
  - Custom observer inspects `state/current_turn.json` on disk during every `on_interaction` (asserting exact length `1, 2, ..., K`) and during `on_turn_complete` (asserting `[]` immediately after turn reset).
- **Rolling memory continuity & fallbacks (AC-4)**:
  - Verifies Turn 1 memory starts empty, `memory_a.md` and `memory_b.md` are overwritten cleanly at end of Turn 1, Turn 2 interaction AND reflection prompts contain Turn 1's memory verbatim, and blank reflection preserves prior memory with `fallback_reason` recorded.
- **Unredacted audit log & end-to-end Fog of War (AC-5)**:
  - Every line of `state/match_audit.jsonl` validates via `TypeAdapter(AuditEvent)` with exact counts (`T*K` interactions + `2*T` memory updates + `1` match summary), respects `audit_prompts=True` vs `audit_prompts=False`, and proves across a multi-turn match with transfers, rejected overdrafts, and a `"You were left without words."` protocol fallback that:
    - Agent A's `private_thought` tokens and rejected overdraft details NEVER appear in any `prompt_sent` for Agent B (interaction or reflection), and vice versa.
    - Total money in `state/bank.json` equals `2 * initial_balance` (`Decimal` exact) throughout and at match end.

## 4. Atomic Task Breakdown

- [ ] **T1**: Implement `MatchPrompts`, `load_match_prompts`, speaker scheduling helpers, `MatchObserver` protocol, `NullMatchObserver`, and `MatchResult` in `engine.py` via TDD (`test_engine.py` first). *(Covers AC-1, AC-2 speaker order, AC-6 observer contract)*
- [ ] **T2**: Implement `run_match` core `T × K` turn loop, atomic `current_turn.json` accumulation & turn-end reset to `[]`, and injectable `sleep_fn` pacing via TDD (`test_engine.py` first). *(Covers AC-2, AC-3, AC-6)*
- [ ] **T3**: Implement end-of-turn rolling memory reflection (`agent_a` then `agent_b`), atomic `memory_{a|b}.md` overwrites, and `state/match_audit.jsonl` logging (`audit_prompts` toggle) via TDD (`test_engine.py` first). *(Covers AC-4, AC-5)*
- [ ] **T4**: Add comprehensive end-to-end integration tests in `test_engine.py` proving all 4 MVP Acceptance Criteria together (multi-turn Fog of War via `match_audit.jsonl`, Bank Integrity + overdrafts, live `current_turn.json` lifecycle, rolling memory continuity, and mid-match graceful fallback resilience). *(Covers AC-1–AC-6 end-to-end)*

## 5. Recommended MCP Servers (Optional)

None needed (purely local Python orchestration wiring existing internal modules).
