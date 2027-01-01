# Plan 027: Public Live Scoreboard, Empty Canvas Placeholder, TP Column & Agent Global Rank

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

All four changes reuse existing SQLite tables and API shapes with **zero DB migrations** and **zero new dependencies**.

### 1.1 Public Live Tournament Scoreboard & Live Balance Graph (`replay.py`, `models.py`, `types.ts`, `TournamentsTab.tsx`)
- **Backend (`models.py`, `replay.py`)**:
  - Add `current_balance: str | None = None` to `TournamentParticipantSummary`.
  - Update `_should_reveal_roles(status, viewer)` to `return status in ("running", "completed") or (viewer is not None and viewer.is_developer)`.
  - Inside `_load_participants`:
    - When `tournament_status == "running"`, compute `current_balance = (initial - sent + received).quantize(CENT)` for each participant and sort `summaries` by `(-Decimal(p.current_balance), p.seat_index)` so the live scoreboard is automatically ranked `#1..#N` in real time.
    - Keep `final_balance` and `final_rank` as `None` while `running` (never conflating live provisional values with settled outcomes).
  - Inside `get_agent_pov`: redact `"current_balance": None` alongside `"total_sent": None, "total_received": None` in `TournamentPovReplay.participants` to preserve strict POV Fog of War.
- **Frontend (`types.ts`, `TournamentsTab.tsx`)**:
  - Add `current_balance?: string | null` to `TournamentParticipantSummary`.
  - In `TournamentsTab.tsx`, when `selectedTournament.status === "running"`:
    - Change the balance column header from `Final` to **`Current`**.
    - Display live provisional rank `#${idx + 1}` (since backend sorts running participants live by `current_balance` desc) and live `$${p.current_balance}` in crisp emerald/cyan live styling.

### 1.2 Agent Global Rank (`models.py`, `service.py`, `types.ts`, `AgentsTab.tsx`)
- **Backend (`models.py`, `service.py`)**:
  - Add `global_rank: int | None = None` and `total_ranked_agents: int = 0` to `AgentDetail`.
  - Extract `_rank_all_agents(conn, *, active_only: bool = False) -> list[LeaderboardEntry]` in `service.py` using the exact existing deterministic sort key (`(-rolling_avg, -win_rate, -survival_rate, -all_time_matches, agent_id)`), and reuse it from both `get_leaderboard` and `_build_agent_detail` so rankings are guaranteed 100% identical with zero drift and no Top-15/Top-50 truncation!
- **Frontend (`types.ts`, `AgentsTab.tsx`)**:
  - Add `global_rank?: number | null` and `total_ranked_agents?: number` to `AgentDetail`.
  - Render a clean **`RANK #N / M`** badge (podium-colored for `#1` amber, `#2` cyan, `#3` emerald, crisp emerald/white for `#4+`) or **`UNRANKED`** badge directly in the selected Agent Card header (`agents-detail-header`), visible on both mobile and desktop and pinned in the sticky desktop header.

### 1.3 Empty Canvas Shadowed Placeholder (`strategyTemplates.ts`, `CreateAgentModal.tsx`)
- Set `empty_canvas` `content: ""` in `strategyTemplates.ts` and export `COMMENT_HINT_LINE`.
- Set the `<textarea>` `placeholder` in `CreateAgentModal.tsx` to:
  ```
  Select Guided Creation above for commented tips & examples, or write your strategy from scratch.
  // Anything starting with "//" is just a hint for you and is automatically stripped before your agent sees it.
  ```
  so clicking `Empty Canvas` leaves `textarea.value === ""`, revealing the shadowed prompt+hint text that automatically vanishes as soon as the user starts typing.
- Keep `COMMENT_HINT_LINE` at the top of `Guided Creation` and end `Guided Creation` with `// Remember, anything starting with "//" is just a hint for you and is automatically stripped before your agent sees it.`.

### 1.4 `TP` Abbreviation (`TopBlock.tsx`, `AgentsTab.tsx`)
- Change desktop leaderboard column label `GP` → **`TP`** in `TopBlock.tsx` (matching its existing `"Tournaments played (last N matches)"` tooltip).
- Change Agents Pool directory card suffix `GP` → **`TP`** in `AgentsTab.tsx`.

## 2. Affected Files

- `backend/`:
  - `backend/src/agentic_society/arena/models.py` *(add `TournamentParticipantSummary.current_balance`, `AgentDetail.global_rank`, `AgentDetail.total_ranked_agents`)*
  - `backend/src/agentic_society/arena/replay.py` *(public live scoreboard/Doubler/current_balance/balance_history + live sorting + POV redaction)*
  - `backend/src/agentic_society/arena/service.py` *(shared `_rank_all_agents` populating `global_rank` & `total_ranked_agents` on `AgentDetail`)*
  - `backend/tests/test_arena_replay_fow.py` *(update & expand live public scoreboard/Doubler/current_balance/FoW tests)*
  - `backend/tests/test_arena_leaderboard.py` *(TDD test for `global_rank` & `total_ranked_agents` beyond Top-15 and unranked agents)*
- `web/`:
  - `web/src/api/types.ts` *(add optional `current_balance`, `global_rank`, `total_ranked_agents`)*
  - `web/src/components/TournamentsTab.tsx` *(render `Current` header, live provisional rank `#1..#N`, and `$current_balance` during `running` matches)*
  - `web/src/components/AgentsTab.tsx` *(render `RANK #N / M` or `UNRANKED` badge in selected Agent Card header + `TP` suffix in directory cards)*
  - `web/src/components/TopBlock.tsx` *(rename `GP` column header to `TP`)*
  - `web/src/lib/strategyTemplates.ts` *(export `COMMENT_HINT_LINE`; set `empty_canvas` content to `""`)*
  - `web/src/components/CreateAgentModal.tsx` *(include motivating line + `COMMENT_HINT_LINE` in `<textarea>` shadowed `placeholder`)*
  - `web/tests/TournamentsTab.test.tsx`, `web/tests/AgentsTab.test.tsx`, `web/tests/TopBlock.test.tsx`, `web/tests/Modals.test.tsx` *(TDD tests for all 4 items)*

## 3. TDD Test Strategy

- `backend/tests/test_arena_replay_fow.py`: verify anonymous viewers on a `running` tournament receive live `doubler_agent_id`, `role`, `total_sent`, `total_received`, `current_balance`, live-sorted order, and `balance_history`, while non-dev live POV still raises `ConflictError` and `TournamentPovReplay.participants` redacts `current_balance`/`total_sent`/`total_received`.
- `backend/tests/test_arena_leaderboard.py`: verify `get_agent_detail` returns exact `global_rank` and `total_ranked_agents` matching leaderboard ordering (including agents ranked outside Top-15 if needed, and `None` for 0-match agents).
- `web/tests/TournamentsTab.test.tsx`: verify running tournament renders `Current` header, `#1..#N` provisional ranks, live `$current_balance`, and `Sent`/`Received` for anonymous visitors (`user={null}`).
- `web/tests/AgentsTab.test.tsx`: verify selected Agent Card displays `RANK #18 / 24` when ranked and `UNRANKED` when `global_rank` is `null`, plus `TP` in directory cards.
- `web/tests/TopBlock.test.tsx`: verify `TP` column header replaces `GP`.
- `web/tests/Modals.test.tsx`: verify `Empty Canvas` sets `value === ""` and `<textarea>` `placeholder` contains both the motivating creation line and `COMMENT_HINT_LINE`.

## 4. Atomic Task Breakdown

- [x] **T1**: Expose public live tournament scoreboard (`role`, `doubler_agent_id`, `total_sent`, `total_received`, live `current_balance` + live ordering, `balance_history`) in `backend/src/agentic_society/arena/models.py` & `replay.py` and render live `Current` standings in `web/src/components/TournamentsTab.tsx` with backend + frontend TDD tests.
- [ ] **T2**: Add `global_rank` & `total_ranked_agents` to `AgentDetail` (`models.py`, `service.py`) and display the Global Rank badge in `web/src/components/AgentsTab.tsx` (plus `TP` label in `TopBlock.tsx` & `AgentsTab.tsx`) with backend + frontend TDD tests.
- [ ] **T3**: Move the `//` stripping hint alongside the motivating creation line into `CreateAgentModal`'s shadowed `placeholder` (`empty_canvas` content `""`) with TDD coverage in `web/tests/Modals.test.tsx`, and run full CI-parity validation across `backend/` and `web/`.

## 5. Recommended MCP Servers (Optional)

None needed.
