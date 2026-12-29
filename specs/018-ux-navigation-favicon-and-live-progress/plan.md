# Plan 018: Leaderboard Scroll Navigation, Hero Mascot Favicon & Live Tournament Progress Bar

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### 1. Real DB-Backed Live Progress Telemetry (`backend/src/agentic_society/arena/`)
- **Chosen**: Add an optional `TournamentProgress` Pydantic model (`completed_steps`, `total_steps`, `completed_encounters`, `total_encounters`, `started_at`) on `SchedulerStatus.running_progress` (computed ONLY when `self._running_tournament_id is not None` via two tiny indexed `COUNT(*)` queries against `tournament_encounters` and `tournament_steps`, `None` when idle) and add `completed_steps`, `total_steps`, `completed_encounters`, `total_encounters` (default `0`, backwards-compatible) on `TournamentListItem` (plus `completed_steps` / `total_steps` on `TournamentDetail`).
- **Alternatives considered**:
  - *Client-side fake/elapsed-time-only progress bar*: Drifts wildly depending on LLM latency or `INTERACTION_DELAY_SEC`, stalls at 99%, and cannot show actual encounters/steps completed.
  - *WebSockets / SSE streaming*: Unnecessary connection-state complexity for a 1-machine Fly.io app when `App.tsx` already polls `/api/arena/info`.
- **Zero-overhead guarantee**: When no tournament is running, `SchedulerStatus` runs zero extra queries; when running, SQLite WAL `COUNT(*)` on primary-key-prefixed `(tournament_id, ...)` takes `< 0.5ms`.

### 2. Matrix-Bit Native `<progress>` Component & Dynamic ETA (`web/`)
- **Chosen**: Create a reusable `LiveTournamentProgress.tsx` component backed by a native `<progress>` element (`max={100}`, determinate `value` clamped to `[0, 99]` while running, omitted `value` for indeterminate initializing state) styled in `web/src/styles/matrix.css` with separate `::-webkit-progress-bar`, `::-webkit-progress-value`, and `::-moz-progress-bar` rules, a segmented emerald-to-cyan phosphor bar pattern, `container-type: inline-size` + `cqi` `translate` indeterminate motion, and full `prefers-reduced-motion` handling (following Modern Web Guidance).
- **Dynamic ETA helper (`web/src/lib/tournamentProgress.ts`)**: Pure testable function computing `{ percent, isIndeterminate, etaLabel, encounterLabel, stepLabel }`:
  - `completed_steps >= 2` and `elapsedSec > 0`: estimates remaining time from `(elapsedSec / completed_steps) * remaining_steps`, formatted cleanly (`~4m left`, `~45s left`, `<30s left`).
  - `0–1` steps: shows `INITIALIZING...` / `ESTIMATING...` (never `NaN`/`Infinity`).
  - `status === "running"`: caps displayed percentage at `99%` until settlement finishes.
- **Placement**:
  - **TopBlock**: When `scheduler.running_tournament_id` is active, renders a compact clickable `LiveTournamentProgress` bar below the Top-15 Leaderboard (`LIVE MATCH · 44% · E13/30 · ~3m left`). Clicking it opens that tournament in `TOURNAMENTS` and scrolls smoothly to the Bottom Block.
  - **TournamentsTab**: Renders matching `LiveTournamentProgress` in the `RUNNING` left-rail feed card (compact variant) and in the centered Tournament Header when viewing a `running` match (full variant with steps + encounters + ETA).
- **Live Polling & Auto-Refresh (`App.tsx`)**:
  - Poll `/api/arena/info` every `10s` while `running_tournament_id` is non-null (vs. `15s` when idle).
  - Track previous `running_tournament_id` via ref: while running, also refresh `tournaments` (and selected running tournament detail) so the progress bars stay live; the instant `running_tournament_id` transitions from non-null → `null`, call `refreshCoreData()` so Leaderboard, Agents Pool, and Tournaments update automatically, announcing completion via a polite `role="status"` live region.

### 3. Leaderboard-to-Agents Smooth Scroll Navigation (`web/src/App.tsx`)
- **Chosen**: Attach `workspaceRef` to `<main id="arena-workspace" className="... scroll-mt-20">` (clearing the fixed 56px top navbar) and expose a `scrollToWorkspace()` helper that checks `window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches` to pick `behavior: "auto"` vs `"smooth"`.
- **Triggers**:
  - Clicking an agent in the Top-15 Leaderboard (`TopBlock` → `handleSelectAgentFromLeaderboard`) switches to `AGENTS POOL`, selects that agent, and always scrolls to the workspace top.
  - Clicking the live tournament progress bar in `TopBlock` opens that running tournament in `TOURNAMENTS` and scrolls to the workspace top.
  - Cross-tab jumps inside the Bottom Block ("See agent card" / clicking a tournament ID in Agent History) scroll to the workspace top if scrolled below it, keeping the selected item immediately visible.

### 4. Hero Mascot Favicon (`web/public/favicon.svg`, `web/public/favicon.ico`, `web/index.html`)
- **Chosen**: Hand-craft a crisp `32×32` `web/public/favicon.svg` directly mirroring `mascot-hero.webp` (dark `#050807` rounded badge with subtle emerald rim, glowing cyan antenna orb, white rounded robot helmet, dark visor, glowing `#4ade80` eyes & smile, and warm gold coin gleam) so it stays razor-sharp at `16×16` pixels in browser tabs. Generate a matching multi-size (`16×16`, `32×32`) `web/public/favicon.ico` via ephemeral `uvx --from pillow` (zero new repo dependencies) so legacy `/favicon.ico` requests serve a real icon instead of `index.html`. Link both in `web/index.html`.

## 2. Affected Files

- `backend/`:
  - `backend/src/agentic_society/arena/models.py` — add `TournamentProgress`, `SchedulerStatus.running_progress`, step/encounter progress fields on `TournamentListItem` & `TournamentDetail`.
  - `backend/src/agentic_society/arena/scheduler.py` — populate `running_progress` in `get_status()` when `self._running_tournament_id` is set.
  - `backend/src/agentic_society/arena/replay.py` — populate `completed_steps`, `total_steps`, `completed_encounters`, `total_encounters` on `TournamentListItem` and `completed_steps`, `total_steps` on `TournamentDetail`.
  - `backend/tests/test_arena_runner.py` & `backend/tests/test_arena_replay_api.py` — TDD unit & API tests verifying live running progress counts, `None` when idle, and zero regression on completed/failed matches.
- `web/`:
  - `web/public/favicon.svg` *(new)* & `web/public/favicon.ico` *(new)* — Hero mascot vector + ICO favicons.
  - `web/index.html` — add `<link rel="icon">` tags for `/favicon.svg` and `/favicon.ico`.
  - `web/src/api/types.ts` — add `TournamentProgress` and optional progress fields on `SchedulerStatus`, `TournamentListItem`, `TournamentDetail`.
  - `web/src/lib/tournamentProgress.ts` *(new)* — pure progress percentage, clamping (`<= 99%` while running), and dynamic ETA formatting helpers.
  - `web/src/components/LiveTournamentProgress.tsx` *(new)* — Matrix-bit native `<progress>` bar component (compact & detailed variants, determinate & indeterminate states).
  - `web/src/styles/matrix.css` — custom `.mx-progress` track/fill rules (`::-webkit-progress-bar`, `::-webkit-progress-value`, `::-moz-progress-bar`), segmented phosphor styling, `cqi` indeterminate animation, and `prefers-reduced-motion` handling.
  - `web/src/components/TopBlock.tsx` — render clickable `LiveTournamentProgress` when a match is running; wire `onOpenRunningTournament`.
  - `web/src/components/TournamentsTab.tsx` — render compact progress bar in `RUNNING` feed card and detailed progress bar in running Tournament Header.
  - `web/src/App.tsx` — `workspaceRef` + `scroll-mt-20` + `scrollToWorkspace()` on leaderboard/live-bar clicks; faster 10s live polling while running + auto-refresh & polite status announcement on completion.
  - `web/tests/tournamentProgress.test.ts` *(new)*, `web/tests/TopBlock.test.tsx`, `web/tests/TournamentsTab.test.tsx`, `web/tests/App.test.tsx` — offline Vitest tests covering progress math, `<progress>` rendering, smooth-scroll behavior, favicon links, and completion auto-refresh.

## 3. TDD Test Strategy

All tests run 100% offline with zero network/API dependencies:
- `backend/tests/test_arena_runner.py` & `test_arena_replay_api.py`:
  - Verify `SchedulerStatus.running_progress` is `None` when idle and accurately reports `completed_steps`, `total_steps`, `completed_encounters`, `total_encounters`, and `started_at` while a tournament row has `status='running'` with partial encounters/steps.
  - Verify `GET /api/tournaments` and `GET /api/tournaments/{id}` include exact step/encounter progress counts for both running and completed matches.
- `web/tests/tournamentProgress.test.ts`:
  - Verify percentage clamping (`0%` at `0` steps, `99%` cap while running even if `completed_steps >= total_steps`, `100%` when completed), indeterminate fallback when `total_steps <= 0`, and ETA formatting (`INITIALIZING...` at 0–1 steps, seconds/minutes formatting at >= 2 steps).
- `web/tests/TopBlock.test.tsx` & `web/tests/TournamentsTab.test.tsx`:
  - Verify `TopBlock` renders a native `<progress>` bar with percentage/ETA when `running_tournament_id` is set and invokes `onOpenRunningTournament` on click.
  - Verify `TournamentsTab` renders native `<progress>` bars in both the `RUNNING` feed item and the running Tournament Header.
- `web/tests/App.test.tsx`:
  - Verify clicking an agent in the Top-15 Leaderboard switches to `AGENTS POOL`, selects that agent, and calls `scrollIntoView` on `#arena-workspace` (with `"smooth"` normally and `"auto"` under `prefers-reduced-motion: reduce`).
  - Verify `web/index.html` references `/favicon.svg` and `/favicon.ico`, and both files exist in `web/public/`.
  - Verify auto-refresh triggers `refreshCoreData` when a running tournament transitions to idle.

## 4. Atomic Task Breakdown

- [x] **T1**: Add backend live tournament progress telemetry (`TournamentProgress`, `SchedulerStatus.running_progress`, step/encounter counts on `TournamentListItem` & `TournamentDetail`) with TDD tests (`backend/`).
- [x] **T2**: Create custom Hero Mascot `web/public/favicon.svg` + `web/public/favicon.ico`, link in `web/index.html`, and add Vitest + build verification (`web/`).
- [x] **T3**: Build `tournamentProgress.ts` ETA/clamping helper, Matrix-bit `.mx-progress` CSS styles, and `LiveTournamentProgress.tsx` native `<progress>` component with TDD tests (`web/`).
- [x] **T4**: Wire `LiveTournamentProgress` into `TopBlock.tsx` & `TournamentsTab.tsx`, add smooth-scroll navigation from Leaderboard/live-bar clicks in `App.tsx`, and add live 10s polling + automatic refresh on tournament completion with full TDD coverage (`web/`).

## 5. Recommended MCP Servers (Optional)

None needed — all backend and frontend work is testable offline via FastAPI `TestClient`, `pytest`, and `vitest` + React Testing Library.
