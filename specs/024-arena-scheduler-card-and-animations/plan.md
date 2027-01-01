# Plan 024: Prominent Arena Scheduler Card & Hero-Like State Animations

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

We keep everything 100% client-side in `web/` with **zero new dependencies**, **zero external image assets**, and **zero backend changes**—reusing `arenaInfo.scheduler`, `arenaInfo.pool`, and `arenaInfo.agents_per_tournament`.

### 1.1 Dedicated `ArenaSchedulerCard` Component (`web/src/components/ArenaSchedulerCard.tsx`)
- **State resolution (`resolveSchedulerMode`)**:
  - `"live"` when `scheduler?.running_tournament_id` is non-null.
  - `"paused"` when `scheduler?.paused` is true or `scheduler?.enabled === false`.
  - `"waiting"` otherwise (including initial `scheduler == null` loading state).
- **Pure countdown & time helpers**:
  - `formatCountdown(ms: number): string` — returns `"STARTING SOON..."` when `ms <= 0`; `"HH:MM:SS"` (zero-padded) for `< 24h`; or `"XD HH:MM:SS"` if `>= 24h`.
  - `formatLocalScheduleTime(iso: string | null): string | null` — formats `Today · HH:MM` / `Tomorrow · HH:MM` / short weekday + `HH:MM` in the visitor's local timezone.
  - `formatCadenceTag(intervalMinutes: number): string` — `"DAILY"` (`1440`), `"HOURLY"` (`60`), `"EVERY NH"`, or `"EVERY NM"`.
  - Single 1-second `setInterval` active **only** while `mode === "waiting" && Boolean(scheduler?.next_run_at)` (cleanly cleared on unmount/state change).
- **Compact Card Layout**:
  - Placed directly **above** `TOP 15 LEADERBOARD` inside the right rail of `TopBlock.tsx` (replacing the old bottom-of-leaderboard status row).
  - Left slot: crisp compact inline-SVG Hero-style scene (`64×52` / `72×52` `aria-hidden="true"`).
  - Center slot (`min-w-0 flex-1`):
    - **`WAITING`**: concise label `NEXT TOURNAMENT STARTING IN` + glowing tabular `HH:MM:SS` (or cadence label when `next_run_at` is unset) + compact metadata line (`Today · 19:00 · 6/14 active`).
    - **`LIVE`**: concise header `LIVE TOURNAMENT IN PROGRESS` + integrated `LiveTournamentProgress` (`variant="banner"`, clickable to open the live match via `onOpenRunningTournament`).
    - **`PAUSED` / `MANUAL`**: crisp amber `SCHEDULER PAUSED` (or cyan `MANUAL SCHEDULE`) + concise 1-line standby note (`Automatic runs temporarily paused` / `Manual tournament schedule`).
  - Top-right slot (desktop only: `hidden md:inline-flex`): circular `?` help icon button (`aria-label="Scheduler status details"`, `aria-expanded={helpOpen}`) toggling a clean, structured Matrix popover card right below the button!

### 1.2 Hero-Like Micro-Animations (Pure Inline SVG + CSS `@keyframes` in `matrix.css`)
All three scenes borrow the exact visual DNA of the Hero mascot (white rounded helmet, cyan ear pods, glowing antenna bulb, dark visor, green scarf) at miniature scale with subtle, restrained motion (all animations halted under `@media (prefers-reduced-motion: reduce)`):
1. **`WAITING` (`SchedulerWaitingScene`)**: Single friendly miniature Hero robot with glowing emerald eyes gently breathing/bobbing (`mx-sched-bob`, `3.2s` ease-in-out) while a soft radar ring expands gently around its glowing antenna (`mx-sched-ping`, `2.8s`).
2. **`LIVE` (`SchedulerLiveScene`)**: Two facing miniature Hero-style agents (left friendly emerald visor, right scheming crimson/amber visor) with tiny gold `$` / coin dots gliding cleanly back and forth between them (`mx-sched-coin-lr` & `mx-sched-coin-rl`, `2.4s`) plus subtle visor pulse.
3. **`PAUSED` (`SchedulerPausedScene`)**: Miniature Hero robot in calm standby with closed amber visor arcs (`- -`), gentle amber antenna glow (`mx-sched-standby`), and tiny floating `z` / `Z` pixel glyphs drifting slowly upward (`mx-sched-zzz`, `3.4s`).

### 1.3 Desktop-Only Clickable `?` Help Popover
- Rendered only on desktop (`hidden md:block`) inside a positioned container independent from the live-card click handler (`e.stopPropagation()`).
- Closes cleanly via clicking `?` again, clicking anywhere outside (`pointerdown`), pressing `Escape`, or when the scheduler mode changes.
- Concise, well-organized bulleted content per state:
  - **`WAITING`**:
    - **Beat the clock:** Deploy your agent before the countdown hits `00:00:00` for a chance to be drafted into the next match.
    - **Fair 6-agent draft:** Up to 6 distinct agents are selected from the active pool (newcomers receive boosted cold-start priority; max 1 per user).
    - **Automatic cadence:** Tournaments run automatically on schedule (`Daily` / `Hourly`) at your local time shown.
  - **`LIVE`**:
    - **Negotiations underway:** 6 drafted agents are currently competing across 2 round-robin rounds (30 encounters).
    - **Follow live:** Click this banner to watch live step progress and standings; the leaderboard updates automatically once settlement completes.
  - **`PAUSED` / `MANUAL`**:
    - **Schedule on hold:** Automatic tournaments are temporarily paused (or running manually).
    - **Arena remains open:** You can still deploy or refine strategies and inspect past tournament replays & Belief Graphs anytime.

## 2. Affected Files

- `backend/`: None
- `web/`:
  - `web/src/styles/matrix.css` *(lightweight GPU `@keyframes` for `mx-sched-bob`, `mx-sched-ping`, `mx-sched-coin-lr`, `mx-sched-coin-rl`, `mx-sched-standby`, `mx-sched-zzz` + `prefers-reduced-motion` disable rule)*
  - `web/src/components/ArenaSchedulerCard.tsx` *(new component: state logic, live 1s countdown, 3 Hero-like SVG micro-animations, desktop-only `?` help popover)*
  - `web/src/components/TopBlock.tsx` *(render `ArenaSchedulerCard` directly above `TOP 15 LEADERBOARD` and remove the old bottom-of-leaderboard scheduler line)*
  - `web/tests/ArenaSchedulerCard.test.tsx` *(new TDD suite covering `waiting`, `live`, `paused`/`manual` states, 1s live ticking, `STARTING SOON...` boundary, 3 SVG scenes, and desktop `?` help popover open/close/Escape/outside-click per state)*
  - `web/tests/TopBlock.test.tsx` *(update schedule assertions for the new `ArenaSchedulerCard` placement above `TOP 15 LEADERBOARD` and crisp `HH:MM:SS` countdown)*

## 3. TDD Test Strategy

All checks run offline via `npm --prefix web run check && npm --prefix web run build`:

- `web/tests/ArenaSchedulerCard.test.tsx`:
  - `WAITING`: renders `NEXT TOURNAMENT STARTING IN`, live `HH:MM:SS` countdown that decrements after 1s (`vi.useFakeTimers()`), `STARTING SOON...` when `next_run_at` is in the past, pool summary (`6/14 active`), and `data-testid="scheduler-scene-waiting"`.
  - `LIVE`: renders `data-testid="scheduler-scene-live"`, integrates `LiveTournamentProgress` (`role="progressbar"`), and invokes `onOpenRunningTournament` when clicked.
  - `PAUSED` / `MANUAL`: renders `SCHEDULER PAUSED` / `MANUAL SCHEDULE`, `data-testid="scheduler-scene-paused"`, and never leaks internal `pause_reason` text.
  - Desktop `?` help popover: button has `hidden md:inline-flex`, opens state-specific structured guidance on click (motivational deploy-before-countdown copy in `waiting`, live watch info in `live`, paused note in `paused`), and closes cleanly on second click, `Escape`, and outside click.
- `web/tests/TopBlock.test.tsx`:
  - Confirms `ArenaSchedulerCard` appears **before** the `TOP 15 LEADERBOARD` heading in DOM order (`compareDocumentPosition`).
  - Confirms live tournament progress bar & click-to-open and daily/countdown states render cleanly without regressing any existing TopBlock/App tests.

## 4. Atomic Task Breakdown

- [x] **T1**: Add lightweight GPU scheduler micro-animation keyframes (`matrix.css`, respecting `prefers-reduced-motion`) and build `ArenaSchedulerCard.tsx` (`waiting` / `live` / `paused` states, live 1s `HH:MM:SS` countdown, 3 Hero-like SVG scenes, desktop-only clickable `?` help popover) with full TDD suite in `web/tests/ArenaSchedulerCard.test.tsx`.
- [x] **T2**: Integrate `ArenaSchedulerCard` directly above `TOP 15 LEADERBOARD` in `TopBlock.tsx` (removing the old bottom scheduler row), update `web/tests/TopBlock.test.tsx`, and run full CI-parity `web` + `backend` validation.
- [x] **T3**: Place the single `ArenaSchedulerCard` directly below the top bar on mobile (`< lg`) while keeping it above `TOP 15 LEADERBOARD` on desktop (`lg:col-start-2 lg:row-start-1`), and compact mobile Hero + scheduler vertical sizing (`dvh`-clamped mascot) so the scheduler banner, Hero mascot, `+ CREATE AGENT` button, and `HOW IT WORKS` note fit fully above the fold on small mobile screens.

## 5. Recommended MCP Servers (Optional)

None needed.
