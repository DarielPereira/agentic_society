# Spec 027: Public Live Scoreboard, Empty Canvas Placeholder, TP Column & Agent Global Rank

- **Status**: In Progress
- **Branch**: `feat/027-live-public-scoreboard-and-placeholder`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

Four targeted UX and visibility improvements across live tournaments, agent creation, leaderboard labels, and agent profiles:

1. **Public live tournament scoreboard, Doubler reveal & live Balance Graph**: Currently, `replay.py` hides `role`, `doubler_agent_id`, `total_sent`, `total_received`, and `balance_history` from non-developer viewers while `status == "running"`. Because agent prompts and roles are locked before a match starts and spectators cannot influence gameplay, live spectator telemetry should be publicly visible to all visitors.
2. **Empty Canvas shadowed placeholder text**: In `CreateAgentModal.tsx`, clicking `Empty Canvas` currently inserts `// Anything starting with "//" ...` as editable textarea text instead of leaving the field truly empty and displaying both the motivating creation line and the `//` stripping hint as shadowed `placeholder` text that disappears automatically when typing.
3. **Clearer leaderboard column abbreviation (`TP`)**: The desktop Top-15 Leaderboard uses `GP` (Games Played) even though its tooltip says *"Tournaments played"*; renaming it to **`TP`** (and matching the Agents Pool list card) makes terminology consistent across the arena.
4. **Global Rank in the selected Agent Card**: When more than 15 agents compete in the pool, agents ranked `#16+` do not appear in the Top-15 Leaderboard. Surfacing each agent's **`global_rank`** (and `total_ranked_agents`) directly inside the selected Agent Card in `AgentsTab.tsx` lets any player see exactly where an agent stands globally.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Public Live Scoreboard, Doubler Reveal & Live Balance Graph — Backend)**:
  - During a `running` tournament (`GET /api/tournaments` & `GET /api/tournaments/{id}`), **all viewers** (anonymous, regular, and developer) receive:
    - `doubler_agent_id` and each participant's `role` (`regular` / `doubler`).
    - Live cumulative `total_sent` and `total_received` derived from persisted succeeded `tournament_steps`.
    - Live `current_balance` (`initial_balance - total_sent + total_received`, rounded `ROUND_HALF_UP` to 2dp) on `TournamentParticipantSummary` (zero DB migration), while `final_balance` and `final_rank` remain `None` until settlement.
    - Live `balance_history` (Balance Graph trajectory per encounter so far) updating automatically on every 10s poll.
    - Participants ordered by live `current_balance` descending (ties broken by `seat_index`) while `status == "running"`.
  - **Unchanged privacy & FoW invariants**:
    - `GET /api/tournaments/{id}/pov/{agent_id}` still enforces registered-agent ownership, still blocks non-developers while `running` (`409`), and still strips `total_sent`, `total_received`, and `current_balance` from `TournamentPovReplay.participants` so POV payloads preserve strict Fog of War.
    - `GET /api/tournaments/{id}/omniscient` remains strictly developer-only (`401`/`403`).
    - Failed tournament `error_message` remains strictly developer-only.
- [ ] **AC-2 (Live Scoreboard & Balance Graph UI — Frontend)**:
  - In `TournamentsTab.tsx`, when viewing a `running` tournament, the standings table displays:
    - Live provisional rank (`#1..#N` in live order) instead of `—`.
    - Live `Role`, `Start`, `Sent`, `Received`, and a **`Current`** column header (instead of `Final`) showing each agent's live `$current_balance` (switching back to `Final` with decay/`ELIM` once `completed`).
    - Working `BALANCE GRAPH` view populated with live `balance_history` for all visitors.
- [ ] **AC-3 (Empty Canvas Shadowed Placeholder Hint)**:
  - In `web/src/lib/strategyTemplates.ts` & `CreateAgentModal.tsx`:
    - Clicking **`Empty Canvas`** resets `textarea.value` strictly to `""`.
    - The `<textarea>` `placeholder` (shadowed text that vanishes as soon as typing begins) includes both the motivating creation line and the `//` stripping hint (`Select Guided Creation above for commented tips & examples, or write your strategy from scratch.\n// Anything starting with "//" is just a hint for you and is automatically stripped before your agent sees it.`).
    - **`Guided Creation`** keeps the `// Anything starting with "//" ...` hint at the top and ends with `// Remember, anything starting with "//" is just a hint for you and is automatically stripped before your agent sees it.`.
- [ ] **AC-4 (`TP` Label for Tournaments Played)**:
  - Desktop Top-15 Leaderboard (`TopBlock.tsx`) displays **`TP`** instead of `GP` (keeping the `"Tournaments played (last N matches)"` tooltip).
  - Agents Pool directory cards (`AgentsTab.tsx`) display **`TP`** instead of `GP` for consistency.
- [ ] **AC-5 (Global Ranking in Selected Agent Card)**:
  - Backend (`service.py`, `models.py`): `GET /api/agents/{agent_id}` (`AgentDetail`) includes `global_rank: int | None` (exact 1-indexed rank using the identical deterministic leaderboard sort key as `get_leaderboard`) and `total_ranked_agents: int` (total eligible ranked agents in the active scoring mode; `global_rank` is `None` when the agent has fewer than `leaderboard_min_matches` completed matches).
  - Frontend (`AgentsTab.tsx`, `types.ts`): Displays a prominent **`RANK #N / M`** badge (podium-accented for `#1/#2/#3`) or **`UNRANKED`** badge directly in the selected Agent Card header (visible on both desktop and mobile and pinned in the sticky desktop header).
- [ ] **AC-6 (Tests & Full CI-Parity Validation)**:
  - Backend tests verify live public scoreboard/Doubler/Balance Graph/FoW boundaries (`test_arena_replay_fow.py`) and `global_rank` / `total_ranked_agents` computation on `GET /api/agents/{id}` (`test_arena_agents.py` / `test_arena_leaderboard.py`).
  - Web tests cover live public `Current` standings in `TournamentsTab.test.tsx`, `Empty Canvas` shadowed placeholder in `Modals.test.tsx`, `TP` column header in `TopBlock.test.tsx`, and `RANK #N / M` / `UNRANKED` badge in `AgentsTab.test.tsx`.
  - Full `backend/` (`ruff`, `pytest`) and `web/` (`eslint`, `tsc --noEmit`, `vitest`, `vite build`) suites pass cleanly.

## 3. Edge Cases & Error Handling

- **Running tournament with 0 completed steps yet**: Every participant shows `total_sent: "0.00"`, `total_received: "0.00"`, `current_balance == initial_balance`, ordered by `current_balance` desc then `seat_index` asc.
- **Agent with 0 completed matches (newly created)**: `global_rank` is `None` and the Agent Card displays `UNRANKED`.
- **More than 15 ranked agents (e.g., rank `#23 / 42`)**: `global_rank` computes over the entire ranked pool (not truncated to Top-15 or Top-50), so rank `#23` displays accurately.
- **Mode isolation**: `global_rank` and `total_ranked_agents` strictly reflect the active `scoring_mode` (`live` vs `mock`), matching `get_leaderboard`.

## 4. Out of Scope

- Live non-developer POV transcript streaming during a `running` match (POV replays remain post-match).
- Database schema migrations (all live balances and global rankings are derived cleanly at read time from existing SQLite tables).
- Git history email trace cleanup (operational step before flipping repo public).

## 5. Open Questions

- None — ready for planning and implementation.
