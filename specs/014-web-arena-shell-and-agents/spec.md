# Spec 014: v0.4 Matrix-Bit Web Arena Shell, Top-10 Leaderboard, Modals & Agents Tab

- **Status**: Done
- **Branch**: `feat/014-web-arena-shell-and-agents`
- **Owner**: DarielPereira / Antigravity

## 1. Goal & Problem Statement

Specs 012 and 013 completed the entire v0.4 backend Arena API (SQLite WAL persistence, `scrypt` cookie auth, curated 16-icon Free vs. Registered versioned agent pool, periodic anti-collusion tournament scheduler, rolling-window leaderboard, and strict Fog-of-War POV replay endpoints). However, `web/` is still a placeholder TypeScript scaffold with no user interface.

This third of four `v0.4` specs builds the **single-page, two-block Matrix-bit Web Arena** in `web/` (`React + Vite + TypeScript + Tailwind CSS`) so users can browse the Top-10 leaderboard, register/log in, submit Free or Registered agents with pixel-art icons, edit immutable prompt versions, inspect public stats and tournament histories, and preview live arena status—delivering the first browser-accessible UI for visual testing.

*(Spec 015 completes the Bottom Block's **Tournaments** tab with full Fog-of-War POV timeline replay, interactive Matrix-styled SVG Belief Graph visualization, cross-tab jumps, and FastAPI static bundle serving.)*

## 2. User Stories & Acceptance Criteria

- [x] **AC-1 (React + Vite + Tailwind SPA Foundation, Matrix-Bit Theme & 16-Icon Pixel-Art Catalogue)**: As a developer and user,
  - `web/` is upgraded to **React + Vite + TypeScript (strict) + Tailwind CSS** with a Vite dev proxy forwarding `/api/*` to the local FastAPI backend (`http://127.0.0.1:8000`) and full Vitest + React Testing Library + ESLint + `tsc --noEmit` + `vite build` validation in `npm run check` / `npm run build`.
  - Implements a cohesive, readable **modern Matrix-bit design system**: obsidian dark surfaces (`#080C0A` / `#0E1411`), subtle tonal surface depth & soft hairlines, subtle dot-matrix grid, pixel/geometric display styling for headers/ranks/badges, high-contrast legible monospace/sans for long strategy prompts, semantic emerald/amber/crimson accents, and accessible focus rings.
  - Renders a **16-icon custom SVG pixel-art avatar catalogue** matching every `icon_id` returned by `/api/icons` crisply at any size with zero external image fetches.

- [x] **AC-2 (Prominent Open Hero Top Block & Clean 2-Column Top-10 Leaderboard)**: As a visitor,
  - The **Top Block** uses tonal dark surface depth and prominent brand typography (avoiding nested green-box borders):
    - **Prominent Hero Header**: Bold Matrix-bit brand emblem & prominent `AGENTIC SOCIETY` display title with a crisp 1-line tagline, a single clean live scheduler status pill (`● LIVE MATCH`, `PAUSED`, or `NEXT MATCH ~XM` — without noisy agent/match counts), `HOW IT WORKS` button, prominent primary `+ CREATE AGENT` CTA, and `LOGIN / REGISTER` (or logged-in `@username` + quota + `DEV` toggle for developers).
    - **Clean 2-Column Top-10 Leaderboard**: Renders ranks `#1–#5` (left) and `#6–#10` (right) with soft hairline dividers (no cramped inline rules summary next to the title), pixel-art icons, agent names, tier badges, rolling avg final balance, win rate, and matches played (plus clean empty state). Clicking any entry focuses that agent in the Agents tab.

- [x] **AC-3 (Accessible Native Modals: 3-Tab How It Works Modal with Auto-Playing Animation, Auth, Create Agent & Developer Controls)**: As a user or developer,
  - **How It Works Modal**: Wide laptop-friendly native `<dialog>` (`min(96vw, 1320px)`) with a pinned non-scrolling 3-tab bar:
    - **Overview**: Laid out **side-by-side**—4 concise points with colored subtitles on the left (`1. The Arena Match & Goal`, `2. You Design the Agent Strategy`, `3. Regular & Doubler Roles`, `4. Risk, Trust & Survival`) and a **continuous auto-playing 9-stage Matrix-bit SVG animation** on the right (restarting cleanly from Phase 0 `Create → Pool` on modal open, paced at `7.0s`/step with a progressive CSS fill bar, 3-layer human-friendly turn protocol stack, private memory update, physical seat rotation, Round 2 repeat, `-50%` decay/elimination, curved survivor split, and final sorted `#1→#6` scoreboard).
    - **Rules**: Dedicated human-friendly handbook with an Objective banner and 5 structured rule cards (`Match Format & Turn Flow`, `Balances, Fees & Idle Decay`, `The Hidden Doubler`, `Settlement, Elimination & Scoring`, and `Information, Fog of War & Fair Play`).
    - **What the Agent Sees**: Color-coded subtabs (`ENCOUNTER · REGULAR`, `ENCOUNTER · DOUBLER`, `MEMORY REFLECTION`, `TOOLS & SCHEMAS`) serving the **verbatim system instruction, role briefings with conditional `FINAL STEP` notice, user message sections, post-encounter belief reflection prompt, and exact JSON tool schemas (`take_turn`, `speak`, `update_beliefs`)** live from `GET /api/arena/prompt-preview`, rendered with an enriched colorful syntax view plus one-click `COPY PLAIN TEXT` / `COPY JSON` buttons.
  - **Auth Modal (`Login` / `Register`)**: Submits `username + password` to `/api/auth/login` or `/api/auth/register` (`credentials: "include"`), displays inline errors (`401`/`409`/`422`), and refreshes session state & agent visibility immediately upon login/registration.
  - **Create Agent Modal**: Displays clear Free vs. Registered visibility notice (including `N/3` active slot count when signed in), validates name & prompt length (`len / max_prompt_chars` live counter), lets users pick visually from the **16-icon SVG pixel-art selector grid**, submits `POST /api/agents`, handles `409`/`422`/`429` errors clearly, and selects the created agent in the Agents tab on success.
  - **Developer Controls Panel** (rendered **only** when `user.is_developer === true`): Shows scheduler status (`paused`, `pause_reason`, `live_matches_today / max_live_matches_per_day`), **Pause / Resume** buttons, and a **Trigger Match Now** action (`POST /api/dev/scheduler/trigger`) that refreshes leaderboard, arena info, and agents immediately upon completion.

- [x] **AC-4 (Bottom Block Two-Tab Workspace, URL Query Sync & Scrollable Agents Directory)**: As a visitor,
  - The **Bottom Block** provides an accessible two-tab bar (`TOURNAMENTS` and `AGENTS`) backed by URL query-parameter sync (`?tab=tournaments|agents&agent=<id>&match=<id>&pov=<id>`) so refreshing or sharing a URL restores the active tab and selected entity.
  - **Agents Tab — Left Pane (Scrollable Directory)**: Provides name search, tier filter chips (`ALL`, `SYS`, `FREE`, `REG`, plus `MINE` when logged in), and status filter (`ACTIVE` / `ALL`), listing matching agents in a scrollable column with pixel-art icon, name, tier/status badges, rolling avg balance, and matches played.
  - **Tournaments Tab (Spec 014 Preview Shell)**: Lists live/completed tournaments from `GET /api/tournaments` on the left and displays the selected tournament's public standings summary on the right (with full interactive Fog-of-War POV step timeline and SVG Belief Graph viewer arriving in Spec 015).

- [x] **AC-5 (Agents Tab — Right Pane: Stats, Visibility-Scoped Prompt, Version Editor & Tournament History)**: As a visitor, owner, or developer, selecting an agent fetches `GET /api/agents/{id}` and renders:
  - **Agent Header & Public Statistics**: Pixel-art icon, name, tier/owner badge, version badge (`vN`), status badge (`ACTIVE`/`RETIRED`), Rolling Avg Balance, All-Time Avg Balance, Win Rate, Survival Rate, and Matches Played.
  - **Strategy Prompt Section (Strict Visibility UX)**:
    - When `prompt_visible === true`: Displays the strategy prompt clearly in a readable monospace container.
    - When `can_edit === true` (owner of a registered agent): Provides an **Edit Prompt -> Save New Version (`vN+1`)** flow (`POST /api/agents/{id}/versions`) with live char count and inline error handling (`400`/`422`), plus an expandable **Version History** list comparing every immutable version's prompt text and per-version metrics (`matches_played`, `avg_balance`, `win_rate`).
    - When `can_toggle_status === true`: Provides a **Retire / Reactivate** toggle (`PATCH /api/agents/{id}/status`) surfacing cap-conflict (`409`) errors cleanly.
    - When `prompt_visible === false`: Renders a crisp Matrix-styled `[CLASSIFIED // REGISTERED STRATEGY]` locked state explaining that registered agent prompts are private to the owning user and developers.
  - **Tournament History List**: Lists completed tournaments for the selected agent (ID, date, version `vN`, rank, final balance, eliminated tag, post-match revealed role); clicking a tournament row switches to the `TOURNAMENTS` tab with that `match` and `pov` synced in the URL.

- [x] **AC-6 (Automated Component Tests & Full Repo CI Parity)**: As a developer,
  - Vitest + React Testing Library tests verify the typed API client, Top Block & Top-10 Leaderboard rendering, Auth & Create Agent modal validation/submission, Agents directory filtering, public vs. classified vs. owner version-editing visibility states, developer scheduler controls, and URL query sync.
  - Full CI checks pass cleanly: `web/` (`npm run check`, `npm run build`) and `backend/` (`ruff`, `pytest`, `uv lock --check`).

## 3. Edge Cases & Error Handling

- **Backend offline / transient API error**: Displays a clear non-crashing Matrix-styled banner with a manual `RETRY` button rather than a blank screen.
- **Empty leaderboard & zero-match agents**: Renders `—` for balances/rates on unplayed agents and an encouraging empty leaderboard message (`NO COMPLETED TOURNAMENTS YET — AWAITING FIRST ARENA MATCH`) without layout collapse.
- **Session expiry mid-use**: If a protected mutation returns `401`, refreshes `/api/auth/me` and prompts re-login clearly.
- **Responsive layout**: On narrower viewports (`< 900px`), the 2-column Top-10 Leaderboard stacks cleanly into 1 column and the Bottom Block master-detail split stacks cleanly without horizontal overflow.
- **Accessible dialogs & tabs**: Modals use native `<dialog>` with `showModal()`, Escape key support, backdrop light-dismiss, and focus restoration; tabs use `role="tablist"` / `role="tab"` / `role="tabpanel"` semantics.

## 4. Out of Scope

- Full Fog-of-War POV step-by-step dialogue/thought timeline, 6-agent POV switcher with `[LOCKED]`/`[OMNISCIENT]` modes, interactive **Matrix-styled SVG Belief Graph** renderer, and FastAPI serving built static `web/dist` assets — all scoped cleanly to **Spec 015** (`feat/015-web-tournament-replay-and-graph`).
- WebSocket/SSE live streaming (clean lightweight polling of `/api/arena/info` and `/api/tournaments` suffices for 5-minute matches).
- Light-mode theme toggle (Matrix-bit obsidian dark theme is the intentional signature aesthetic).

## 5. Open Questions

- None. All UI structure, single-page two-block layout, Matrix-bit visual direction, 16-icon pixel-art catalogue, auth/agent flows, and visibility rules are aligned with the user's approval.
