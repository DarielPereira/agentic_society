# Spec 005: Multi-Agent Ledger, Roles & Idle Decay

- **Status**: In Progress
- **Branch**: `feat/005-multi-agent-ledger-roles-and-decay`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement
MVP v0.1 proved deterministic banking, strict Fog of War, and rolling memory for a fixed 2-agent (`agent_a` vs. `agent_b`), zero-sum match. In that zero-sum setting, hoarding `$1,000` is a passive Nash equilibrium and the ledger cannot represent multi-agent tournaments.

Spec 005 upgrades the core domain models, state initialization, and deterministic bank engine to support **v0.2 Multi-Agent Tournament Mechanics**:
- Dynamic rosters of **2 to 10 agents** identified by `(id, short_name)` pairs.
- Hidden asymmetric roles starting with **`regular`** and **`doubler`** (immediate `+100%` bonus minted strictly on the `initial`-bucket portion of incoming transfers, eliminating infinite relay exploits while enabling multi-round trust probes).
- Configurable **end-of-match flat idle decay** on unspent `initial` balances (default **50%**), leaving `received` funds untouched.
- A generalized exact `Decimal` ledger conservation invariant and strict N-agent + role Fog of War in per-agent bank reports.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Dynamic Multi-Agent Roster & State Layout)**: As a tournament operator, when I define 2 to 10 agents via `(id, short_name)` pairs (or load a roster manifest such as `config/roster.json`), then domain schemas (`AgentProfile`, `BankState`, `TransferRecord`, `ToolEvent`, `MatchConfig`, and `StatePaths`) validate and persist dynamic agent IDs and short names, and match state initialization cleanly resets `state/bank.json`, the active transcript file, per-agent memory files (`state/memories/<id>.md`), and `state/match_audit.jsonl`.
- [ ] **AC-2 (Multi-Agent Transfers & Bucket Breakdown)**: As the simulation engine, when any registered agent calls `send_money` to another registered agent, then `BankEngine` enforces `initial`-before-`received` deduction, records exact 2-decimal `from_initial`, `from_received`, `minted_bonus`, and `credited_amount` fields in `TransferRecord` (serialized as fixed 2dp strings), rejects invalid/overdraft/unknown/self transfers without mutating state, and persists `state/bank.json` atomically before returning.
- [ ] **AC-3 (Hidden `Doubler` Role Mechanics)**: As the bank authority, when a transfer is sent to an agent with role `"doubler"`, then `BankEngine` immediately mints a bonus equal strictly to `from_initial` (`minted_bonus = from_initial`, `credited_amount = amount + minted_bonus`) into the recipient's `received` bucket; transfers funded from `received` or sent to `"regular"` agents mint `$0.00` bonus, preventing infinite relay doubling loops.
- [ ] **AC-4 (End-of-Match Flat Idle Decay Settlement)**: As the tournament engine, when I settle a match via `BankEngine.apply_idle_decay(decay_rate)` (`0.00 <= decay_rate <= 1.00`, default `0.50`), then each agent's remaining `initial` balance is reduced by `decay_rate` using deterministic cent-level `Decimal` rounding (`ROUND_HALF_UP` on decayed amount), `received` balances remain untouched, a full per-agent settlement breakdown is persisted atomically in `state/bank.json`, repeat settlement is rejected with a clear error, and post-settlement transfers are rejected cleanly.
- [ ] **AC-5 (Generalized Ledger Conservation Invariant)**: As an auditor, after every transfer and after end-of-match idle decay settlement (as well as upon `BankEngine.load`), the bank enforces exact `Decimal` conservation:
  `sum(account.total) == sum(starting_initial) + sum(tx.minted_bonus) - total_decayed`, raising an explicit integrity error before persisting if violated.
- [ ] **AC-6 (Strict Multi-Agent & Role Fog of War in Bank Reports)**: As an agent receiving a live bank report from `render_agent_report`, I see only my own balances (`initial`, `received`, `total`), the configured idle-decay rule (when provided), and transfers where I am the sender or recipient formatted with `short_name (id)` labels. Outgoing lines for a sender NEVER reveal the recipient's `minted_bonus`, `credited_amount`, or hidden role; incoming lines for a Doubler recipient transparently reconcile the credited total with the Doubler bonus; transfers between two third-party agents never appear.
- [ ] **AC-7 (Non-Breaking Foundation for Specs 006–007)**: As a developer delivering v0.2 incrementally, after Spec 005 is merged all existing v0.1 modules (`prompts.py`, `llm.py`, `engine.py`, `ui.py`, `cli.py`) and the full existing test suite continue to pass without regressions while new tests cover all multi-agent, role, and decay behaviors.

## 3. Edge Cases & Error Handling
- **Invalid Roster Definitions**: Reject `< 2` or `> 10` agents, duplicate `id`s, case-insensitively duplicate or blank `short_name`s, unsafe `id` characters (must match safe slug `^[a-z0-9][a-z0-9_-]{0,31}$` to prevent path traversal in `state/memories/<id>.md`), or malformed JSON in `roster.json`.
- **Mixed-Bucket Transfer to Doubler**: If sender has `initial = $60.00`, `received = $100.00` and sends `$100.00` to a Doubler, `from_initial = $60.00`, `from_received = $40.00`, `minted_bonus = $60.00`, and recipient's `received` increases by `$160.00`.
- **Relay Anti-Exploit Check**: If `A` sends `$100.00` (`initial`) to Doubler `D` (`D` gets `$200.00` in `received`), `D` sends `$200.00` (`received`) to `B` (who already spent all `initial`), and `B` sends `$200.00` (`received`) back to `D`, then `minted_bonus = $0.00` on the return leg.
- **Odd-Cent Decay Rounding**: When `initial = $0.01` and `decay_rate = 0.50`, `decayed_amount = $0.01` (`ROUND_HALF_UP`), `initial_after = $0.00`, and `decayed_amount` is always bounded within `[0.00, initial]`.
- **Extreme Decay Rates**: `decay_rate = 0.00` records a valid zero-decay settlement; `decay_rate = 1.00` decays 100% of remaining `initial` to `$0.00` while preserving `received`; negative, `> 1.00`, `NaN`/`Infinity`, or boolean rates raise `ValueError`.
- **Atomic Write Rollback**: If writing `state/bank.json` fails during `send_money` or `apply_idle_decay`, in-memory `BankEngine` state remains unchanged.
- **Post-Settlement Immutability**: Calling `send_money` after settlement returns a clean `TransferResult(status="rejected", reason=...)`; calling `apply_idle_decay` a second time raises `ValueError`.
- **Role & Account Consistency**: `BankState` rejects mismatched key sets between `accounts`, `roles`, and `agent_names`, and `BankEngine.load` rejects corrupted `bank.json` files whose balances violate the generalized conservation invariant.

## 4. Out of Scope
- Round-robin pairing scheduler, seeded random role assignment, and multi-agent prompt assembly / dynamic memory caps (deferred to **Spec 006**).
- Multi-agent tournament execution loop (`Round → Encounter → Step`), `MockLLMClient` updates, `--compact` CLI rendering, final leaderboard UI, and shipping the 6 default agent persona files + updated `config/goal.md` (deferred to **Spec 007**).
- Additional asymmetric roles beyond `regular` and `doubler` (e.g., *Auditor*, *Saboteur*).
- Per-cycle progressive decay, databases, or web UI (`web/`).

## 5. Open Questions
- None.
