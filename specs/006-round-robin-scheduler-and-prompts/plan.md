# Plan 006: Round-Robin Scheduler & Multi-Agent Prompts

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

Spec 006 adds a pure, zero-dependency `scheduler.py` module and upgrades `prompts.py` for 2–10 agent tournaments, seeded hidden roles, and N-scaled rolling memory caps — using only Python standard library (`dataclasses`, `random.Random`, `re`, `decimal`) and existing `models.py`.

### Key Design Choices & Trade-offs

1. **Dedicated `scheduler.py` Module (Berger / Circle Round-Robin + Isolated Seeded RNG)**:
   - Place `ScheduledEncounter`, `generate_round_robin_schedule`, and `assign_roles` in a new pure `backend/src/agentic_society/scheduler.py` module rather than overloading `engine.py`. Keeps scheduling and role assignment stateless, independently unit-testable, and reusable by both CLI (Spec 007) and future v0.4 workers.
   - **Circle / Berger Pairing Order**:
     - For `N` agents (`2..10`), pad odd `N` with a virtual `None` bye slot so `m` is even. Fix seat `0` and rotate seats `1..m-1` across `m - 1` waves, skipping pairs containing `None`.
     - Balance openers inside Round 1 (Berger alternation for the fixed seat `0` and `(wave + slot) % 2` for inner seats) so no agent opens every encounter, then flip `(opener, responder)` on even rounds (`round_num % 2 == 0`) so every unordered pair splits openers evenly across even round counts.
     - Optional `seed` shuffles initial seating via a local `random.Random(seed)` without mutating global `random` state.
   - *Alternative considered*: Naive nested loop `for i < j` per round. Rejected because Agent 1 would finish all `N - 1` encounters before later agents play once, creating an unfair liquidity and information timing skew.

2. **Isolated `assign_roles` Function**:
   - `assign_roles(agent_ids, *, num_doublers=1, seed=None) -> dict[str, AgentRole]` validates `2 <= N <= 10`, unique valid `AgentId`s, and `0 <= num_doublers <= N`, samples exactly `num_doublers` agents via `random.Random(seed).sample(...)`, and returns an ordered mapping of all agents (`AgentRole.DOUBLER` or `AgentRole.REGULAR`).

3. **Linear Memory Scaling (`MemoryLimits` & `memory_limits_for_roster`)**:
   - `target_words = 150 + 50 * (num_agents - 1)`
   - `max_words = (target_words * 3) // 2` (`1.5×` exact integer headroom)
   - `max_chars = max_words * 8 + 100`
   - Matches v0.1 identically at `N = 2` (`200 / 300 / 2,500`) and scales cleanly to `N = 6` (`400 / 600 / 4,900`) and `N = 10` (`600 / 900 / 7,300`).

4. **Backward-Compatible Multi-Agent Prompts & Strict Role Fog of War (`prompts.py`)**:
   - Extend `render_turn_transcript`, `build_interaction_prompt`, and `build_reflection_prompt` with optional keyword parameters (`counterparty`, `agent_names`, `roster`, `encounter`, `encounters_per_round`, `agent_role`, `num_doublers`, `idle_decay_rate`, `num_agents`) so all existing v0.1 callers and tests continue working unchanged (`AC-7`).
   - Use `format_agent_label(agent_id, agent_names)` throughout so multi-agent prompts display `Alice (agent_1)` while v0.1 callers still display `agent_a` / `agent_b`.
   - Inject `render_private_role_briefing(agent_role, num_doublers=...)` exclusively for `active_agent` in `system_instruction` (both interaction and reflection prompts), explicitly stating `initial`-only doubling rules for a `Doubler` or public Doubler count for a `Regular` agent — never referencing any other agent's role.
   - Transcript bank lines render `item.tool_event.amount` only (never `minted_bonus` or `credited_amount`), continue hiding rejected `send_money` events, and never expose opponent `private_thought`.

## 2. Affected Files

- `backend/`:
  - `backend/src/agentic_society/scheduler.py` *(new)* — `ScheduledEncounter`, `generate_round_robin_schedule`, `assign_roles`.
  - `backend/src/agentic_society/prompts.py` — `MemoryLimits`, `memory_limits_for_roster`, `render_private_role_briefing`, multi-agent upgrades to `render_turn_transcript`, `build_interaction_prompt`, `build_reflection_prompt`.
  - `backend/tests/test_scheduler.py` *(new)* — TDD tests for AC-1, AC-2, AC-3.
  - `backend/tests/test_prompts.py` — TDD tests for AC-4, AC-5, AC-6, AC-7.
- `web/`: None.

## 3. TDD Test Strategy

All tests run offline at $0 cost via `uv run --no-sync --directory backend pytest` (pure deterministic unit tests, no mocks or external services required).

- `backend/tests/test_scheduler.py`:
  - Round-robin completeness across `N = 2, 3, 4, 5, 6, 7, 8, 9, 10`: every unordered pair meets once per round (`N*(N-1)//2` encounters/round), zero self-encounters, zero bye artifacts.
  - Balanced wave pacing: for even `N`, every contiguous slice of `N // 2` encounters in a round consists of disjoint agents; for odd `N`, every contiguous slice of `(N - 1) // 2` encounters consists of disjoint agents and every agent gets exactly 1 bye per round.
  - Fair opener distribution inside Round 1 (no agent opens all encounters when `N >= 3`), exact opener flip on even rounds (`round 2` flips every pair from `round 1`), and deterministic reproducibility with `seed`.
  - `ScheduledEncounter.speaker_and_counterparty(step)`: odd/even alternation and `step < 1` rejection.
  - `assign_roles`: exact Doubler count (`0`, `1`, `2`, `N`), deterministic reproducibility with `seed`, global `random` state untouched, invalid inputs rejected (`num_doublers < 0`, `> N`, `< 2` or `> 10` agents, duplicates).
- `backend/tests/test_prompts.py`:
  - `memory_limits_for_roster`: exact values at `N = 2, 6, 8, 10`, rejects `N < 2` and `N > 10`.
  - `render_private_role_briefing`: verifies `Doubler` private briefing mentions `initial`-only doubling and secrecy; `Regular` briefing mentions `1x` + public hidden Doubler count (or zero Doublers).
  - Multi-agent `build_interaction_prompt` & `build_reflection_prompt`: verifies `short_name (id)` labels, full roster listing, `Round / Encounter / Step` progress, idle-decay rule notice, dynamic reflection word target (`400 words` for `N = 6`), `counterparty == active_agent` rejection, and `</user_strategy>` neutralization.
  - Strict Multi-Agent & Role Fog of War audit across a 6-agent scenario: confirms neither interaction nor reflection prompts for any `Regular` agent ever contain another agent's secret role, opponent `private_thought`, rejected `send_money` details, or recipient `minted_bonus`.

## 4. Atomic Task Breakdown

- [x] **T1**: Create `scheduler.py` with `ScheduledEncounter` (`speaker_and_counterparty`) and `generate_round_robin_schedule` (Berger/circle algorithm for even & odd `2..10` agents, balanced openers, alternating round flips, optional seeded seating) with TDD tests in `test_scheduler.py` (covers AC-1, AC-2).
- [x] **T2**: Implement `assign_roles` (isolated seeded RNG, `0..N` Doublers, validation) in `scheduler.py` with TDD tests in `test_scheduler.py` (covers AC-3).
- [x] **T3**: Add `MemoryLimits`, `memory_limits_for_roster`, and `render_private_role_briefing` in `prompts.py` with TDD tests in `test_prompts.py` (covers AC-4, AC-6).
- [x] **T4**: Upgrade `render_turn_transcript`, `build_interaction_prompt`, and `build_reflection_prompt` in `prompts.py` for multi-agent counterparties, `short_name (id)` labels, tournament progress/roster/decay context, dynamic reflection word target, and strict multi-agent + role Fog of War, with TDD tests in `test_prompts.py` and full-suite regression verification (covers AC-5, AC-6, AC-7).

## 5. Recommended MCP Servers (Optional)
None needed.
