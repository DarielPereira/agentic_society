# Spec 019: Concise Tab/Nav Branding, Scoreboard Cashflows, Two-Step Settlement Net Graph & Colored POV Panel

- **Status**: In Progress
- **Branch**: `feat/019-branding-scoreboard-graph-and-pov-polish`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

After shipping Spec 018 live, five focused visual and analytical polish opportunities will make tournament analysis and navigation noticeably clearer:

1. **Overlong browser tab and top navbar label**: The browser tab title (`Trust me, I'll make you rich // Agent Social Arena`) and top navbar brand (`TRUST ME, I'LL MAKE YOU RICH`) are verbose in narrow browser tabs and headers, while the full slogan already stars in the Hero showcase.
2. **Scoreboard lacks transfer activity visibility**: The tournament scoreboard currently shows `Decay` (a passive end-of-match deduction) instead of how much money each agent actively `Sent` and `Received` during negotiations.
3. **Balance Graph hides starting-capital bias and collapses end-of-match phases**:
   - Because Doublers start at `$400` and Regulars at `$1,000`, comparing raw profit/loss across roles is harder without a toggle subtracting each agent's starting endowment (`Net P&L = balance - initial_balance`).
   - Collapsing idle decay and loser elimination/redistribution into a single final point hides *why* an agent's final balance moved at settlement (hoarding penalty vs. loser elimination/split).
4. **Unclear POV ownership in the Encounter & Belief Graph workspace**: Below the scoreboard/graph, the encounter scrubber bar has no centered heading naming whose encounters are displayed, and the inspection panel (encounter bar + step timeline + belief graph) lacks visual color-anchoring to the currently analyzed agent.
5. **Empty wide-screen side margins**: On large/ultrawide monitors (`> 1380px`), the empty space flanking the centered `max-w-[1380px]` workspace looks bare and disconnected from the Matrix-bit financial-arena aesthetic.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Concise "Trust Me" Tab & Top Navbar Branding)**: As a visitor:
  - The browser tab `<title>` in `web/index.html` is `"Trust Me"`.
  - The fixed top navigation bar brand button in `TopBlock.tsx` displays `"TRUST ME"` (removing `, I'LL MAKE YOU RICH` from the top bar while preserving the full hero H1 `"TRUST ME,"` / mascot / `"I'LL MAKE YOU RICH"` → `"YOU'LL MAKE ME RICH"`).
- [ ] **AC-2 (Scoreboard `Sent` & `Received` Columns, Remove `Decay`)**: As a viewer inspecting a tournament scoreboard:
  - `TournamentParticipantSummary` exposes `total_sent: str | None` (sum of `transfer_amount` across succeeded outgoing transfers) and `total_received: str | None` (sum of `credited_amount` across succeeded incoming transfers), gated by the same post-match/developer `reveal_roles` Fog-of-War rule (`None` while `running` for non-developers).
  - The scoreboard table replaces the `Decay` column with **`Sent`** and **`Received`** columns (`Rank | Agent | Role | Start | Sent | Received | Final | [See agent card]`), rendering `$X.XX` when revealed and `—` when hidden.
- [ ] **AC-3 (Balance Graph Two-Stage End-of-Match Settlement: `After Decay` → `After Split`)**: As a viewer inspecting a completed tournament's Balance Graph:
  - `_build_balance_history` appends **two** distinct settlement points after the last gameplay encounter:
    1. **Post-Decay** (`post_decay = pre_settlement_balance - idle_decay_amount`, before loser elimination & survivor redistribution).
    2. **Post-Split / Final** (`final_balance`, after eliminated agent(s) drop to `$0.00` and their forfeited pool splits among survivors).
  - `BalanceHistoryChart.tsx` plots both terminal positions separately with clear X-axis markers (`DECAY`, `SPLIT`) and hover/scrub labels (`AFTER IDLE DECAY` and `AFTER LOSER SPLIT (FINAL)`).
- [ ] **AC-4 (Balance Graph `Full Balance` vs. `Net P&L` Toggle)**: As a viewer inspecting the Balance Graph:
  - A compact inline segmented switch toggles between **`FULL BALANCE`** (default, raw dollar balance starting at `$1,000` / `$400`) and **`NET P&L`** (`balance - initial_balance`, starting every agent at `$0.00` and allowing negative values when an agent loses money).
  - In `NET P&L` mode, the Y-axis dynamically spans negative and positive values cleanly with a highlighted `$0` zero-baseline divider, and both Y-axis ticks and interactive agent legend values display signed currency (`+$320.00`, `-$150.00`, `$0.00`).
- [ ] **AC-5 (Centered Encounter Bar Title & Agent-Color-Highlighted POV Panel)**: As a viewer exploring an agent's POV inside a tournament:
  - The encounter scrubber bar displays a **centered title** clearly identifying which agent's encounters are shown (e.g., `[color dot] [icon] ALICE'S ENCOUNTERS` for a specific agent POV, or `OMNISCIENT · ALL ENCOUNTERS (DEV)` in Omniscient mode).
  - The entire POV inspection section (encounter scrubber bar + step timeline + Belief Graph viewer) is framed as one cohesive panel subtly highlighted with the analyzed agent's signature seat color (border accent, top hairline glow, and soft tinted surface accent; violet in Omniscient mode) so it is immediately unmistakable which agent is being analyzed.
- [ ] **AC-6 (Subtle Wide-Screen Side-Gutter Pattern)**: As a viewer on large/wide screens (`>= 1440px`), the empty left and right margins flanking the `1380px` main content column display a clean, low-contrast, non-invasive pure-CSS Matrix-bit financial-ledger pattern (subtle vertical arena boundary hairlines + faint geometric grid/node/`$` ledger motif fading softly toward the screen edges, `pointer-events: none`, `aria-hidden="true"`, zero JS/HTTP overhead, hidden on smaller viewports so mobile/laptop layouts remain unaffected).

## 3. Edge Cases & Error Handling

- **Fog of War while `status === "running"`**: For non-developer viewers of an in-progress tournament, `total_sent`, `total_received`, and `balance_history` remain hidden (`None` / `[]`) so neither transfer volume nor Doubler bonuses leak mid-match.
- **Tournaments with zero transfers or `loser_redistribution=False`**: Both `DECAY` and `SPLIT` points still render cleanly (flat horizontal segment from `DECAY` to `SPLIT` when no redistribution occurs); `total_sent` and `total_received` display `$0.00`.
- **Legacy single-settlement `balance_history` payloads**: If a cached/mock `AgentBalanceSeries` has only `encounter_count + 1` or `encounter_count + 2` points, `BalanceHistoryChart` gracefully handles 0, 1, or 2 post-encounter points without out-of-bounds indexing or `NaN` coordinates.
- **`NET P&L` flat-zero series**: When all net values are `$0.00` (e.g., zero-transfer mock match before decay), Y-axis still uses a non-zero symmetric range (e.g., `[-$100, +$100]`) so `yMax - yMin` never divides by zero.
- **Locked `[CLASSIFIED]` POV**: The agent-colored frame still highlights the selected agent's color cleanly around the classified notice so users know whose POV is selected and locked.

## 4. Out of Scope

- Changing the Hero H1 headline (`TRUST ME,` / `I'LL MAKE YOU RICH` → `YOU'LL MAKE ME RICH`) or mascot artwork.
- Changing any tournament economy rules, SQLite schema, or adding DB migrations (all new scoreboard & 2-step settlement values are computed deterministically at read time from existing persisted rows).
- Adding a third "received-only" chart mode (only `FULL BALANCE` and `NET P&L`).

## 5. Open Questions

- None.
