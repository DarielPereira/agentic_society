# Spec 024: Prominent Arena Scheduler Card & Hero-Like State Animations

- **Status**: In Progress
- **Branch**: `feat/024-arena-scheduler-card-and-animations`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

Currently, the tournament scheduler status sits as a single small line at the very bottom of the Top-15 Leaderboard rail in `TopBlock.tsx`. On desktop it blends into the bottom border, and on mobile visitors must scroll past the Hero and all 15 leaderboard rows before seeing when the next tournament starts—missing a key engagement hook that encourages visitors to deploy an agent before the next match begins.

This spec promotes the scheduler into a dedicated, concise, lightweight **Arena Scheduler Card** placed directly **above `TOP 15 LEADERBOARD`** on desktop and **directly below the fixed top bar** (above the Hero showcase) on mobile—while tuning mobile Hero vertical sizing with viewport-aware clamping so the scheduler banner, mascot, title, `+ CREATE AGENT` button, and `HOW IT WORKS` note all remain fully visible above the fold even on smaller phones. It features a live ticking countdown, integrated live tournament progress, a **desktop-only clickable `?` help icon** revealing concise structured state guidance, and three charming, subtle **Hero-like micro-animations** tailored to each scheduler state (`waiting`, `live`, `paused`).

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Prominent Responsive Placement & Mobile Above-the-Fold Fit)**:
  - On desktop (`>= lg`), `ArenaSchedulerCard` renders directly **above** `TOP 15 LEADERBOARD` in the right rail of `TopBlock.tsx` (replacing the old bottom-of-leaderboard scheduler line) with zero change to desktop Hero proportions.
  - On mobile (`< lg`), the same single `ArenaSchedulerCard` instance sits directly **below the fixed top bar** (above the Hero section) via CSS Grid placement, and compact mobile spacing + `dvh`-clamped Hero mascot sizing ensure the scheduler banner, Hero title, mascot, tagline, `+ CREATE AGENT` button, and `HOW IT WORKS` note remain fully visible above the fold even on small screens (`360×640` / `375×667`).
- [ ] **AC-2 (`WAITING` State — Concise Countdown & Hero Micro-Animation)**: As a visitor when the scheduler is enabled and counting down to the next match:
  - Displays the concise heading **`NEXT TOURNAMENT STARTING IN`** (no wordy paragraph or inline deploy link on the card face).
  - Displays a live client-side ticking digital countdown (`HH:MM:SS`, updating every 1s from `scheduler.next_run_at`, showing `STARTING SOON...` if `<= 0`, or the cadence label e.g. `DAILY` / `HOURLY` when `next_run_at` is absent), paired with a compact metadata line (visitor's local match time when available + draft pool summary `6 / N active`).
  - Displays a subtle, Hero-like **Waiting** micro-animation (miniature Hero robot gently breathing/bobbing with glowing emerald visor and pulsing chronometer/antenna beacon).
- [ ] **AC-3 (`LIVE` State — Animated Negotiating Agents & Integrated Progress Bar)**: As a visitor while a tournament is actively running (`scheduler.running_tournament_id` is non-null):
  - Displays a prominent live banner integrating `LiveTournamentProgress` (step %, encounter `E12/30`, dynamic ETA) with click-to-open navigation to the running tournament (`onOpenRunningTournament`).
  - Displays a subtle, Hero-like **Live** micro-animation showing two miniature Hero-style agents facing each other exchanging animated `$`/coin transfer packets and negotiation sparks.
- [ ] **AC-4 (`PAUSED` / `MANUAL` State — Calm Standby Visual & Concise Copy)**: As a visitor when `scheduler.paused` is true (or `!scheduler.enabled`):
  - Displays a crisp amber `SCHEDULER PAUSED` (or cyan `MANUAL SCHEDULE`) badge and a concise 1-line standby note (never exposing raw internal API/billing error strings).
  - Displays a subtle, Hero-like **Paused** micro-animation showing a miniature Hero robot in sleepy/standby mode (dimmed amber `- -` visor eyes, gently drifting `z Z` pixels, slow amber standby antenna pulse).
- [ ] **AC-5 (Desktop-Only Clickable `?` Help Icon With State-Aware Structured Notes)**: As a desktop visitor (`>= md`, hidden on mobile via `hidden md:inline-flex`):
  - A clean `?` help icon button sits in the top-right corner of the `ArenaSchedulerCard` (independent from clicking the live banner, with `aria-expanded` and accessible label).
  - Clicking `?` toggles a clean, structured, well-organized Matrix popover card explaining the **current state** in concise scannable points:
    - **`WAITING`**: Calls the user to deploy their agent before the timer reaches `00:00:00` to enter the next draft, explains fair 6-agent selection (boosted cold-start odds for newcomers, max 1 per user), and notes the automatic cadence.
    - **`LIVE`**: Explains the active 6-agent 2-round match underway and that clicking the card jumps to live standings/progress while the leaderboard auto-refreshes at settlement.
    - **`PAUSED` / `MANUAL`**: Explains that scheduled runs are temporarily on hold while deploying agents and browsing past replays/Belief Graphs remain open.
  - Dismisses cleanly via clicking `?` again, clicking outside, or pressing `Escape`.
- [ ] **AC-6 (Lightweight, Restraint & Accessibility)**:
  - All three micro-animations are pure inline SVG + GPU-friendly CSS `@keyframes` (`transform`/`opacity` only, zero external assets, zero npm dependencies), sized compactly so they attract interest without distracting from the Hero mascot or crowding the Top-15 Leaderboard.
  - Animations carry `aria-hidden="true"` and pause cleanly under `@media (prefers-reduced-motion: reduce)`.
  - Zero backend API or schema changes required (uses existing `arenaInfo.scheduler`, `arenaInfo.pool`, and `arenaInfo.agents_per_tournament`).
  - Full Vitest + RTL unit tests cover all three states (`waiting`, `live`, `paused`), live 1s countdown ticking, desktop-only `?` help popover toggle/dismissal per state, placement above `TOP 15 LEADERBOARD`, and zero regressions across existing `TopBlock` / `App` tests.

## 3. Edge Cases & Error Handling

- **`scheduler` is `null` (initial loading state)**: Renders a calm, compact `ARENA ONLINE` waiting skeleton/placeholder cleanly without layout jump.
- **`next_run_at` in the past (`<= 0ms`)**: Renders `STARTING SOON...` instead of negative numbers or frozen `00:00:00`.
- **Multi-day / >24h intervals**: Formats `HH:MM:SS` cleanly (e.g., `24:00:00` or `1D 02:15:00` if `>= 24h`) without wrapping awkwardly.
- **Timer cleanup**: `setInterval` ticks every 1s **only** when in `waiting` state with a valid `next_run_at`, and cleans up cleanly on unmount or state transitions (zero timer leaks in Vitest/browser).
- **Mobile 360px Width**: Card layout adapts cleanly (`flex-row` compact animation + text stack, `min-w-0`) with zero horizontal overflow.

## 4. Out of Scope

- Agent Creation modal template redesign (`Empty Canvas` + `Guided Creation`) — deferred to **Spec 025** as requested.
- Backend scheduler changes or WebSocket push events (existing 10s/15s `/api/arena/info` polling + client 1s clock tick is sufficient).
- Git history email trace cleanup (operational step before flipping repo public).

## 5. Open Questions

- None — ready for user review and approval.
