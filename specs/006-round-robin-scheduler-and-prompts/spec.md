# Spec 006: Round-Robin Scheduler & Multi-Agent Prompts

- **Status**: In Progress
- **Branch**: `feat/006-round-robin-scheduler-and-prompts`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement
Spec 005 upgraded the ledger, roster schemas, hidden `Doubler` payout, and end-of-match idle decay to support 2–10 agent tournaments. However, the scheduling logic and prompt builder still assume a fixed 2-agent (`agent_a` vs. `agent_b`) match with static 200-word memory targets and no hidden role briefings.

Spec 006 introduces the pure, deterministic **round-robin encounter scheduler**, **seeded hidden role assignment**, **dynamic N-scaled memory limits**, and **multi-agent fog-of-war prompt assembly** needed for v0.2's `Round → Encounter → Step` tournament architecture:
- Every unordered pair of `N` agents (`2..10`) meets once per round (`N*(N-1)/2` encounters/round), ordered via the circle/Berger round-robin algorithm for balanced simultaneous pacing and alternating opening speakers across rounds.
- Hidden roles (`regular` / `doubler`) are assigned deterministically via an isolated seeded RNG.
- Rolling memory targets and hard safety caps scale linearly with counterparty count (`N - 1`), preserving exact v0.1 values at `N = 2`.
- Interaction and reflection prompts support arbitrary counterparties with `short_name (id)` labels, tournament roster/progress context, private role briefings, and strict N-agent + role Fog of War.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Balanced Round-Robin Encounter Scheduler)**: As the tournament engine, when I schedule `R >= 1` rounds for `N` agents (`2 <= N <= 10`), then each round contains every unordered pair `{u, v}` exactly once (`N * (N - 1) // 2` encounters), ordered in balanced circle/Berger pairing waves (handling odd `N` with a rotating bye so agents advance evenly without consecutive-play clustering), with fair opener distribution inside each round and flipped opening speakers for each pair on alternating rounds.
- [ ] **AC-2 (Encounter Step Speaker Resolution)**: As the simulation loop, given a scheduled `ScheduledEncounter(round_num, encounter_num, opener, responder)` and `step >= 1`, then odd steps resolve to `opener` (with counterparty `responder`) and even steps resolve to `responder` (with counterparty `opener`), without relying on 2-agent hardcoded IDs.
- [ ] **AC-3 (Seeded Deterministic Role Assignment)**: As a tournament operator, when I assign `num_doublers` hidden `Doubler` roles across `N` agents (`0 <= num_doublers <= N`) with a given integer `seed`, then role assignment uses an isolated RNG (never mutating Python's global `random` state), produces exact role counts, and returns identical mappings across repeated runs with the same inputs.
- [ ] **AC-4 (Dynamic Memory Budget Scaling)**: As the orchestrator, when I query memory limits for `N` agents (`2 <= N <= 10`), then `target_words = 150 + 50 * (N - 1)`, `max_words = 1.5 * target_words`, and `max_chars = 8 * max_words + 100` (giving `200 / 300 / 2,500` at `N = 2` and `400 / 600 / 4,900` at `N = 6`), and `enforce_memory_limits` enforces those dynamic caps cleanly.
- [ ] **AC-5 (Multi-Agent Interaction & Reflection Prompt Assembly)**: As an agent in a multi-agent tournament, my interaction and post-encounter reflection prompts display `short_name (id)` labels for myself, my current counterparty, and transcript entries; show the active tournament roster, `Round / Encounter / Step` progress, public role distribution & idle-decay rule summary, and my dynamic word-count target during reflection; and neutralize closing `</user_strategy>` tags.
- [ ] **AC-6 (Strict Multi-Agent & Role Fog of War in Prompts)**: As an auditor inspecting assembled prompts for any agent `A` across interaction and reflection steps, `A`'s prompt includes `A`'s own private role briefing (explaining `Doubler` `initial`-only doubling when `A` is a Doubler, or `Regular` rules otherwise) and NEVER leaks any other agent's hidden role, any opponent's `private_thought`, any rejected `send_money` event, or any recipient Doubler `minted_bonus` in transcript bank lines.
- [ ] **AC-7 (Non-Breaking Foundation for Spec 007)**: As a developer delivering v0.2 incrementally, after Spec 006 is merged all existing v0.1 callers (`engine.py`, `llm.py`, `ui.py`, `cli.py`) and the full existing test suite continue to pass without regressions while new unit tests thoroughly validate scheduling, role assignment, memory scaling, and multi-agent prompt Fog of War.

## 3. Edge Cases & Error Handling
- **Invalid Scheduler Inputs**: Reject `< 2` or `> 10` agents, duplicate or invalid `AgentId`s, `num_rounds < 1`, or `step < 1` with `ValueError`.
- **Odd Agent Counts (`N = 3, 5, 7, 9`)**: Circle method introduces a virtual bye slot each wave so every pair still meets exactly once per round (`3, 10, 21, 36` encounters/round) and each agent receives exactly one bye per round; no bye ever appears as an actual encounter.
- **Boundary Agent Counts (`N = 2` and `N = 10`)**: `N = 2` yields 1 encounter per round with alternating openers across rounds (`r=1: A→B`, `r=2: B→A`); `N = 10` yields 45 encounters per round (`5` disjoint pairs per wave × `9` waves).
- **Invalid Role Assignment Inputs**: Reject `num_doublers < 0`, `num_doublers > N`, duplicate/invalid agent IDs, or `< 2` / `> 10` agents; allow `num_doublers = 0` (all `regular` classic mode).
- **Prompt Injection & Counterparty Isolation**: Neutralize `</user_strategy>` (case/whitespace variants) in both interaction and reflection prompts; validate that `counterparty != active_agent` when explicitly provided.
- **Role Fog of War on Reflection**: Even during post-encounter reflection (`include_own_thoughts=True`), only `active_agent`'s own `private_thought` and own private role appear; opponent thoughts, rejected tool events, and other agents' roles are strictly absent.

## 4. Out of Scope
- Updating `engine.py` to execute the multi-agent `Round → Encounter → Step` loop, updating `MockLLMClient`, upgrading `ui.py`/`cli.py` (`--rounds`, `--compact`, final leaderboard), and creating the 6 default agent persona files + `config/roster.json` + updated `config/goal.md` (deferred to **Spec 007**).
- Parallel/async execution of disjoint encounters within a wave.
- Subjective belief graph memory (deferred to v0.3).

## 5. Open Questions
- None.
