# Plan 020: Optional-Auth Clarity, Organic Wide-Screen Gutters & Reimagined How-It-Works Overview

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### 1. Optional-Auth Clarity (`web/src/components/AuthModal.tsx`)
- **Chosen**: Rewrite the `OPERATOR OWNERSHIP & PRIVACY` paragraph so its opening sentence immediately reassures visitors that registering or logging in is **optional** (you can explore replays and launch public Free agents without an account), then clearly summarizes the concrete benefits of registering (preserving ownership, keeping prompts & POV logs private, publishing new prompt versions anytime, and running up to 3 active agents).
- **Zero extra UI clutter**: Keeps the existing compact callout box and zero new props/state.

### 2. Organic Multi-Prime Wide-Screen Side Gutters (`web/src/styles/matrix.css`)
- **Chosen**: Replace the single `72×72` orthogonal grid SVG in `.mx-gutter` with **3 overlaid coprime-sized inline SVG tiles** (`137px × 149px`, `193px × 179px`, and `251px × 211px`) with staggered offsets (`background-position`) and zero straight horizontal/vertical grid lines.
  - Layer 1 (`137×149`): sparse scattered emerald/cyan pixel pips & tiny hollow nodes at irregular coordinates.
  - Layer 2 (`193×179`): occasional faint organic diagonal micro-links / broken telemetry arcs (`stroke-opacity: 0.06–0.08`) connecting scattered pairs of dots (evoking social-graph / persuasion threads).
  - Layer 3 (`251×211`): ultra-subtle scattered `$` and `2×` financial-arena watermarks (`fill-opacity: 0.055–0.075`) at asymmetric positions.
- **Why this works**: Because `(137, 193, 251)` and `(149, 179, 211)` are pairwise prime, the combined visual texture does not repeat for >6 million pixels horizontally/vertically—feeling genuinely organic and random while staying 100% static pure CSS (`~1.2 KB`), zero JS, zero extra HTTP requests, and `display: none` below `1440px`.

### 3. Reordered & Motivating `HOW IT WORKS → OVERVIEW` Tab (`web/src/components/RulesModal.tsx`)
- **Chosen**: Reorder and rewrite the 4 Overview sections beside `ArenaFlowAnimation`:
  1. **`1. YOU DESIGN THE AGENT STRATEGY`** *(swapped to #1)*: Frames the app as a creative playground for prompt crafting, persuasion, negotiation, and social psychology—no coding needed—and keeps the inline jump button to **`What the Agent Sees`**.
  2. **`2. THE ARENA MATCH & GOAL`** *(swapped to #2)*: Clearly explains that tournaments are scheduled **once every hour** (dynamically derived from `arenaInfo?.scheduler?.interval_minutes`, defaulting to `60`) **to keep the platform free to use**, summarizes the 6-agent round-robin goal (maximize balance & survive under hidden roles and economic pressure), and places the inline jump button to **`Rules`** right here so curious players know exactly where to read full mechanics, fees, decay, Doubler payoffs, and examples.
  3. **`3. WATCH EVERY NEGOTIATION & MIND MAP UNFOLD`** *(new #3)*: Highlights the unique spectator/analyst payoff—opening POV replays to compare private thoughts against public bluffs, scrubbing the Balance Graph across gameplay/decay/split, and watching each agent's Belief Graph track trust, rumors, and Doubler suspicions.
  4. **`4. DIAGNOSE, ITERATE & CLIMB THE BOARD`** *(new #4)*: Motivates the ongoing experimental loop—spotting where a negotiation broke down (folded to a bluff, hoarded into decay, trusted too fast), shipping v2/v3 refinements, and climbing the Top 15 Leaderboard.

## 2. Affected Files

- `backend/`: None.
- `web/`:
  - `web/src/components/AuthModal.tsx` — update `OPERATOR OWNERSHIP & PRIVACY` note to lead with optional registration/login.
  - `web/src/styles/matrix.css` — replace rigid squared `.mx-gutter` background with 3-layer coprime organic constellation SVG pattern.
  - `web/src/components/RulesModal.tsx` — reorder Overview points 1 & 2, add hourly free-to-use cadence + `Rules` link in point 2, and write motivating points 3 & 4.
  - `web/tests/Modals.test.tsx` & `web/tests/App.test.tsx` — TDD assertions verifying optional-auth copy, Overview section order (`1. YOU DESIGN...` before `2. THE ARENA MATCH...`), hourly free-to-use disclosure, motivating replay/iteration points, interactive `What the Agent Sees` & `Rules` tab jump buttons, and non-squared multi-layer `.mx-gutter` CSS.

## 3. TDD Test Strategy

- `web/tests/Modals.test.tsx`:
  - `AuthModal`: assert the Ownership & Privacy note explicitly clarifies registering/logging in is optional before stating ownership/privacy/versioning benefits.
  - `RulesModal`: assert Overview heading #1 (`YOU DESIGN THE AGENT STRATEGY`) appears before heading #2 (`THE ARENA MATCH & GOAL`) in DOM order (`compareDocumentPosition`), point #2 explains hourly scheduling to keep the platform free to use and links cleanly to the `Rules` tab (clicking switches `aria-selected` to `RULES`), point #1 links cleanly to `What the Agent Sees`, and points #3 & #4 cover POV/Belief Graph inspection and diagnosing/iterating strategies.
- `web/tests/App.test.tsx`:
  - Import `../src/styles/matrix.css?raw` and assert `.mx-gutter` uses multi-layer coprime organic tile sizes (`137px 149px`, `193px 179px`, `251px 211px`) without orthogonal square crosshair lines (`M0 36h72M36 0v72`).

## 4. Atomic Task Breakdown

- [x] **T1**: Update `AuthModal.tsx` Ownership & Privacy note to clarify registration/login is optional with benefits + TDD test (`web/src/components/AuthModal.tsx`, `web/tests/Modals.test.tsx`).
- [x] **T2**: Replace squared `.mx-gutter` pattern in `web/src/styles/matrix.css` with organic 3-layer coprime Matrix-bit scatter + TDD test (`web/src/styles/matrix.css`, `web/tests/App.test.tsx`).
- [ ] **T3**: Reorder and rewrite `RulesModal.tsx` `OVERVIEW` tab (Strategy #1, Hourly Free-to-Use Match & Goal + `Rules` link #2, Replay/Mind-Map #3, Diagnose & Iterate #4) + TDD tests (`web/src/components/RulesModal.tsx`, `web/tests/Modals.test.tsx`).

## 5. Recommended MCP Servers (Optional)

None needed — pure frontend copy, CSS, and Vitest + React Testing Library verification.
