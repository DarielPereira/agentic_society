# Plan 010: v0.3 Subjective Belief Graph Models, Verified Layer, Delta Merge & Prompt Rendering

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### 1.1 Dedicated `beliefs.py` Module (Zero New Dependencies)
- **Chosen Design**: Place all belief-graph Pydantic models and pure graph operations (`initialize_belief_graph`, `belief_limits_for_roster`, `refresh_verified_layer`, `apply_belief_patch`, `render_belief_graph_for_prompt`) in a dedicated `backend/src/agentic_society/beliefs.py` module backed solely by `pydantic` v2 + Python stdlib (`decimal`, `dataclasses`, `enum`).
- **Why this beats heavier alternatives**:
  - *Alternative A (Graph DB / `networkx`)*: Unnecessary runtime dependency for a `2..10` node graph; hurts portability and slows down JSON serialization for future TypeScript `web/` consumers.
  - *Alternative B (Stuffing all schemas into `models.py`)*: `models.py` is already ~640 lines; separating `beliefs.py` keeps ledger/match domain schemas crisp while giving v0.3 belief logic a focused, easily tested home.

### 1.2 Two-Layer Separation & Fog-of-War Guarantees
- **Layer 1 (`verified: dict[AgentId, VerifiedCounterpartyStats]`)**:
  - Recomputed from scratch on every `refresh_verified_layer(graph, bank_state, encounters_met, last_round_met)` call strictly from `bank_state.transfers` where `tx.sender == agent_id` or `tx.recipient == agent_id`.
  - When `tx.sender == agent_id`: increments `sent_count` and adds `tx.amount` to `total_sent` (never reading `tx.minted_bonus` or recipient balance).
  - When `tx.recipient == agent_id`: increments `received_count` and adds `tx.credited_amount` to `total_received` (which reflects `tx.amount - tx.fee_amount` for Regulars, and `tx.amount - tx.fee_amount + tx.minted_bonus` for the Doubler—matching what actually entered `agent_id`'s own `received` bucket!).
  - Computes exact `net_flow = (total_received - total_sent).quantize(CENT)`.
  - Never mutates Layer 2 (`beliefs`, `claims`, `strategic_plan`).
- **Layer 2 (`beliefs`, `claims`, `strategic_plan`)**:
  - Updated solely via `apply_belief_patch(graph, patch, *, current_round, roster, ...)`:
    - Pure function returning `(updated_graph, truncated: bool)` without mutating input `graph`.
    - `BeliefLimits` scaled linearly by `N`: `max_claims = max(8, 2 * (N - 1) + 4)` (`14` at `N=6`), `max_note_words = 25`, `max_claim_words = 20`, `max_plan_words = 60 + 15 * (N - 1)` (`135` at `N=6`), `max_plan_chars = max_plan_words * 8 + 100`.
    - Invalid/self/non-roster IDs in `belief_updates`, `new_claims`, or unknown `claim_id`s in `claim_stance_updates` are silently ignored so prompt-injection attempts or model slips never crash a tournament.
    - Deduplicates claims matching `(source, subject, kind, summary.casefold())` in place (updating `round` and `stance`) and evicts oldest claims FIFO when exceeding `max_claims`.
    - Uses existing `enforce_memory_limits` (or shared word/char clipper) to bound `note`, `summary`, and `strategic_plan`.

### 1.3 Neutral Prompt Rendering & Delta-Patch Reflection Prompt
- `render_belief_graph_for_prompt(graph, *, agent_names)` outputs 4 cleanly delimited Markdown subsections (`### Verified Ledger Relations (Bank Ground Truth)`, `### Subjective Opponent Beliefs`, `### Attributed Claims & Rumors (Unverified Dialogue)`, `### Strategic Plan`) using `ShortName (id)` labels and fixed 2dp currency strings.
- `build_belief_reflection_prompt(...)` in `prompts.py` reuses `render_turn_transcript(..., include_own_thoughts=True)`, `render_private_role_briefing`, and `wrap_user_strategy` (preserving every Fog-of-War guarantee) and instructs the agent neutrally to call `update_beliefs` with delta updates only (current counterparty + any third parties referenced in dialogue, new attributed claims, stance updates on existing claim IDs, and updated `strategic_plan`).

### 1.4 Atomic State Persistence (`state.py`)
- Extend `StatePaths` with `beliefs_dir: Path` (`state/beliefs/`), `belief_files: Mapping[str, Path]` (`state/beliefs/<id>.json`), and `belief_file_for(agent_id)`.
- `initialize_match_state` removes stale `*.json` files under `state/beliefs/` (multi-agent) and seeds fresh `initialize_belief_graph(pid, roster_ids)` JSON files atomically via `atomic_write_text` (or keeps `state/beliefs/` clean on reset; let's initialize fresh `state/beliefs/<id>.json` for multi-agent matches so disk state is always consistent from step 0!).
- Add `save_belief_graph(path, graph)` and `load_belief_graph(path)` using `atomic_write_text` and `AgentBeliefGraph.model_validate_json`.

## 2. Affected Files
- `backend/`:
  - `backend/src/agentic_society/beliefs.py` *(new)*
  - `backend/src/agentic_society/prompts.py`
  - `backend/src/agentic_society/state.py`
  - `backend/tests/test_beliefs.py` *(new)*
  - `backend/tests/test_prompts.py`
  - `backend/tests/test_state.py`
- `web/`: None (CI check & build still verified before ship).

## 3. TDD Test Strategy

All tests run 100% offline with `$0` API cost:
- `backend/tests/test_beliefs.py`:
  - Schema validation & lossless 2dp `Decimal` JSON round-trip for `AgentBeliefGraph`, `VerifiedCounterpartyStats`, `OpponentBelief`, `AttributedClaim`, and `BeliefGraphPatch` (rejecting extra fields, invalid `net_flow`, bad IDs, invalid subject).
  - `initialize_belief_graph` excludes self and initializes all counterparties to zero stats & `unknown` trust/role.
  - `refresh_verified_layer` computes exact `sent_count`/`total_sent`/`received_count`/`total_received`/`net_flow` with transfer fees and Doubler bonuses, ignores third-party transfers completely, never leaks recipient Doubler bonus to sender, and leaves Layer 2 untouched.
  - `apply_belief_patch` preserves untouched counterparties, ignores self/non-roster/unknown `claim_id` targets safely, auto-increments `next_claim_id`, skips blank summaries, deduplicates matching claims in place, updates existing claim stances, evicts oldest claims FIFO past `max_claims`, clips over-long `note`/`summary`/`strategic_plan`, sets `truncated` accurately, and preserves `strategic_plan` when omitted/blank.
  - `render_belief_graph_for_prompt` formats all 4 sections with `ShortName (id)` labels and empty-state placeholders.
- `backend/tests/test_prompts.py`:
  - `build_belief_reflection_prompt` includes rendered belief graph, live bank report, `<user_strategy>` (with closing-tag neutralization), own `private_thought`s, private role briefing, and strictly excludes opponent `private_thought`s and rejected transfer attempts/reasons (byte-identical `[BANK] No transfer executed.`).
- `backend/tests/test_state.py`:
  - `StatePaths.for_agents` and `StatePaths.from_dir` expose `beliefs_dir`, `belief_files`, and `belief_file_for`.
  - `initialize_match_state` creates fresh `state/beliefs/<id>.json` files and removes stale `*.json` files from prior runs.
  - `save_belief_graph` / `load_belief_graph` round-trip atomically and reject corrupt JSON cleanly.

## 4. Atomic Task Breakdown

- [ ] **T1**: Create `beliefs.py` with strict two-layer Pydantic models, `belief_limits_for_roster`, `initialize_belief_graph`, and Fog-of-War-safe `refresh_verified_layer` with TDD in `test_beliefs.py` (`AC-1`, `AC-2`).
- [ ] **T2**: Implement pure deterministic delta-patch merge (`apply_belief_patch`) with ID sanitization, deduplication, FIFO eviction, and word/char caps in `beliefs.py` with TDD in `test_beliefs.py` (`AC-3`).
- [ ] **T3**: Implement `render_belief_graph_for_prompt` in `beliefs.py` and Fog-of-War-safe `build_belief_reflection_prompt` in `prompts.py` with TDD in `test_beliefs.py` and `test_prompts.py` (`AC-4`).
- [ ] **T4**: Extend `StatePaths`, `initialize_match_state`, `save_belief_graph`, and `load_belief_graph` in `state.py` with TDD in `test_state.py` (`AC-5`, `AC-6`).

## 5. Recommended MCP Servers (Optional)

None needed.
