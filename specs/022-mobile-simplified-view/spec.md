# Spec 022: Simplified Mobile Experience & Viewport Overflow Fix

- **Status**: In Progress
- **Branch**: `feat/022-mobile-simplified-view`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

Opening `https://trust-me.fly.dev` on a mobile phone (including LinkedIn's in-app browser) currently breaks layout in two major ways:
1. **Horizontal Viewport Blowout on the `TOURNAMENTS` Tab**: Missing `min-w-0` constraints on CSS Grid children in `TournamentsTab` and `AgentsTab` (plus no root `overflow-x: clip`) allow the 8-column scoreboard table and POV encounter panels to widen the mobile layout viewport beyond `100vw`. This causes mobile browsers to zoom out, distorting the fixed top bar (buttons overflow off-screen) and clipping `<dialog>` modals so they appear only partially.
2. **Desktop-Dense Content on Narrow Screens**: Heavy inspection widgets (`BalanceHistoryChart`, POV encounter scrubber/transcripts, radial SVG `BeliefGraphViewer`, full `What the Agent Sees` prompt inspector, and multi-column history tables) are designed for desktop monitors and overwhelm 360px–430px phones.

This spec fixes the root horizontal-overflow / modal-clipping bugs and delivers a **clean, simplified Option B mobile experience (`< 768px` / Tailwind `md:`)** inside the existing single React SPA—**without changing any desktop (`>= 768px`) layout, controls, or behavior**.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Zero Horizontal Overflow & Clean Mobile Modals)**: As a mobile user switching between `TOURNAMENTS` and `AGENTS POOL` or opening any modal (`How It Works`, `Create Agent`, `Login/Register`, `Dev`):
  - Flex/grid workspace containers (`App.tsx` `<main>`/tabpanels, `TournamentsTab`, `AgentsTab`) apply `min-w-0` and the Hero canvas container applies `overflow-x-clip` (fixing the real overflowing elements cleanly rather than masking overflow on `html`/`body`), preventing any tab or table from widening the mobile viewport past `100dvw`.
  - Switching to the `TOURNAMENTS` tab never alters the top bar scale or pushes buttons off-screen.
  - `MatrixDialog` (`dialog.mx-dialog`) fits cleanly inside mobile viewports (`max-width: min(calc(100dvw - 1rem), 680px)`, `max-height: 90dvh`, responsive `px-4 sm:px-6` padding) so modals are never partially clipped on phones.
- [ ] **AC-2 (Simplified Mobile Top Bar)**: As a mobile visitor (`< 768px`):
  - The fixed top bar displays only the compact `TRUST ME` logo button, `HOW IT WORKS`, and `LOGIN` / `LOGIN / REGISTER` (or compact signed-in user pill).
  - The top-bar `+ CREATE AGENT` button is hidden on mobile (`hidden md:inline-flex`), while the prominent `+ CREATE AGENT` CTA remains visible inside the Hero mascot block.
  - On desktop (`>= 768px`), the top bar remains completely unchanged (showing `HOW IT WORKS`, `+ CREATE AGENT`, and `LOGIN / REGISTER` / user pill).
- [ ] **AC-3 (Responsive Hero & Simplified Mobile Top-15 Leaderboard)**: As a mobile visitor (`< 640px` / `< 768px`):
  - The Hero block (mascot, headline morph, tagline, `+ CREATE AGENT` CTA, onboarding link, live progress/pulse) fits cleanly within `360px+` screens with zero horizontal overflow.
  - The Top-15 Leaderboard shows `#`, `Agent` (icon + name + tier badge), and `Avg Bal*` on narrow mobile screens (hiding `Win` and `GP` below `sm:` so rows never squeeze or overflow), while preserving all 5 columns on `sm:`+ screens.
- [ ] **AC-4 (Simplified Mobile `TOURNAMENTS` Tab — Option B)**: As a mobile visitor (`< 768px`) tapping `TOURNAMENTS`:
  - The tournament feed list stays compact and scrollable (`max-h-[260px]` on mobile, `lg:max-h-[760px]` on desktop).
  - Selecting a tournament shows only its basic header (ID, status, seed, live progress bar if running) and a **simplified 4-column standings table** (`Rank`, `Agent`, `Role`, `Final` — hiding `Start`, `Sent`, `Received`, and profile jump columns below `md:`).
  - The `SCOREBOARD ⇄ BALANCE GRAPH` switcher, `BalanceHistoryChart`, and the full **POV Replay / Encounter Scrubber / Step Timeline / Radial Belief Graph** section are hidden on `< md` (`hidden md:block`) and replaced with a compact Matrix desktop callout (`md:hidden`) noting that Balance Graphs, POV negotiations, and Subjective Belief Graphs are available on desktop.
  - On desktop (`>= 768px`), all tournament controls, columns, Balance Graph, POV replay, and Belief Graph remain 100% unchanged.
- [ ] **AC-5 (Simplified Mobile `AGENTS POOL` Tab — Option B)**: As a mobile visitor (`< 768px`) tapping `AGENTS POOL` (or tapping an agent from the Leaderboard):
  - The agent directory stays compact and scrollable (`max-h-[260px]` on mobile) with search and tier/status filters.
  - Selecting an agent displays its header, 4 core KPI metrics (`Rolling Avg`, `All-Time Avg`, `Win / Survival`, `Matches / Wins`), and strategy prompt section (with owner edit/retire and dev delete controls intact).
  - Dense **Version History** and **Tournament History** tables are hidden on `< md` (`hidden md:block`) with a compact `md:hidden` note pointing to desktop for full version diffs and match replays.
  - On desktop (`>= 768px`), all agent sections remain 100% unchanged.
- [ ] **AC-6 (Simplified Mobile `HOW IT WORKS` Modal)**: As a mobile visitor (`< 768px`) opening `HOW IT WORKS`:
  - Only the **`OVERVIEW`** and **`RULES`** tabs appear in the modal tab bar on mobile (`WHAT THE AGENT SEES` tab button is `hidden md:inline-flex`).
  - Inside `OVERVIEW` and `RULES`, the interactive `What the Agent Sees` button/CTA is hidden on mobile (`hidden md:inline` / `hidden md:inline-flex`) and replaced by a clear mobile-only note (`md:hidden`) mentioning that **What the Agent Sees** (exact system prompt, live context, and tool schemas) can be inspected on the desktop version.
  - On desktop (`>= 768px`), all three tabs (`OVERVIEW`, `RULES`, `WHAT THE AGENT SEES`) and interactive cross-links work identically to today.
- [ ] **AC-7 (Zero Desktop Regression Verified)**: All existing 52 Vitest + RTL tests continue passing, plus new automated Vitest assertions verify the responsive mobile classes, overflow guards, mobile desktop-only callouts, and preserved desktop behavior.
- [ ] **AC-8 (Prominent Sticky Mobile Workspace Tabs, Master-Detail Slide & Typography Polish)**: As a mobile visitor (`< 768px`):
  - The `TOURNAMENTS` / `AGENTS POOL` tab selector stays **sticky directly below the fixed top bar** (`sticky top-[53px]`) with prominent high-contrast active/inactive styling so the active section is always unmistakable while scrolling.
  - Both `TOURNAMENTS` and `AGENTS POOL` use a fluid **full-screen List ⇄ Detail master-detail slide flow** on `< md`: tapping a tournament or agent smoothly slides into its detail view with a `←` back-arrow button returning to the full list (with tapping a Leaderboard agent or live tournament progress bar opening straight into detail view), while desktop (`>= md`) keeps both panes visible side by side unchanged.
  - Selected Agent Card titles and KPI metrics use refined, proportional mobile typography (`text-base sm:text-2xl` / `text-base sm:text-xl`) instead of oversized desktop sizing.
  - The bottom `"PUBLIC BETA"` disclosure footer is hidden on mobile (`hidden md:block`) while remaining visible on desktop.

## 3. Edge Cases & Error Handling

- **Resizing from Desktop to Mobile While on `WHAT THE AGENT SEES` Tab**: Because `RulesModal` resets `modalTab` to `"overview"` on every open, mobile users opening the modal always land cleanly on `OVERVIEW`; if a desktop user narrows their browser while viewing `WHAT THE AGENT SEES`, either keeping the panel hidden below `md:` or switching cleanly avoids broken horizontal layout.
- **Mobile Workspace Tab Bar (`TOURNAMENTS` / `AGENTS POOL`)**: Reduce excessive `gap-14` horizontal tab spacing on `< sm` (`gap-6 sm:gap-24 md:gap-32`) so tab labels with counts never overflow or wrap on `360px` screens.
- **Long Agent Names & Signed-In Usernames in Mobile Top Bar**: Apply `truncate` / `max-w-[96px] sm:max-w-none` on `@username` inside the top bar pill so long usernames never push `LOGOUT` off-screen.
- **Mobile `PixelMorphHeadline` Width**: Ensure the hero headline wrapper scales down cleanly (`text-2xl sm:text-5xl`) and never pushes page width past `100vw`.
- **No Backend Changes**: Zero API contract, SQLite schema, or backend logic modifications needed.

## 4. Out of Scope

- Native mobile app, PWA install manifest, or separate mobile routes.
- Full mobile-interactive POV Encounter Scrubber, Balance Graph touch tooltips, or Radial SVG Belief Graph pan/zoom (intentionally desktop-only).
- Git history personal email cleanup (next operational step right after this spec).

## 5. Open Questions

- None — ready for user review and approval.
