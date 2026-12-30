# Plan 019: Concise Tab/Nav Branding, Scoreboard Cashflows, Two-Step Settlement Net Graph & Colored POV Panel

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### 1. Read-Time Cashflow Totals & Two-Step Settlement Trajectory (`backend/src/agentic_society/arena/`)
- **Chosen**: Compute `total_sent` / `total_received` and the two-step settlement points (`AFTER DECAY` → `AFTER SPLIT`) deterministically at read time from existing `tournament_steps` and `tournament_participants` rows—requiring **zero SQLite schema migrations** and working retroactively on every tournament already persisted on Fly.io.
- **Details**:
  - `models.py`: Add `total_sent: str | None = None` and `total_received: str | None = None` to `TournamentParticipantSummary`.
  - `replay.py` (`_load_participants`): Whenever `reveal_roles` is `True`, aggregate `sent_by_agent` (`transfer_amount`) and `received_by_agent` (`credited_amount`) across all `transfer_status = 'succeeded'` steps for every participant in one single query (reusing those exact sums for `pre_elimination_balance` as well). When `not reveal_roles` (in-progress match for non-developers), both stay `None` (strict Fog of War).
  - `replay.py` (`_build_balance_history`): For completed tournaments (`p.final_balance is not None`), append **two** distinct settlement points after the final gameplay encounter (`encounter_count`):
    1. `post_decay = (running[p.agent_id] - decay).quantize(CENT)` (after idle decay, before loser elimination & survivor split).
    2. `final_val = Decimal(p.final_balance).quantize(CENT)` (final settled balance after elimination & redistribution).

### 2. Concise Tab & Top Bar Branding + Wide-Screen Side-Gutter Pattern (`web/`)
- **Tab & Top Navbar**:
  - `web/index.html`: Set `<title>Trust Me</title>`.
  - `web/src/components/TopBlock.tsx`: Change the top fixed navbar brand text to `TRUST ME` (keeping the grand Hero H1 `TRUST ME,` / mascot / `I'LL MAKE YOU RICH` → `YOU'LL MAKE ME RICH` unchanged).
- **Wide-Screen Side-Gutter Pattern (`web/src/styles/matrix.css` + `web/src/App.tsx`)**:
  - Pure CSS, zero JS, zero extra network requests, static (zero GPU/animation distraction): mount two fixed `aria-hidden="true"` `pointer-events-none` gutter layers (`mx-gutter-left`, `mx-gutter-right`) shown only on wide screens (`@media (min-width: 1440px)`), sized to `calc((100vw - 1380px) / 2)`.
  - Each gutter renders an ultra-faint (`~5–7%` opacity) inline-SVG repeating Matrix-bit ledger pattern (subtle geometric grid intersections, micro node dots, and delicate `$` financial ledger marks) bounded by a crisp `1px` emerald arena-edge hairline gradient and masked with a smooth horizontal + vertical fade toward the outer viewport edges so the center `1380px` workspace remains calm and dominant.

### 3. Scoreboard `Sent` / `Received` Columns & Two-Step Net/Full Balance Graph (`web/`)
- **Scoreboard (`TournamentsTab.tsx`)**: Replace the `Decay` column with **`Sent`** and **`Received`** (`Rank | Agent | Role | Start | Sent | Received | Final | [See agent card]`), rendering `$X.XX` when present and `—` when hidden (`null`/`undefined`).
- **Balance Graph (`BalanceHistoryChart.tsx`)**:
  - Add a compact inline mode switch in the chart header: **`FULL BALANCE`** (default) vs **`NET P&L`** (`balance - initial_balance`, starting every Regular and Doubler at `$0.00`).
  - Support both positive-only (`FULL BALANCE`, `[0, yMax]`) and signed (`NET P&L`, `[yMin, yMax]` with non-zero fallback `[-100, 100]` when flat) Y-axis scaling, rendering a distinct highlighted `$0` zero-baseline horizontal rule in `NET P&L` mode and signed currency formatting (`+$320.00`, `-$150.00`, `$0.00`) on ticks and interactive agent legend buttons.
  - Detect 2 post-encounter settlement points (`postCount = maxPoints - (maxEncounter + 1)`, with `decayIdx = maxEncounter + 1` and `splitIdx = maxEncounter + 2` when `postCount >= 2`; gracefully supporting legacy 1-point payloads too): draw subtle vertical dividers before `DECAY` and `SPLIT`, label their X-axis ticks `DECAY` and `SPLIT`, and show `AFTER IDLE DECAY` / `AFTER LOSER SPLIT (FINAL)` in the hover scrub telemetry header.

### 4. Centered Encounter Bar Title & Agent-Color-Highlighted POV Panel (`web/src/components/TournamentsTab.tsx`)
- Compute `activePanelColor = isOmniscient ? "#a78bfa" : (effectivePov ? colorByAgentId.get(effectivePov) ?? "#4ade80" : "#4ade80")`.
- Wrap the entire POV inspection area (encounter scrubber bar + step timeline + Belief Graph, or classified/loading/empty state) in one cohesive bordered container (`data-testid="pov-analysis-panel"`) highlighted subtly with `activePanelColor` (top 2px colored accent edge, subtle colored border ring, and soft top-down tinted gradient wash).
- Inside the encounter scrubber bar, add a **centered title** directly above the encounter buttons (`[color dot] [icon] ALICE'S ENCOUNTERS` for a specific agent POV, or `OMNISCIENT · ALL ENCOUNTERS (DEV)` in Omniscient mode) so viewers always know at a glance which agent's encounters and belief graph they are analyzing.

## 2. Affected Files

- `backend/`:
  - `backend/src/agentic_society/arena/models.py` — add `total_sent` and `total_received` to `TournamentParticipantSummary`.
  - `backend/src/agentic_society/arena/replay.py` — populate `total_sent`/`total_received` (gated by `reveal_roles`) and emit 2 settlement points (`AFTER DECAY`, `AFTER SPLIT`) in `_build_balance_history`.
  - `backend/tests/test_arena_api_tournaments.py` & `backend/tests/test_arena_replay_fow.py` — TDD unit & API tests for `total_sent`/`total_received`, Fog-of-War gating while running, and exact 2-step settlement math (`AFTER DECAY` vs `AFTER SPLIT`).
- `web/`:
  - `web/index.html` — update `<title>` to `Trust Me`.
  - `web/src/api/types.ts` — add optional `total_sent` / `total_received` on `TournamentParticipantSummary`.
  - `web/src/styles/matrix.css` — add wide-screen `.mx-gutter` pure-CSS Matrix-bit side-gutter framing (`>= 1440px`).
  - `web/src/App.tsx` — render `aria-hidden="true"` left/right side-gutter layers flanking the `1380px` container.
  - `web/src/components/TopBlock.tsx` — change top navbar brand label to `TRUST ME`.
  - `web/src/components/BalanceHistoryChart.tsx` — add `FULL BALANCE` / `NET P&L` switch, signed Y-axis + `$0` baseline, and 2-step `DECAY` / `SPLIT` X-axis & scrub labels.
  - `web/src/components/TournamentsTab.tsx` — replace `Decay` with `Sent` & `Received` columns, add centered encounter bar title, and wrap the POV inspection area in an agent-color-highlighted panel.
  - `web/tests/App.test.tsx`, `web/tests/TopBlock.test.tsx`, `web/tests/BalanceHistoryChart.test.tsx`, `web/tests/TournamentsTab.test.tsx` — full offline Vitest TDD coverage.

## 3. TDD Test Strategy

All tests run 100% offline:
- `backend/tests/test_arena_api_tournaments.py` & `test_arena_replay_fow.py`:
  - Verify completed tournament detail exposes exact `total_sent` and `total_received` per participant and `balance_history` has `encounter_count + 3` points (`start`, `enc 1..M`, `post_decay`, `post_split/final`) where `post_decay == pre_decay - idle_decay_amount` and `post_split == final_balance` (showing an eliminated agent drop from `post_decay > 0` to `0.00` while survivors rise).
  - Verify running tournament hides `total_sent` and `total_received` (`None`) for non-developers.
- `web/tests/App.test.tsx` & `web/tests/TopBlock.test.tsx`:
  - Verify `web/index.html` `<title>` is `Trust Me`, top navbar button is `TRUST ME` (not `TRUST ME, I'LL MAKE YOU RICH`), and `aria-hidden` wide-screen side-gutter decorators mount cleanly.
- `web/tests/BalanceHistoryChart.test.tsx`:
  - Verify `DECAY` and `SPLIT` X-axis markers and two-stage scrub labels render for 2-step settlement data.
  - Verify toggling `NET P&L` subtracts each agent's `initial_balance` (`$1000` / `$400`), displays signed `+$` / `-$` values, and renders the `$0` baseline.
- `web/tests/TournamentsTab.test.tsx`:
  - Verify scoreboard renders `Sent` and `Received` columns (no `Decay` column) with `$X.XX` values.
  - Verify centered encounter bar title (`ALICE'S ENCOUNTERS` / `OMNISCIENT · ALL ENCOUNTERS`) and agent-color-highlighted `pov-analysis-panel` styling update when switching POVs.

## 4. Atomic Task Breakdown

- [x] **T1**: Add backend `total_sent`/`total_received` (FoW-gated) and 2-step `AFTER DECAY` → `AFTER SPLIT` balance history with TDD tests (`backend/`).
- [x] **T2**: Update tab title (`Trust Me`), top navbar label (`TRUST ME`), and add subtle wide-screen Matrix-bit side-gutter pattern with TDD tests (`web/`).
- [ ] **T3**: Upgrade `BalanceHistoryChart.tsx` with `FULL BALANCE` / `NET P&L` switch and 2-step `DECAY` → `SPLIT` settlement points with TDD tests (`web/`).
- [ ] **T4**: Replace `Decay` with `Sent`/`Received` in `TournamentsTab.tsx`, add centered encounter-bar POV title, and highlight the unified POV panel with the active agent's color with TDD tests (`web/`).

## 5. Recommended MCP Servers (Optional)

None needed — all backend and frontend changes are testable offline via `pytest` and `vitest` + React Testing Library.
