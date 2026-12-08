# Plan 005: Multi-Agent Ledger, Roles & Idle Decay

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

Spec 005 upgrades the pure domain layer (`models.py`), runtime state/roster I/O (`state.py`), and deterministic bank engine (`bank.py`) to support 2–10 agent tournaments, hidden asymmetric roles (`regular` / `doubler`), and end-of-match flat idle decay — with **zero new external dependencies** (stdlib `enum.StrEnum`, `json`, `re`, `decimal.ROUND_HALF_UP`, `pathlib`, plus existing `pydantic` v2).

### Key Design Choices & Trade-offs

1. **Validated `AgentId` Slug + `AgentProfile(id, short_name, prompt_file)`**:
   - Replace `AgentId = Literal["agent_a", "agent_b"]` with an `Annotated[str, BeforeValidator(parse_agent_id)]` matching `^[a-z0-9][a-z0-9_-]{0,31}$`. Prevents path traversal when constructing `state/memories/<id>.md` while keeping `"agent_a"`, `"agent_b"`, `"agent_1"`, `"alice"` valid.
   - `AgentProfile` pairs an immutable `id` with a human/LLM-readable `short_name` (non-empty trimmed, max 32 chars, case-insensitively unique across a roster) and optional relative `prompt_file` (defaulting to `agents/<id>.md`, rejecting absolute paths and `..`).
   - *Alternative considered*: Encoding `(id, short_name)` in filenames (e.g., `agent_1__Alice.md`) or YAML frontmatter. Rejected because filename parsing is brittle and YAML requires adding `PyYAML`; a Pydantic-validated `config/roster.json` uses stdlib `json` and maps cleanly to a future v0.4 database table.

2. **`AgentRole(StrEnum)` + `TransferRecord` Bucket & Bonus Breakdown**:
   - `AgentRole` defines `REGULAR = "regular"` and `DOUBLER = "doubler"` (extensible enum without premature plugin machinery).
   - `TransferRecord` records `from_initial`, `from_received`, `minted_bonus`, and `credited_amount` (all exact 2dp `Decimal` serialized as fixed 2dp strings), plus `encounter: int = Field(default=1, ge=1)`.
   - Model validation enforces `from_initial + from_received == amount` and `credited_amount == amount + minted_bonus`, while providing backward-compatible defaults (`from_initial=amount`, `from_received=0.00`, `minted_bonus=0.00`, `credited_amount=amount`) when legacy v0.1 tests construct `TransferRecord` directly.
   - In `BankEngine.send_money`, when `roles[recipient] == AgentRole.DOUBLER`, `minted_bonus = from_initial` and `credited_amount = amount + minted_bonus`; otherwise `minted_bonus = 0.00` and `credited_amount = amount`. Funds already in `received` can never be re-doubled.

3. **End-of-Match Flat Idle Decay Settlement (`IdleDecaySettlement`)**:
   - `DecayRate` validates finite `Decimal` values in `[0.00, 1.00]` with at most 2 decimal places (1% granularity, matching the 2dp money policy; default `0.50`).
   - `BankEngine.apply_idle_decay(decay_rate=Decimal("0.50"))`:
     - Computes `decayed_amount = (account.initial * rate).quantize(CENT, rounding=ROUND_HALF_UP)` (clamped to `[0.00, account.initial]`).
     - Leaves `received` untouched, updates `initial = initial - decayed_amount`, records per-agent `AgentSettlement` and `IdleDecaySettlement` in `BankState.settlement`, verifies conservation, and persists `state/bank.json` atomically.
     - Double-settlement raises `ValueError`; post-settlement `send_money` returns `TransferResult(status="rejected", reason=...)`.

4. **Generalized Exact Conservation Invariant (`BankState.verify_conservation`)**:
   - `BankState` stores `accounts` (`2 <= N <= 10`), `roles` (matching `accounts.keys()`, defaulting to all `regular` for legacy direct construction), `agent_names` (matching `accounts.keys()`, defaulting to `{id: id}`), `starting_initial: dict[AgentId, NonNegativeMoney] | None = None`, `transfers`, and `settlement: IdleDecaySettlement | None = None`.
   - Whenever `starting_initial` is present (always set by `BankEngine.initialize` and `initialize_match_state`, and required by `BankEngine.load`), `BankState` enforces:
     $$\sum_{a} \text{accounts}[a].\text{total} = \sum_{a} \text{starting\_initial}[a] + \sum_{tx} tx.\text{minted\_bonus} - \text{total\_decayed}$$
   - Checked on `BankState` validation, before every atomic write in `send_money` / `apply_idle_decay`, and on `BankEngine.load`.

5. **Fog-of-War-Safe `render_agent_report` & Non-Breaking Transitional Compatibility**:
   - `format_agent_label(agent_id, agent_names)` returns `f"{short_name} ({agent_id})"` when `short_name != agent_id`, and `agent_id` when equal — giving clear `Alice (agent_1)` labels in tournaments while preserving exact v0.1 output for `agent_a`/`agent_b`.
   - Outgoing lines for senders print only `SENT $<amount> to <recipient_label>` (never exposing `minted_bonus`, `credited_amount`, or recipient role).
   - Incoming lines for recipients print `RECEIVED $<credited_amount> from <sender_label>`, appending ` (sent $<amount> + $<minted_bonus> Doubler bonus)` only when `minted_bonus > 0`.
   - `StatePaths` supports multi-agent mode (`state/memories/<id>.md`, `state/current_encounter.json`, stale memory file cleanup on reset) when `agents` are provided, while keeping `StatePaths.from_dir(state_dir)` working for existing v0.1 callers until Spec 007 migrates `engine.py` and `cli.py`.
   - Keep `ALL_AGENTS = ("agent_a", "agent_b")` and `counterparty_of` intact during Spec 005 so `prompts.py`, `llm.py`, `engine.py`, `ui.py`, and `cli.py` pass with zero regressions (`AC-7`).

## 2. Affected Files

- `backend/`:
  - `backend/src/agentic_society/models.py` — `AgentId` slug validator, `MIN_AGENTS`/`MAX_AGENTS`, `AgentRole`, `AgentProfile`, `parse_decay_rate`/`DecayRate`, `format_agent_label`, extended `TransferRecord`, `AgentSettlement`, `IdleDecaySettlement`, multi-agent `BankState` with `verify_conservation`, `MatchConfig.idle_decay_rate`, `MatchSummaryAuditEvent` optional settlement/roles compatibility.
  - `backend/src/agentic_society/state.py` — `load_roster`, multi-agent `StatePaths` (`memories_dir`, `current_encounter_file`, `memory_file_for`), extended `initialize_match_state` (accepting optional `agents` and `roles`, cleaning stale `state/memories/*.md`).
  - `backend/src/agentic_society/bank.py` — multi-agent `BankEngine.initialize`, conservation-enforcing `BankEngine.load`, `Doubler`-aware `send_money` with post-settlement rejection, `apply_idle_decay`, and role/N-agent Fog-of-War `render_agent_report`.
  - `backend/tests/test_models.py` — TDD tests for AC-1, AC-2, AC-3, AC-4, AC-5 schemas & invariants.
  - `backend/tests/test_state.py` — TDD tests for AC-1 (`load_roster`, multi-agent `StatePaths`, stale memory reset).
  - `backend/tests/test_bank.py` — TDD tests for AC-2, AC-3, AC-4, AC-5, AC-6 (multi-agent transfers, Doubler mixed-bucket & relay anti-exploit, idle decay rounding/guards/rollback, load tamper detection, strict role Fog of War in reports).
- `web/`: None.

## 3. TDD Test Strategy

All tests run offline at $0 cost via `uv run --no-sync --directory backend pytest` using `tmp_path` fixtures and `monkeypatch` for atomic write failure injection (no LLM or network calls).

- `backend/tests/test_models.py`:
  - Valid/invalid `AgentId` slugs (path traversal, spaces, uppercase, >32 chars rejected).
  - `AgentProfile` validation (empty/long `short_name`, absolute/`..` `prompt_file` rejected).
  - `DecayRate` validation (`0.00`, `0.50`, `1.00` valid; `-0.01`, `1.01`, `0.125`, `NaN`, `True` rejected).
  - `TransferRecord` bucket/bonus math validation (`from_initial + from_received == amount`, `credited_amount == amount + minted_bonus`, fixed-2dp JSON serialization, legacy defaults).
  - `BankState` validation (`2..10` agents enforced, `<2` and `>10` rejected, mismatched `roles`/`agent_names`/`starting_initial` keys rejected, generalized conservation violation rejected).
- `backend/tests/test_state.py`:
  - `load_roster` valid 6-agent `roster.json`, default `prompt_file` resolution, and rejection of `<2`/`>10` agents, duplicate `id`, case-insensitive duplicate `short_name`, path traversal `prompt_file`, invalid JSON.
  - Multi-agent `StatePaths` & `initialize_match_state`: creates `state/bank.json` with `roles` & `agent_names` & `starting_initial`, `state/current_encounter.json`, `state/memories/<id>.md`, and cleans up stale memory files from prior larger rosters; preserves v0.1 2-agent default behavior.
- `backend/tests/test_bank.py`:
  - 6-agent `BankEngine.initialize` + transfers across multiple pairs leaving non-participating accounts untouched.
  - `Doubler` transfers: full `initial` transfer doubles (`minted_bonus == amount`), mixed `initial` + `received` doubles only `from_initial`, pure `received` transfer mints `$0.00`, relay chain `A → Doubler → B → Doubler` mints `$0.00` on already-circulated funds, transfers to `regular` mint `$0.00`, conservation holds after every step.
  - `apply_idle_decay`: 50% default, `0%`, `100%`, odd-cent `$0.01` `ROUND_HALF_UP` rounding, `$0.00` remaining `initial`, double-settlement raises `ValueError`, post-settlement `send_money` rejected cleanly, failed atomic replace rolls back in-memory state, conservation holds after settlement.
  - `BankEngine.load` rejects tampered `bank.json` violating generalized conservation or missing `starting_initial`.
  - `render_agent_report` Fog of War: `short_name (id)` formatting, optional decay rule line, third-party transfers hidden, **sender report never contains `minted_bonus`, `credited_amount`, or `"doubler"`**, Doubler recipient report transparently reconciles credited amount + bonus.

## 4. Atomic Task Breakdown

- [ ] **T1**: Add multi-agent domain schemas (`AgentId` slug validation, `AgentRole`, `AgentProfile`, `DecayRate`, `format_agent_label`, extended `TransferRecord`, `AgentSettlement`, `IdleDecaySettlement`, multi-agent `BankState` with generalized conservation, `MatchConfig.idle_decay_rate`) in `models.py` with TDD tests in `test_models.py` (covers AC-1, AC-2, AC-5, AC-7).
- [ ] **T2**: Add `load_roster` and multi-agent `StatePaths` / `initialize_match_state` support (`state/memories/<id>.md`, `current_encounter.json`, stale memory cleanup, backward-compatible 2-agent default) in `state.py` with TDD tests in `test_state.py` (covers AC-1, AC-7).
- [ ] **T3**: Upgrade `BankEngine.initialize`, `BankEngine.load`, and `BankEngine.send_money` in `bank.py` for 2–10 agents, `Doubler` immediate `initial`-only minting, relay anti-exploit, and generalized conservation verification with TDD tests in `test_bank.py` (covers AC-2, AC-3, AC-5, AC-7).
- [ ] **T4**: Implement `BankEngine.apply_idle_decay` and post-settlement transfer rejection / double-settlement guard / atomic rollback in `bank.py` with TDD tests in `test_bank.py` (covers AC-4, AC-5).
- [ ] **T5**: Upgrade `render_agent_report` in `bank.py` for `short_name (id)` labels, optional decay rule notice, N-agent isolation, and strict role Fog of War (hiding bonus/role from senders while reconciling for Doubler recipients) with TDD tests in `test_bank.py` and full-suite regression verification (covers AC-6, AC-7).

## 5. Recommended MCP Servers (Optional)
None needed.
