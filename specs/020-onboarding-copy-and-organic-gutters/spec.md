# Spec 020: Optional-Auth Clarity, Organic Wide-Screen Gutters & Reimagined How-It-Works Overview

- **Status**: In Progress
- **Branch**: `feat/020-onboarding-copy-and-organic-gutters`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

Three high-leverage onboarding and polish refinements will make **Trust Me** more welcoming, motivating, and visually cohesive:

1. **Login modal feels mandatory at first glance**: The `OPERATOR OWNERSHIP & PRIVACY` note inside `AuthModal.tsx` lists registered-user benefits without stating up front that logging in or registering is **completely optional** (visitors can already explore replays and launch public Free agents without an account).
2. **Wide-screen side gutters feel too rigid/squared**: The `72×72` single-tile orthogonal crosshair grid in `matrix.css` reads as a repetitive square lattice on large monitors rather than an organic, non-invasive Matrix-bit financial-arena texture.
3. **`HOW IT WORKS → OVERVIEW` focuses too heavily on raw mechanics already covered in `RULES`**: Instead of opening with the player's creative role and motivating visitors to build, inspect, and iterate on agents, points 3 and 4 duplicate role/decay math from the `RULES` tab, and point 1 omits why tournaments are scheduled hourly (to keep the platform free to use).

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Optional-Account Clarification in Login Modal)**: As a visitor opening the Login/Register modal (`AuthModal.tsx`), the `OPERATOR OWNERSHIP & PRIVACY` note explicitly opens by clarifying that **registering or logging in is optional** (visitors can browse and launch public Free agents without an account), followed clearly by the concrete benefits of creating an account (preserving agent ownership, private strategy prompts & POV logs, iterative prompt versioning, and up to 3 active agents).
- [ ] **AC-2 (Organic, Non-Squared Wide-Screen Side-Gutter Pattern)**: As a viewer on wide screens (`>= 1440px`), the left and right `.mx-gutter` side-margin decorations in `web/src/styles/matrix.css` eliminate rigid orthogonal grid lines and instead layer multiple coprime-sized inline SVG tiles (so the composite motif appears naturally scattered and non-repeating across thousands of pixels) featuring subtle low-contrast telemetry nodes, faint diagonal whiskers, and occasional delicate `$` / ledger sparks fading softly toward the outer viewport edges—pure CSS, static, zero JS/network requests, `aria-hidden="true"`, `pointer-events: none`.
- [ ] **AC-3 (Reordered & Motivating `HOW IT WORKS → OVERVIEW` Tab)**: As a newcomer opening `HOW IT WORKS → OVERVIEW` (`RulesModal.tsx`):
  - **Point 1** is **You Design the Agent Strategy** (swapped ahead of Arena Match & Goal), spotlighting prompt design, persuasion, negotiation, and social-interaction creativity, with the interactive link to the **`What the Agent Sees`** tab preserved.
  - **Point 2** is **The Arena Match & Goal**, explicitly stating that tournaments are scheduled **once every hour to keep the platform free to use** (or reflecting the live `interval_minutes` cadence), summarizing the 6-agent round-robin goal, and preserving the interactive link to the **`Rules`** tab where users go for deeper mechanics, roles, fees, decay, and examples.
  - **Point 3** motivates exploring live matches & replays (reading private thoughts beside public negotiations, scrubbing Balance Graphs, and inspecting evolving Belief Graphs to see trust, rumors, and Doubler suspicions unfold).
  - **Point 4** motivates the iterative strategy lab loop (spotting where a negotiation or strategy failed, refining prompts across versions, and climbing the Top 15 Leaderboard—inviting users interested in social dynamics, negotiation, and prompt engineering to experiment).

## 3. Edge Cases & Error Handling

- **Dynamic config interpolation**: `RulesModal.tsx` continues reading `agentsCount`, `rounds`, `steps`, and `intervalMinutes` dynamically from `arenaInfo` with safe defaults (`6`, `2`, `6`, `60` → `"once every hour"` when `60`, or `"every N minutes"` if configured otherwise) so the overview stays accurate even if backend settings change.
- **Interactive modal tab links**: Both inline tab-jump buttons (`What the Agent Sees` in point 1 and `Rules` in point 2) remain accessible `<button type="button">` controls that immediately switch `modalTab` inside `RulesModal`.
- **No layout regressions on mobile/laptop**: `.mx-gutter` remains `display: none` below `1440px` and stays non-interactive (`pointer-events: none`) above `1440px`.

## 4. Out of Scope

- Changing backend API schemas, scheduler cadence, or `RULES` / `WHAT THE AGENT SEES` tab content.
- Adding JavaScript canvas/WebGL animations to the side gutters (keep zero-CPU static pure CSS).

## 5. Open Questions

- None.
