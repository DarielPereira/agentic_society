# Spec 010: v0.3 Subjective Belief Graph Models, Verified Layer, Delta Merge & Prompt Rendering

- **Status**: In Progress
- **Branch**: `feat/010-belief-graph-models-and-state`
- **Owner**: DarielPereira / Antigravity

## 1. Goal & Problem Statement

In multi-agent (`N = 2..10`) social persuasion tournaments, flat Markdown rolling memory (`state/memories/<id>.md`) blurs **verified bank ledger facts** with **unverified gossip/claims**, loses provenance of *who* made a claim or accusation, forces fast models (`gemini-3.5-flash-lite`) to re-parse prose every step to track per-opponent cashflows and suspicions, and provides no machine-readable structure for post-match analytics or future `v0.4` web replay visualization.

This first of two `v0.3` specs establishes the pure, deterministic core of **per-agent Subjective Belief Graphs** with zero new dependencies:
- **Layer 1 (Deterministic Verified Subgraph)**: Recomputed solely by Python from `BankState` and encounter history for `active_agent` only—strictly Fog-of-War safe and never editable by the LLM.
- **Layer 2 (Subjective Belief & Claim Graph)**: Updated via compact **delta patches** (merged deterministically in Python so `gemini-3.5-flash-lite` never accidentally erases notes about uninvolved opponents), enforcing strict word/char/claim caps.
- **Prompt Rendering & Atomic State Persistence**: Cleanly separates verified facts from unverified claims in interaction prompts, prepares the delta-patch reflection prompt, and persists per-agent graphs atomically to `state/beliefs/<agent_id>.json`.

*(Spec 011 will wire the LLM `update_beliefs` adapter, tournament engine loop, `--memory-mode graph|markdown` CLI toggle, audit log snapshots, and Rich end-of-match belief summary table.)*

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Strict Two-Layer Belief Graph Schemas)**: As a developer, `backend/src/agentic_society/beliefs.py` defines strict Pydantic v2 models (`extra="forbid"`) with lossless 2-decimal `Decimal` JSON serialization:
  - Enums:
    - `TrustLevel`: `unknown | low | medium | high`
    - `SuspectedRole`: `unknown | regular | possible_doubler | likely_doubler`
    - `ClaimKind`: `claimed_doubler | accused_defector | reported_payout | alliance_offer | future_promise | other`
    - `ClaimStance`: `unverified | believed | doubted | contradicted`
  - `VerifiedCounterpartyStats`: `encounters_met` (`int >= 0`), `sent_count` (`int >= 0`), `total_sent` (`NonNegativeMoney`), `received_count` (`int >= 0`), `total_received` (`NonNegativeMoney`), `net_flow` (`SignedMoney`, equal to `total_received - total_sent`), `last_round_met` (`int | None`).
  - `OpponentBelief`: `trust: TrustLevel`, `suspected_role: SuspectedRole`, `note: str` (empty allowed; capped deterministically on merge).
  - `AttributedClaim`: `claim_id: int` (`>= 1`), `source: AgentId`, `subject: str` (valid `AgentId` or literal `"tournament"`), `kind: ClaimKind`, `summary: str`, `round: int` (`>= 1`), `stance: ClaimStance`.
  - `AgentBeliefGraph`: `agent_id: AgentId`, `verified: dict[AgentId, VerifiedCounterpartyStats]`, `beliefs: dict[AgentId, OpponentBelief]`, `claims: list[AttributedClaim]`, `strategic_plan: str`, `next_claim_id: int` (`>= 1`).
  - `BeliefGraphPatch` (delta-patch input from LLM): `belief_updates: list[OpponentBeliefUpdate]` (target `agent_id` + `trust`/`suspected_role`/`note`), `new_claims: list[NewClaimInput]` (`source`, `subject`, `kind`, `summary`, `stance`), `claim_stance_updates: list[ClaimStanceUpdate]` (`claim_id`, `stance`), `strategic_plan: str | None` (`None` preserves existing plan).

- [ ] **AC-2 (Deterministic Fog-of-War-Safe Verified Layer)**: As a tournament engine, `initialize_belief_graph(agent_id, roster)` initializes every other roster agent with zero verified stats and `unknown` beliefs (never including `agent_id` itself), and `refresh_verified_layer(graph, bank_state, encounters_met, last_round_met)` recomputes `graph.verified` strictly from `bank_state.transfers` involving `graph.agent_id`:
  - `total_sent` sums raw `tx.amount` where `tx.sender == agent_id`; `total_received` sums net credited receipts (`tx.credited_amount` when `agent_id` is `DOUBLER` or `tx.amount - tx.fee_amount` — i.e., `tx.credited_amount` which equals what entered `agent_id`'s own `received` balance!); `net_flow = total_received - total_sent`.
  - **Strict Fog of War**: Transfers where `agent_id` is neither sender nor recipient are completely ignored; when `agent_id` is a sender, `total_sent` never reflects the recipient's hidden `Doubler` bonus or recipient balance; subjective `beliefs`, `claims`, and `strategic_plan` remain untouched by `refresh_verified_layer`.

- [ ] **AC-3 (Deterministic Delta-Patch Merge & Hard Caps)**: As a simulation engine, `apply_belief_patch(graph, patch, *, current_round, roster, max_claims, max_note_words, max_claim_words, max_plan_words, max_plan_chars)` merges a `BeliefGraphPatch` into a copy of `graph` without mutating the input:
  - Updates ONLY the targeted counterparties in `patch.belief_updates` (preserving all unmentioned counterparties' beliefs intact so fast models never forget prior opponents).
  - Gracefully ignores invalid targets (self-targeting `agent_id`, unknown non-roster IDs in `belief_updates` or `new_claims`, or unknown `claim_id`s in `claim_stance_updates`) rather than crashing the match.
  - Auto-assigns monotonically increasing `claim_id`s (`next_claim_id`) for `new_claims`, stamps `round = current_round`, skips empty summaries, updates existing claim stances cleanly, and evicts oldest claims FIFO when `len(claims) > max_claims` (where `belief_limits_for_roster(num_agents)` scales `max_claims` and `max_plan_words` linearly with `N`, e.g., `max_claims = max(8, 2 * (N - 1) + 4)` -> `14` at `N=6`, `max_plan_words = 60 + 15 * (N - 1)` -> `135` words at `N=6`).
  - Deterministically truncates over-long `note` (`<= 25` words), claim `summary` (`<= 20` words), and `strategic_plan` (`<= max_plan_words` / `max_plan_chars`), returning `(updated_graph, truncated: bool)` with `truncated=True` whenever any text was clipped or claims were evicted.

- [ ] **AC-4 (Clean Two-Section Prompt Rendering & Delta-Patch Reflection Prompt)**: As an agent,
  - `render_belief_graph_for_prompt(graph, *, agent_names)` renders a compact, strictly neutral Markdown view cleanly separating:
    1. `### Verified Ledger Relations (Bank Ground Truth)` — per-counterparty encounters met, sent/received counts & totals, and net flow (using `ShortName (id)` labels).
    2. `### Subjective Opponent Beliefs` — per-counterparty `trust`, `suspected_role`, and `note`.
    3. `### Attributed Claims & Rumors (Unverified Dialogue)` — chronological `[#id | R<round>] <source> about <subject> (<kind>, <stance>): <summary>` list (or `"None recorded."`).
    4. `### Strategic Plan` — current rolling `strategic_plan` (or `"No strategic plan yet."`).
  - `build_belief_reflection_prompt(...)` in `prompts.py` assembles a strictly Fog-of-War-sanitized post-encounter reflection prompt providing the agent's existing rendered belief graph, live bank summary, own `<user_strategy>`, private role briefing (when enabled), and sanitized completed encounter transcript (including own `private_thought` only, never opponent's thoughts or rejected attempts), instructing the agent to emit a compact delta patch via `update_beliefs` using strictly neutral wording (zero strategy coaching).

- [ ] **AC-5 (Atomic Belief Graph State Persistence)**: As a simulation engine, `StatePaths` in `state.py` adds `beliefs_dir` (`state/beliefs/`), `belief_files` (`state/beliefs/<id>.json`), and `belief_file_for(agent_id)`, and `initialize_match_state(...)` cleanly resets/removes stale `state/beliefs/*.json` files on fresh tournament start, alongside `save_belief_graph(path, graph)` and `load_belief_graph(path)` using Windows-safe `atomic_write_text`.

- [ ] **AC-6 (Full Regression & Quality Gates)**: All existing v0.1/v0.2/v0.2.2 tests continue passing unchanged (`ruff check`, `ruff format --check`, `pytest`, `uv lock --check`, `web/` `npm run check && npm run build`).

## 3. Edge Cases & Error Handling

- **Self-targeting or prompt-injection IDs**: If an opponent tries prompt injection to make an agent insert a bogus `agent_99` or self-entry into `belief_updates` or `new_claims`, `apply_belief_patch` silently filters out any `source` not in `roster` and any `subject` not in `roster | {"tournament"}` (and any `belief_updates` targeting `graph.agent_id` or non-roster IDs), setting `truncated=False` unless text/claims were clipped.
- **Duplicate/empty claim summaries**: Blank or whitespace-only `new_claims[].summary` entries are ignored without consuming a `claim_id`; duplicate `(source, subject, kind, summary.casefold())` claims update the existing claim's `round` and `stance` in place rather than bloating the claims list.
- **Preserving `strategic_plan` on `None` or blank patch**: If `patch.strategic_plan is None` or blank whitespace, `apply_belief_patch` preserves `graph.strategic_plan` rather than wiping it out.
- **Exact `Decimal` arithmetic on `VerifiedCounterpartyStats`**: `total_sent`, `total_received`, and `net_flow` use 2-decimal `Decimal` quantization (`CENT`) and serialize as fixed 2dp strings (`"50.00"`, `"-12.50"`) matching `bank.json` conventions.
- **Legacy 2-agent `StatePaths.from_dir`**: Populates `beliefs_dir` and `belief_files` for `agent_a`/`agent_b` cleanly without breaking any existing v0.1 `StatePaths` callers or tests.

## 4. Out of Scope

- LLM adapter `reflect_belief_graph` / `update_beliefs` tool execution (`llm.py`), `engine.py` integration, `BeliefUpdateAuditEvent`, `--memory-mode` CLI flag, and Rich end-of-match belief summary table — all cleanly scoped to **Spec 011** (`feat/011-belief-graph-llm-engine-and-ui`).
- Graph databases (Neo4j/SQLite) or external graph libraries (`networkx`).
- Web UI graph visualization (`v0.4`).

## 5. Open Questions

- None. All design choices (two-layer deterministic verified + LLM subjective graph, Python-merged delta patches, Fog-of-War isolation, linear N-scaling caps, and 2-spec split `010` -> `011`) are aligned with the user's approval.
