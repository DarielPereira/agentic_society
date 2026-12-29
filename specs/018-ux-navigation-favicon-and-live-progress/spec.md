# Spec 018: Leaderboard Scroll Navigation, Hero Mascot Favicon & Live Tournament Progress Bar

- **Status**: In Progress
- **Branch**: `feat/018-ux-navigation-favicon-and-live-progress`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

Now that **Trust me, I'll make you rich** is live on Fly.io (`https://trust-me.fly.dev`), three high-impact UX gaps stand out during everyday use:

1. **Disjointed Leaderboard-to-Agent navigation**: Clicking an agent's name in the Top-15 Leaderboard switches the Bottom Block to `AGENTS POOL` and loads that agent, but the viewport stays scrolled at the Hero/Leaderboard top block—leaving visitors unaware that the agent inspector opened below.
2. **Missing browser tab identity**: There is no custom favicon (`GET /favicon.ico` currently falls back to serving `index.html`), so browser tabs show a generic blank globe icon instead of an unmistakable miniature mark of the arena's hero mascot.
3. **Opaque running-tournament status**: While a 5–8 minute live Gemini tournament executes, the UI only displays a static pulsing dot (`LIVE TOURNAMENT IN PROGRESS`) and a `RUNNING` badge—giving visitors no sense of real progress, how far along the match is, or roughly how long remains, nor refreshing the leaderboard automatically when the match finishes.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Leaderboard Click Smooth-Scroll to Clicked Agent)**: As a visitor, when I click an agent's name in the Top-15 Leaderboard, the app switches the Bottom Block to the `AGENTS POOL` tab, selects that specific agent (syncing `?tab=agents&agent=<id>`), and smoothly scrolls the Bottom Block workspace into view (clearing the fixed top navigation bar, and using instant scroll when `prefers-reduced-motion: reduce` is enabled). Clicking "See agent card" or opening a tournament from an agent's history similarly keeps the workspace top aligned cleanly.
- [ ] **AC-2 (Consistent Hero Mascot Browser Tab Icon)**: As a visitor, the browser tab renders a crisp, high-contrast custom favicon inspired directly by the friendly hero mascot (white rounded robot helmet, glowing cyan antenna orb, dark visor screen, glowing neon-green eyes & smile, and subtle gold coin accent) that stays legible at `16×16` pixels. Both `web/public/favicon.svg` (linked via `<link rel="icon" type="image/svg+xml" href="/favicon.svg" />`) and `web/public/favicon.ico` (`32×32` fallback so `/favicon.ico` serves a real icon instead of the SPA HTML) are bundled into `web/dist` and served cleanly by FastAPI.
- [ ] **AC-3 (Real Backend Live Progress Telemetry)**: As the web client polling `GET /api/arena/info` (and `GET /api/tournaments`), when a tournament is currently `running`, `SchedulerStatus` includes live database-backed progress metrics (`running_progress`: `completed_steps`, `total_steps`, `completed_encounters`, `total_encounters`, `started_at`)—and `TournamentListItem` includes `completed_steps`, `total_steps`, `completed_encounters`, `total_encounters`—derived directly from persisted `tournament_steps` / `tournament_encounters` rows (zero fake timers or speculative drift; `null` when idle).
- [ ] **AC-4 (Matrix-Bit Segmented Live Progress Bar in Top Block & Tournaments Tab)**: As a visitor watching a running tournament:
  - In **TopBlock** (below the Top-15 Leaderboard), the plain `LIVE TOURNAMENT IN PROGRESS` text upgrades to an interactive Matrix-bit segmented phosphor progress bar (`role="progressbar"` with accessible `aria-valuenow`/`aria-valuemax`/`aria-label`), showing exact percentage, encounter/step counter (e.g., `LIVE MATCH · 44% · E13/30`), and an honest dynamic ETA (e.g., `~3m left`, computed from elapsed time once `>= 2` steps complete, showing `ESTIMATING...` on initial steps). Clicking this live bar jumps straight to that running tournament in the `TOURNAMENTS` tab and scrolls smoothly to the Bottom Block.
  - In **TournamentsTab**, both the `RUNNING` tournament card in the left feed and the centered Tournament Header display matching Matrix-bit phosphor progress bars (`ENCOUNTERS X/Y · STEPS A/B · P% · ~ETA`) consistent with the dark emerald/cyan terminal aesthetic and respecting `prefers-reduced-motion: reduce`.
- [ ] **AC-5 (Automatic Live Polling & Completion Refresh)**: As a visitor with the page open while a tournament runs, the SPA polls progress at a faster cadence (~`10s` while running vs. `15s` idle), refreshes the selected running tournament detail so encounters/progress advance live, and automatically refreshes the Leaderboard, Agents Pool, and Tournaments list as soon as the running tournament transitions to completed/idle—without requiring a manual browser reload.

## 3. Edge Cases & Error Handling

- **Zero steps completed (`0 / total_steps`)**: Progress bar displays `0%` (minimum visible leading phosphor pulse so users see it is alive), shows `INITIALIZING...` / `ESTIMATING...` instead of `Infinity` or `NaN` ETA, and never divides by zero.
- **Extra/retry steps or unexpected totals**: Percentage is clamped cleanly to `[0, 100]` (`99%` cap while `status === 'running'` so a bar never sits at `100%` before final settlement finishes!).
- **Missing/legacy `total_steps`**: If `total_steps === 0` or `running_progress` is absent/null (e.g., older mock payloads), the component falls back cleanly to a subtle indeterminate Matrix scan pulse + `LIVE TOURNAMENT IN PROGRESS` without throwing.
- **`prefers-reduced-motion: reduce`**: Disables smooth scroll (`behavior: "auto"`) and disables shimmer/pulse animations on the progress bar.
- **Mobile & narrow viewports**: Progress bar and telemetry wrap cleanly without horizontal overflow (`min-w-0`), and scrolling to the Bottom Block clears the sticky header height cleanly (`scroll-mt-20`).
- **Backend DB performance**: `SchedulerStatus` progress query runs two tiny indexed `COUNT(*)` lookups against `tournament_encounters` and `tournament_steps` ONLY when `self._running_tournament_id is not None` (zero extra queries when idle).

## 4. Out of Scope

- WebSockets / Server-Sent Events (SSE) push streaming (10s HTTP polling on SQLite WAL is zero-complexity, proxy-safe, and costs negligible CPU on a 1-machine Fly.io deployment).
- Real-time step-by-step dialogue auto-scrolling inside an open encounter (existing encounter scrubber + manual refresh remain clean; progress & completion update automatically).
- Changing the hero mascot illustration itself or redesigning the Belief Graph / Scoreboard layout.

## 5. Open Questions

- None.
