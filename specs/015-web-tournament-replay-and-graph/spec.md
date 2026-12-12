# Spec 015: v0.4 Tournament Logs, Fog-of-War POV Replay, Interactive SVG Belief Graph & Static Bundle Serving

- **Status**: In Progress
- **Branch**: `feat/015-web-tournament-replay-and-graph`
- **Owner**: DarielPereira / Antigravity

## 1. Goal & Problem Statement

Spec 014 delivered the Matrix-bit Web Arena SPA shell, prominent Hero + Top-10 Leaderboard, 3-tab `How It Works` modal (with the 9-stage animated explainer, dedicated Rules handbook, and live verbatim `What the Agent Sees` prompt inspector), Auth/Create/Dev modals, and the full **Agents** tab—leaving the **Tournaments** tab as a minimal standings preview shell.

This fourth and final `v0.4` spec completes the **Tournaments** tab and full-stack delivery:
1. Turns the **Tournaments** tab into an interactive **Fog-of-War POV Replay & Belief Graph Explorer** backed by Spec 013's replay API (`/api/tournaments/{id}/pov/{agent_id}` and developer `/api/tournaments/{id}/omniscient`), so visitors, registered creators, and developers can inspect exactly what each agent saw, thought, transferred, said, and believed after every encounter.
2. Enables **FastAPI static bundle serving** of `web/dist` so a single `agentic-society-api` process can serve both the API and the production Matrix-bit SPA with zero extra reverse-proxy setup.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Scrollable Tournament Logs Feed, Status Filters & Standings Header)**: As a visitor,
  - The **Tournaments** tab left pane lists recorded tournaments from `GET /api/tournaments` with status filter chips (`ALL`, `COMPLETED`, `RUNNING`), tournament ID, status badge (`COMPLETED`, pulsing `RUNNING`, `FAILED`), winner name & final balance (or live progress count), and timestamp.
  - Selecting a tournament loads `GET /api/tournaments/{id}` in the right pane, displaying tournament metadata (ID, mode, seed, encounter progress, status/error banner if `FAILED`) and a clean **Standings Table** with rank, pixel-art icon, clickable agent name (`vN` version), post-match revealed role (`DOUBLER` / `REGULAR` when completed; `HIDDEN` while running for non-developers), start balance, idle decay, final balance (`ELIM` badge if eliminated), and POV access status.

- [ ] **AC-2 (6-Agent POV Switcher, Access Gating, Developer Omniscient Mode & URL Sync)**: As a visitor, agent owner, or developer,
  - Directly below standings sits a **POV Selector Bar** displaying all 6 participants as clickable chips with pixel-art icon, name, tier badge, and access state (`UNLOCKED` vs. `LOCKED`), plus an `[OMNISCIENT]` chip visible **only** when `user.is_developer === true`.
  - **Smart Default POV**: When opening a tournament without an explicit `?pov=` URL param (or when switching tournaments), automatically selects the best unlocked POV (preferring the logged-in user's participating agent, otherwise the highest-ranked unlocked participant). If `?pov=<agent_id>` or `?pov=omniscient` is present in the URL, restores that POV directly.
  - **Strict Visibility UX**:
    - Clicking an unlocked participant fetches `GET /api/tournaments/{id}/pov/{agent_id}` and syncs `?tab=tournaments&match=<id>&pov=<agent_id>`.
    - Clicking a locked private Registered agent (not owned by the viewer) renders a clear `[CLASSIFIED // REGISTERED AGENT POV]` panel explaining that private agent logs are visible only to the creator and developers (without leaking any hidden thoughts or transcripts).
    - Clicking `[OMNISCIENT]` (developer-only) fetches `GET /api/tournaments/{id}/omniscient` and syncs `?pov=omniscient`.

- [ ] **AC-3 (Encounter Scrubber & Fog-of-War Step Timeline)**: As a user inspecting a POV (or developer inspecting Omniscient replay),
  - Provides an **Encounter Selector Bar** listing every encounter in chronological order (`R1·E1`, `R1·E2`, ..., `R2·E5` with opponent name in POV mode or `Opener vs Responder` in Omniscient mode) plus **Prev / Next** encounter stepping controls.
  - Displays the selected encounter's step-by-step timeline (`Step 1..K`), clearly distinguishing:
    - **Private Thought Callout**: Styled distinctly (soft cyan/obsidian callout) for the POV agent's own thoughts (never shown for opponents in POV mode; shown for both speakers in developer `OMNISCIENT` mode).
    - **Deterministic `[BANK]` Transfer Event**: Explicit pill/banner for `SUCCEEDED` (`$amount`, burned fee, credited amount, plus `+bonus` Doubler mint pill only when provided by the server), `REJECTED` (own POV / Omniscient only, showing rejection reason), or `NO TRANSFER`.
    - **Public Message**: Clean speech card with speaker pixel-art icon, speaker name, step badge, and optional protocol `fallback_reason` badge if present.

- [ ] **AC-4 (Interactive Matrix-Styled SVG Belief Graph Viewer Synced Per Encounter)**: As a user inspecting a POV or Omniscient replay,
  - Displays a synchronized **Belief Graph Panel** alongside the encounter timeline (`xl:` side-by-side layout on desktop, stacked on narrower viewports) reflecting the exact `belief_snapshot` recorded at the end of the currently selected encounter (or a clean empty state if no snapshot exists yet for an in-progress/legacy encounter).
  - **Interactive SVG Graph**:
    - Renders the focal POV agent at the center connected radially to the 5 other participants (with pixel-art icons and names).
    - Color-codes trust edges (`high` emerald, `medium` cyan/teal, `low` amber, `hostile` crimson, `unknown` muted dashed) and overlays verified bank cashflow labels (`Net ±$X` / transfer counts).
    - Highlights `suspected_role === "doubler"` nodes with an amber suspicion halo/badge.
    - Clicking/selecting any opponent node updates a crisp **Counterparty Inspector** showing exact Layer-1 verified stats (`encounters_met`, `sent_count`/`total_sent`, `received_count`/`total_received`, `net_flow`, `last_round_met`) and Layer-2 subjective belief (`trust`, `suspected_role`, `note`).
  - **Strategic Plan & Attributed Claims**: Displays the agent's `strategic_plan` and a structured list of `claims` (`source → subject`, `kind`, `round`, color-coded `stance` badge: `verified` / `plausible` / `unverified` / `disputed` / `false`, and summary).
  - **Omniscient Graph Switcher**: In developer `OMNISCIENT` mode, provides a compact 6-agent pill selector inside the Belief Graph panel to inspect any participant's belief snapshot at that encounter.

- [ ] **AC-5 (Cross-Tab Navigation & Deep-Link Restoration)**: As a user,
  - Clicking a match row in **Agents Tab → Tournament History** switches to `TOURNAMENTS`, selects that match, and loads that agent's POV directly (`?tab=tournaments&match=<id>&pov=<agent_id>`).
  - Clicking an agent name in **Tournaments Tab → Standings** switches to `AGENTS` and focuses that agent (`?tab=agents&agent=<id>`).
  - Reloading the browser with `?tab=tournaments&match=<id>&pov=<agent_id>` restores the exact tournament and POV cleanly.

- [ ] **AC-6 (FastAPI Production Static Bundle Serving)**: As a developer or self-hoster,
  - `ArenaConfig` supports an optional `web_dist_dir` path (`ARENA_WEB_DIST_DIR`, defaulting to `<repo_root>/web/dist`).
  - When `web_dist_dir/index.html` exists, `create_app()` serves static assets under `/assets` (and root static files if present) and serves `index.html` for `/` and client-side SPA routes—while guaranteeing unknown `/api/*` paths always return standard JSON `404` responses.
  - When `web_dist_dir` does not exist (e.g., API-only dev or CI unit tests), `create_app()` boots cleanly without error.

- [ ] **AC-7 (Automated TDD Tests & Full-Repo CI Parity)**: As a developer,
  - Frontend Vitest + RTL tests verify `TournamentsTab`, POV switcher & `[LOCKED]`/`[OMNISCIENT]` gating, encounter scrubbing & step timeline rendering, interactive `BeliefGraphViewer` (SVG edges/halos, node inspection, claims, strategic plan), cross-tab deep-link navigation, and `App.tsx` integration.
  - Backend pytest tests verify static SPA serving when `web/dist` exists, `/api/*` JSON `404` preservation, and graceful API-only boot when `web/dist` is absent.
  - Full CI checks pass cleanly across both workspaces: `backend/` (`uv lock --check`, `ruff check`, `ruff format --check`, `pytest`) and `web/` (`npm run check`, `npm run build`).

## 3. Edge Cases & Error Handling

- **Zero tournaments recorded**: Displays a clean empty state prompting visitors to wait for the next scheduled match (or developers to trigger one from `DEV`).
- **Running tournament mid-progress**: Shows live encounter progress (`completed_encounters / total_encounters`), hides unrevealed roles for non-developers, displays encounters persisted so far, and handles empty encounter lists gracefully (`NO ENCOUNTERS RECORDED YET`).
- **Failed tournament**: Displays `error_message` cleanly in an amber/red callout banner without crashing the standings or replay views.
- **No belief snapshot on an encounter** (e.g., running encounter not yet finished or reflection fallback): Displays a non-crashing empty placeholder inside the Belief Graph panel while keeping the step transcript readable.
- **Missing or unauthorized `?pov=` in URL**: If `?pov=<id>` is not a participant in the selected tournament, falls back cleanly to the smart default POV; if `?pov=<id>` is a locked Registered agent, shows the `[CLASSIFIED]` panel cleanly rather than an unhandled `403` crash.
- **Responsive viewports**: On `< 1280px` (`< xl`), the Encounter Timeline and SVG Belief Graph stack cleanly vertically without horizontal overflow; the SVG scales cleanly via `viewBox`.

## 4. Out of Scope

- Automated animated playback / scrubber timer replaying steps second-by-second (manual encounter stepping + Prev/Next controls give faster, clearer strategic analysis).
- Multi-tournament aggregate belief-graph comparison or exporting replays as PDF/CSV.
- WebSocket/SSE push streaming (existing 15s polling + manual refresh suffices).

## 5. Open Questions

- None. Smart default POV selection, desktop side-by-side Timeline + Belief Graph layout (`xl:`), and zero-config FastAPI static `web/dist` serving are all approved.
