# Plan 001: Domain Models & Deterministic Bank Engine

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### Package & Module Layout
Rename the starter `backend/src/app/` package to `backend/src/agentic_society/` (updating `backend/pyproject.toml` and `backend/uv.lock` for CI `uv sync --frozen` parity) and organize Spec 001 into three focused modules:

1. **`models.py` — Domain Schemas & Money Validation**
   - Uses `pydantic` v2 with `ConfigDict(extra="forbid")` on all schemas so typos and tampered JSON fail loudly.
   - Defines `parse_money(raw: object) -> Decimal` rejecting `bool`, `None`, `NaN`/`Infinity`, unparseable inputs, and values with >2 significant decimal places (checking `normalized.as_tuple().exponent < -2`), then quantizing to `Decimal("0.01")`.
   - Defines `NonNegativeMoney` (`>= Decimal("0.00")`) and `PositiveMoney` (`>= Decimal("0.01")`) using `PlainSerializer(lambda v: f"{v:.2f}", return_type=str, when_used="json")` so JSON output is lossless fixed-2dp strings (`"1000.00"`) while deserialization accepts strings, ints, valid floats, and `Decimal`.
   - Defines `AgentId = Literal["agent_a", "agent_b"]`, `ALL_AGENTS`, `counterparty_of(agent)`, `AccountBalance` (with computed `total` property), `TransferRecord` (enforcing `sender != recipient`), `BankState` (enforcing exact keys `{"agent_a", "agent_b"}` and exposing `total_money`), `TransferResult`, `ToolEvent` (storing `amount: str` so even invalid rejected tool inputs are auditable), `AgentSpeech` (stripped non-empty strings), `TurnInteraction`, `MatchConfig`, and a discriminated `AuditEvent` union (`interaction`, `memory_update`, `match_summary`).

2. **`state.py` — File Contracts & Atomic Persistence**
   - Defines `StatePaths` (resolving `bank.json`, `current_turn.json`, `memory_a.md`, `memory_b.md`, `match_audit.jsonl` under a configurable `state_dir`).
   - Implements Windows-safe `atomic_write_text(path: Path, content: str)`: creates parent directory if needed, writes UTF-8 to a `NamedTemporaryFile(dir=path.parent, delete=False)`, flushes and `os.fsync`s, **closes the handle before replacing** (required on Windows), calls `os.replace(tmp, path)`, and cleans up the temp file on failure.
   - Implements `initialize_match_state(state_dir: Path, initial_balance: Decimal) -> StatePaths` to create/reset all five state files cleanly.

3. **`bank.py` — Deterministic Bank Engine & Report Renderer**
   - `BankEngine` wraps a `BankState` and `bank_path: Path`, exposing `BankEngine.initialize(bank_path, initial_balance)` and `BankEngine.load(bank_path)`.
   - `send_money(sender: str, recipient: str, amount: object, *, turn: int, step: int) -> TransferResult`:
     - Validates `sender`/`recipient` membership and `sender != recipient`, parses `amount` via `parse_positive_money`, and checks `amount <= sender_account.total`. On any failure, returns `TransferResult(status="rejected", reason=...)` with zero state or disk mutation.
     - On success, builds the updated `BankState` copy first (`from_initial = min(initial, amount)`, `from_received = amount - from_initial`, credit `recipient.received += amount`, sequential `tx_id = len(transfers) + 1`), asserts exact `Decimal` conservation (`next_state.total_money == current_state.total_money`), atomically writes `state/bank.json`, and only then commits `self._state = next_state` in memory (rollback-safe on I/O failure).
   - `render_agent_report(agent: AgentId) -> str`: deterministically formats `agent`'s `initial`, `received`, and `total` balances to 2 decimal places plus a chronological list of completed transfers involving `agent` (or `"No transfers yet."`), strictly omitting counterparty balances and rejected attempts.

### Dependency & Architecture Trade-offs
- **Added dependency (`pydantic>=2.10`) vs. stdlib `dataclasses`**:
  - *Alternative*: Stdlib `dataclasses` + hand-written JSON/Decimal/union validators.
  - *Justification*: `pydantic` v2 is already core to the brief across Specs `001`–`004` (state validation, config validation, and LLM tool/speech schemas), eliminates error-prone manual validation boilerplate, and is a zero-cost open-source library.
- **Dedicated `state.py` vs. placing state reset in `bank.py`**:
  - *Alternative*: Put `current_turn.json`, `memory_*.md`, and `match_audit.jsonl` initialization inside `bank.py`.
  - *Justification*: Separating `state.py` keeps `bank.py` focused strictly on ledger rules and lets Spec `003` reuse `StatePaths` and `atomic_write_text` cleanly without coupling to bank internals.
- **No extra dependencies** for money or config (stdlib `decimal`, `pathlib`, `tempfile`, `os` only).

## 2. Affected Files

- Root:
  - `.gitignore` — add `state/` entry.
- `backend/`:
  - `backend/pyproject.toml` — rename project/wheel package from `app` to `agentic_society`, add `pydantic>=2.10`.
  - `backend/uv.lock` — regenerate via `uv lock` for CI `--frozen` parity.
  - Remove starter `backend/src/app/` and `backend/tests/test_main.py`.
  - Create `backend/src/agentic_society/__init__.py`
  - Create `backend/src/agentic_society/models.py`
  - Create `backend/src/agentic_society/state.py`
  - Create `backend/src/agentic_society/bank.py`
  - Create `backend/tests/test_models.py`
  - Create `backend/tests/test_state.py`
  - Create `backend/tests/test_bank.py`
- `web/`: None.

## 3. TDD Test Strategy

All unit tests run 100% offline, deterministically, and in milliseconds via `uv run pytest` using pytest's `tmp_path` fixture (no external network, no shared mutable `state/` directory):

- **`backend/tests/test_models.py`** (covers **AC-4** serialization, **AC-6**):
  - Money parsing accepts ints, valid floats, 2dp strings, and `Decimal`; rejects `bool`, `None`, `NaN`, `Infinity`, negative/zero (for `PositiveMoney`), `< 0.01`, `1e-6`, and >2dp (`10.125`).
  - JSON serialization of `BankState` emits fixed 2-decimal strings (`"1000.00"`), and `model_validate_json` round-trips both string and numeric JSON inputs cleanly.
  - `BankState` rejects missing agent keys, extra unknown keys, negative balances, or tampered transfer records (`sender == recipient`, non-positive amount).
  - `AgentSpeech` strips/rejects empty or whitespace-only fields; `MatchConfig` validates positive turns/steps/initial balance and non-negative delay; `ToolEvent` and `AuditEvent` discriminated union validate all variants.
- **`backend/tests/test_state.py`** (covers **AC-1**, **AC-4** atomic write):
  - `initialize_match_state` creates missing parent directories and initializes `bank.json`, `current_turn.json` (`[]`), empty `memory_a.md`, `memory_b.md`, and `match_audit.jsonl`.
  - Calling `initialize_match_state` on a populated directory resets all five files cleanly.
  - `atomic_write_text` leaves no stray temp files in the directory and preserves prior file contents if an error occurs mid-write (simulated via monkeypatching `os.replace`).
- **`backend/tests/test_bank.py`** (covers **AC-2**, **AC-3**, **AC-4**, **AC-5**):
  - Deduction order: deducts `initial` first, exact boundary (`amount == initial`), split boundary (`amount == initial + 0.01`), exact full-balance drain (`initial + received == 0.00`).
  - Exact `Decimal` zero-sum conservation across repeated fractional transfers (`0.10`, `0.20`, `33.33`, `66.67`).
  - Graceful rejection (no state/disk mutation, clear `reason`) for `0`, `-10`, `NaN`, `Inf`, `True`, `0.001`, `12.345`, overdraft, unknown agent, and self-transfer.
  - Atomic persistence & strict reload: `BankEngine.load` matches in-memory state after transfers; corrupted JSON or schema-invalid `bank.json` raises explicit errors; failed disk replace does not mutate in-memory state.
  - `render_agent_report`: displays `"No transfers yet."` initially, formats `initial`/`received`/`total` to 2dp, lists chronological sent/received transfers for `active_agent`, and strictly never includes counterparty balance figures or rejected transfer attempts.

## 4. Atomic Task Breakdown

- [x] **T1**: Rename backend package `app` → `agentic_society`, add `pydantic>=2.10` in `backend/pyproject.toml`, update `backend/uv.lock`, and add `state/` to `.gitignore`. *(Covers AC-1 git hygiene & AC-6 package structure)*
- [x] **T2**: Implement `models.py` via TDD (`test_models.py` first) with strict `Decimal` money parsing/fixed-2dp JSON serialization and all core Pydantic v2 domain schemas. *(Covers AC-4 JSON contract & AC-6)*
- [x] **T3**: Implement `state.py` via TDD (`test_state.py` first) with `StatePaths`, Windows-safe `atomic_write_text`, and `initialize_match_state`. *(Covers AC-1 & AC-4 atomic write)*
- [x] **T4**: Implement `BankEngine` in `bank.py` via TDD (`test_bank.py` first) covering `initialize`, `load`, `send_money` validation, `initial`-before-`received` deduction, exact conservation, and atomic persistence. *(Covers AC-2, AC-3, AC-4)*
- [ ] **T5**: Implement `render_agent_report` in `bank.py` via TDD (`test_bank.py` first) covering deterministic per-agent formatting and strict fog-of-war non-leakage. *(Covers AC-5)*

## 5. Recommended MCP Servers (Optional)

None needed (Spec 001 is purely local Python domain logic with zero external services).
