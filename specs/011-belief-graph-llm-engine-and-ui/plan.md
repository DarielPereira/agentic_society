# Plan 011: v0.3 Belief Graph LLM Adapter, Engine Wiring, `--memory-mode` CLI & Rich Belief Matrix

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### 1.1 Zero-Circular-Import Audit & Config Schemas (`models.py` + `beliefs.py`)
- **Chosen Design**:
  - Add `MemoryMode(StrEnum)` (`graph | markdown`), `TournamentConfig.memory_mode = MemoryMode.GRAPH`, and `TournamentSetupAuditEvent.memory_mode = MemoryMode.GRAPH` in `models.py`.
  - Relocate the pure Pydantic belief data models (`TrustLevel`, `SuspectedRole`, `ClaimKind`, `ClaimStance`, `VerifiedCounterpartyStats`, `OpponentBelief`, `AttributedClaim`, `AgentBeliefGraph`, `OpponentBeliefUpdate`, `NewClaimInput`, `ClaimStanceUpdate`, `BeliefGraphPatch`) into `models.py` and re-export them from `beliefs.py` (keeping all belief logic—`belief_limits_for_roster`, `initialize_belief_graph`, `refresh_verified_layer`, `apply_belief_patch`, `render_belief_graph_for_prompt`—in `beliefs.py`).
  - Add `BeliefUpdateAuditEvent` (`event_type: Literal["belief_update"] = "belief_update"`) directly to the `AuditEvent` discriminated union in `models.py`.
- **Why this beats alternatives**: Avoids any circular import between `models.py` and `beliefs.py` in any import order while keeping `TypeAdapter(AuditEvent)` 100% strongly typed for both `state/match_audit.jsonl` validation and future `v0.4` replay consumers.

### 1.2 Forced Single-Call `update_beliefs` Reflection Tool (`llm.py`)
- Add `BeliefReflectionResult(patch: BeliefGraphPatch | None = None, fallback_reason: str | None = None)` and `reflect_belief_graph(self, prompt: AssembledPrompt) -> BeliefReflectionResult` to `LLMClient`.
- **`GeminiLLMClient.reflect_belief_graph`**:
  - Calls `self._create_interaction(..., store=False, tools=[_UPDATE_BELIEFS_TOOL], generation_config={"tool_choice": {"allowed_tools": {"mode": "any", "tools": ["update_beliefs"]}}})`.
  - Validates `arguments` against `BeliefGraphPatch.model_validate(raw_args)`. Missing tool call, non-dict arguments, or `ValidationError` return `BeliefReflectionResult(patch=None, fallback_reason=...)` cleanly (preserving prior Layer-2 beliefs).
  - Reuses the exact `_create_interaction` retry + fail-fast spending-cap `429` wrapper — **zero extra API calls** (`1` reflection call per participant = `240` calls/run at `N=6, R=2, K=6`).
- **`MockLLMClient.reflect_belief_graph`**:
  - Accepts optional `belief_patch_scripts: Sequence[BeliefGraphPatch | None] | None = None` and records reflection prompts into `recorded_reflection_prompts`.
  - When unscripted, extracts the counterparty agent ID from the reflection header (when present) and emits a deterministic `BeliefGraphPatch` (setting `trust=MEDIUM`, concise note, and updated `strategic_plan`) so offline `--mock` tournaments exercise the entire graph pipeline at `$0` cost.

### 1.3 Dual-Mode Tournament Orchestrator (`engine.py`)
- In `run_tournament`:
  - Track `encounters_met: dict[AgentId, dict[AgentId, int]]` and `last_round_met: dict[AgentId, dict[AgentId, int]]` per agent across completed encounters.
  - **When `config.memory_mode == MemoryMode.GRAPH`**:
    - Before each interaction step: load `state_paths.belief_file_for(active_agent)`, call `refresh_verified_layer(...)` against live `bank.state` (so intra-encounter transfers immediately appear in Verified Ledger Relations!), render with `render_belief_graph_for_prompt(graph, agent_names=agent_names)`, and pass as `memory_text` into `build_interaction_prompt`.
    - After each encounter completes (for `opener` and `responder`): increment `encounters_met[agent][other]` and set `last_round_met[agent][other] = enc.round_num`; load and refresh Layer 1; assemble `build_belief_reflection_prompt(...)`; invoke `llm_client.reflect_belief_graph(...)`; if `patch is not None`, merge via `apply_belief_patch(..., current_round=enc.round_num, roster=roster_ids)` (otherwise preserve existing Layer 2 with `truncated=False`); save atomically via `save_belief_graph`; append `BeliefUpdateAuditEvent` to `state/match_audit.jsonl`; notify `observer.on_memory_updated(...)` with a concise rendered representation.
    - Return `final_belief_graphs` on `TournamentResult` and pass `belief_graphs=final_belief_graphs` to `observer.on_tournament_complete(...)`.
  - **When `config.memory_mode == MemoryMode.MARKDOWN`**:
    - Preserves exact v0.2.2 Markdown memory path (`state/memories/<id>.md` + `MemoryAuditEvent`, `final_belief_graphs=None`).
- Backward compatibility: `TournamentObserver.on_tournament_complete` adds `belief_graphs: Mapping[AgentId, AgentBeliefGraph] | None = None` with default `None`; `TournamentResult.final_belief_graphs: dict[AgentId, AgentBeliefGraph] | None = None` defaults to `None`.

### 1.4 CLI Flag & Rich End-of-Match Belief & Suspicion Matrix (`cli.py`, `ui.py`)
- `cli.py`: Add `--memory-mode {graph,markdown}` CLI flag and `MEMORY_MODE` `.env` / OS env parser (`CLI > OS env > .env > default graph`).
- `ui.py`:
  - Update startup banner title to `Agentic Society - Multi-Agent Tournament (v0.3)` and include `Memory: graph` (or `markdown`) on the Structure/Mode line.
  - In `RichTournamentObserver.on_memory_updated`, show `beliefs/<agent>.json` when `config.memory_mode == MemoryMode.GRAPH` (tracking `self._memory_mode` from `on_tournament_start`) and `memories/<agent>.md` in `markdown` mode.
  - In `RichTournamentObserver.on_tournament_complete`, when `belief_graphs` is provided, render a compact `box.ASCII` **Final Belief & Suspicion Summary** table below the Tournament Leaderboard:
    - Columns: `Agent`, `Actual Role`, `Trusted (High/Med)`, `Distrusted (Low)`, `Doubler Suspects`, `Claims`.
    - Sorted in leaderboard rank order so spectators can immediately compare who accurately spotted the Doubler vs. who won/got eliminated!

## 2. Affected Files
- `backend/`:
  - `backend/src/agentic_society/models.py`
  - `backend/src/agentic_society/beliefs.py`
  - `backend/src/agentic_society/llm.py`
  - `backend/src/agentic_society/engine.py`
  - `backend/src/agentic_society/cli.py`
  - `backend/src/agentic_society/ui.py`
  - `backend/tests/test_models.py`
  - `backend/tests/test_llm.py`
  - `backend/tests/test_engine.py`
  - `backend/tests/test_cli.py`
  - `backend/tests/test_ui.py`
- Config & docs:
  - `.env.example`
  - `README.md`
- `web/`: None (CI checks still verified).

## 3. TDD Test Strategy

All tests run 100% offline with `$0` API cost:
- `backend/tests/test_models.py`: `MemoryMode` enum validation, `TournamentConfig().memory_mode == MemoryMode.GRAPH`, `TournamentSetupAuditEvent.memory_mode`, and `BeliefUpdateAuditEvent` JSON round-trip via `TypeAdapter(AuditEvent)`.
- `backend/tests/test_llm.py`:
  - `GeminiLLMClient.reflect_belief_graph` validates request payload against `CreateModelInteraction.model_validate`, forces `tools=["update_beliefs"]`, parses valid `BeliefGraphPatch`, and degrades gracefully (`patch=None, fallback_reason=...`) on missing tool call, non-dict args, or invalid enum values.
  - `MockLLMClient.reflect_belief_graph` supports scripted patches, scripted `None` fallback, and deterministic unscripted default patches.
- `backend/tests/test_engine.py`:
  - End-to-end 3-agent `run_tournament` in `graph` mode: verifies live Layer-1 verified cashflow refresh, delta-patch merging persisted in `state/beliefs/<id>.json`, `BeliefUpdateAuditEvent` snapshots in `match_audit.jsonl`, strict Fog of War across all interaction & belief-reflection prompts, graceful Layer-2 preservation on `patch=None` fallback, and `TournamentResult.final_belief_graphs`.
  - End-to-end 3-agent `run_tournament` in `markdown` mode: verifies `MemoryAuditEvent` + `state/memories/<id>.md` still work unchanged and `final_belief_graphs is None`.
- `backend/tests/test_cli.py` & `backend/tests/test_ui.py`:
  - `--memory-mode` CLI > OS env > `.env` > default (`graph`) precedence and invalid-value error handling.
  - `RichTournamentObserver` startup banner (`Memory: graph`) and **Final Belief & Suspicion Summary** table rendering (trusted/distrusted/Doubler suspects/claim counts).
  - Real-repo CLI smoke test exercising both `--memory-mode graph` (default) and `--memory-mode markdown`, plus `.env.example` check (`MEMORY_MODE=graph`).

## 4. Atomic Task Breakdown

- [x] **T1**: Add `MemoryMode`, relocate pure belief schemas to `models.py` (re-exported in `beliefs.py`), and add `BeliefUpdateAuditEvent` to `AuditEvent` with TDD in `test_models.py` (`AC-1`).
- [ ] **T2**: Implement `BeliefReflectionResult`, `_UPDATE_BELIEFS_TOOL`, and `LLMClient.reflect_belief_graph` in `llm.py` (`GeminiLLMClient` & `MockLLMClient`) with SDK-validated TDD in `test_llm.py` (`AC-2`).
- [ ] **T3**: Wire dual-mode (`graph` / `markdown`) execution, live Layer-1 refresh, belief persistence, `BeliefUpdateAuditEvent` logging, and `final_belief_graphs` in `engine.py` with TDD in `test_engine.py` (`AC-3`).
- [ ] **T4**: Add `--memory-mode` / `MEMORY_MODE` in `cli.py` and startup banner + **Final Belief & Suspicion Summary** table in `ui.py` with TDD in `test_cli.py` and `test_ui.py` (`AC-4`, `AC-5`).
- [ ] **T5**: Update `.env.example`, `README.md`, and dual-mode repo smoke tests in `test_cli.py`, and run full backend + web CI checks (`AC-6`).

## 5. Recommended MCP Servers (Optional)

None needed.
