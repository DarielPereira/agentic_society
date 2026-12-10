# Spec 011: v0.3 Belief Graph LLM Adapter, Engine Wiring, `--memory-mode` CLI & Rich Belief Matrix

- **Status**: In Progress
- **Branch**: `feat/011-belief-graph-llm-engine-and-ui`
- **Owner**: DarielPereira / Antigravity

## 1. Goal & Problem Statement

Spec 010 established the pure deterministic foundation for v0.3 Subjective Belief Graphs (`beliefs.py`, `build_belief_reflection_prompt`, and atomic `state/beliefs/<id>.json` persistence). However, live and mock tournaments still run exclusively on flat Markdown rolling memory (`state/memories/<id>.md`).

This second and final `v0.3` spec wires Subjective Belief Graphs end-to-end across the LLM adapter, tournament orchestrator, audit log, CLI configuration, and terminal UI—while preserving a clean `--memory-mode graph|markdown` toggle so `graph` mode can be directly A/B-benchmarked against `v0.2.2` `markdown` mode on identical seeds at zero extra API cost (`240` calls/run).

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (`MemoryMode` & `BeliefUpdateAuditEvent` Schemas)**: As a developer and future `v0.4` replay consumer, `models.py` defines:
  - `MemoryMode(StrEnum)` with values `GRAPH = "graph"` and `MARKDOWN = "markdown"`.
  - `TournamentConfig.memory_mode: MemoryMode = Field(default=MemoryMode.GRAPH)` and `TournamentSetupAuditEvent.memory_mode: MemoryMode = Field(default=MemoryMode.GRAPH)`.
  - `BeliefUpdateAuditEvent` (`event_type: Literal["belief_update"] = "belief_update"`, `turn`, `encounter`, `agent`, `belief_graph: AgentBeliefGraph`, `truncated: bool = False`, `prompt_sent: str | None = None`, `fallback_reason: str | None = None`) registered in the `AuditEvent` discriminated union so every post-encounter belief graph snapshot round-trips cleanly in `state/match_audit.jsonl`.

- [ ] **AC-2 (`LLMClient.reflect_belief_graph` & Forced `update_beliefs` Tool)**: As a simulation engine, `llm.py` defines `BeliefReflectionResult(patch: BeliefGraphPatch | None, fallback_reason: str | None)` and `LLMClient.reflect_belief_graph(prompt: AssembledPrompt) -> BeliefReflectionResult`:
  - `GeminiLLMClient.reflect_belief_graph` executes a **single stateless (`store=False`) forced tool call** (`tools=[_UPDATE_BELIEFS_TOOL]`, `tool_choice` forced to `["update_beliefs"]`) validated against the real `google-genai` Interactions SDK schema, using the same `tenacity` transient retry and fail-fast spending-cap `429` handling.
  - Missing or malformed `update_beliefs` arguments degrade gracefully to `BeliefReflectionResult(patch=None, fallback_reason=...)` without crashing.
  - `MockLLMClient` implements `reflect_belief_graph` with optional scripted `belief_patch_scripts` and a deterministic default patch (updating the current counterparty's belief cleanly so `--mock` works out of the box in `graph` mode).

- [ ] **AC-3 (Dual-Mode `run_tournament` Orchestrator)**: As a tournament operator, `run_tournament` in `engine.py` supports both `MemoryMode.GRAPH` (default) and `MemoryMode.MARKDOWN`:
  - In `graph` mode:
    - Tracks exact per-pair `encounters_met` and `last_round_met`.
    - Before each interaction step, loads `state/beliefs/<active_agent>.json`, refreshes Layer 1 (`refresh_verified_layer`) so intra-encounter transfers appear immediately, renders via `render_belief_graph_for_prompt`, and passes the rendered text as `memory_text` into `build_interaction_prompt`.
    - After each encounter completes, for each participant (`opener`, `responder`): refreshes Layer 1 with the updated encounter count and round, builds `build_belief_reflection_prompt(...)`, calls `llm_client.reflect_belief_graph(...)`, applies `apply_belief_patch(...)` when `patch is not None` (preserving existing Layer-2 beliefs when `patch is None` on fallback), persists `state/beliefs/<agent>.json` atomically, appends `BeliefUpdateAuditEvent` to `state/match_audit.jsonl`, and notifies the observer.
    - Populates `TournamentResult.final_belief_graphs: dict[AgentId, AgentBeliefGraph] | None` (dict in `graph` mode, `None` in `markdown` mode) and passes `belief_graphs` to `observer.on_tournament_complete(...)`.
  - In `markdown` mode: preserves the exact `v0.2.2` Markdown rolling-memory behavior (`state/memories/<id>.md` + `MemoryAuditEvent`) unchanged.

- [ ] **AC-4 (`--memory-mode` CLI Flag & `.env` Precedence)**: As a CLI user, `cli.py` adds `--memory-mode {graph,markdown}` and `MEMORY_MODE` `.env`/OS env support following strict `CLI > OS env > .env > default (graph)` precedence, failing cleanly with a clear error message on invalid values.

- [ ] **AC-5 (Rich Startup Banner & End-of-Match Belief & Suspicion Matrix)**: As a terminal spectator, `RichTournamentObserver` in `ui.py`:
  - Displays `Memory: graph` (or `markdown`) in the startup banner.
  - In verbose mode, prints concise `Updated beliefs/<agent>.json` indicators (showing belief/claim count, truncation, or fallback notes) when running in `graph` mode.
  - In `on_tournament_complete`, when `belief_graphs` is provided (both verbose and `--compact`), renders a compact Windows-safe (`box.ASCII`) **Final Belief & Suspicion Summary** table below the Tournament Leaderboard listing each agent (with actual role), trusted peers (`high`/`medium`), distrusted peers (`low`), Doubler suspects (`likely_doubler`/`possible_doubler`), and recorded claim count.

- [ ] **AC-6 (Docs, `.env.example`, and Full CI Quality Gates)**: `.env.example` documents `MEMORY_MODE=graph`, `README.md` documents v0.3 belief graphs and `--memory-mode`, real-repo CLI smoke tests exercise both `graph` and `markdown` modes cleanly, and all `backend/` and `web/` CI checks pass.

## 3. Edge Cases & Error Handling

- **Malformed LLM `update_beliefs` payloads**: If Gemini returns a missing tool call, non-dict arguments, invalid enum value (e.g., `trust="super_high"`), or malformed nested list item, `GeminiLLMClient.reflect_belief_graph` catches `ValidationError` and returns `BeliefReflectionResult(patch=None, fallback_reason=...)`. The engine still saves the freshly refreshed Layer-1 verified stats while preserving all prior Layer-2 beliefs/claims intact and logging `fallback_reason` in `BeliefUpdateAuditEvent`.
- **Backward compatibility of `TournamentObserver`**: `on_tournament_complete(self, bank_state: BankState, seed: int, belief_graphs: Mapping[AgentId, AgentBeliefGraph] | None = None)` defaults `belief_graphs=None` so existing unit tests and custom observers continue working seamlessly.
- **Strict Fog of War in `graph` mode**: Every `InteractionAuditEvent.prompt_sent` and `BeliefUpdateAuditEvent.prompt_sent` must never leak another agent's `private_thought`, another agent's belief graph, third-party transfers, rejected overdraft details, or hidden Doubler role/bonus to Regulars.
- **No extra API calls**: Each post-encounter reflection still makes exactly **1** LLM call per participant (`240` calls/run at `N=6, R=2, K=6`).

## 4. Out of Scope

- Web UI interactive graph rendering, database storage, and auth (`v0.4`).
- Modifying `config/goal.md` rules or default personas (already neutral and v0.3-compatible).
- Live Gemini API calls inside automated `pytest` suites (all tests remain 100% offline/deterministic; live `graph` vs `markdown` A/B evaluation will run separately after implementation!).

## 5. Open Questions

- None. All design decisions (`MemoryMode` toggle defaulting to `graph`, forced `update_beliefs` delta-patch tool, audit log snapshots, and Rich end-of-match Belief & Suspicion Matrix) are aligned with the user's preferences.
