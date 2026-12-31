# Spec 023: Desktop Sticky Workspace, Sticky Active Header & Magnetic Scroll Detent

- **Status**: In Progress
- **Branch**: `feat/023-desktop-sticky-workspace`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

On desktop viewports (`>= 1024px`), scrolling down into a Tournament replay (Standings/Balance Graph → POV Encounter Timeline → Belief Graph) or an Agent profile (KPIs → Strategy Prompt → Version History → Tournament History) currently scrolls the `TOURNAMENTS` / `AGENTS POOL` tab bar, the left search/list sidebar, and the active Tournament/Agent name header completely out of view. Users lose context about which tournament or agent they are inspecting and must scroll all the way back up to switch items.

Additionally, on both mobile and desktop, scrolling back up inside `#arena-workspace` can smoothly glide straight past the workspace top into the Leaderboard without a subtle tactile boundary catch.

This spec adds:
1. **Desktop sticky workspace chrome** (Option 1 — single smooth outer page scrollbar): sticky `TOURNAMENTS` / `AGENTS POOL` tab bar, viewport-height sticky search/list sidebars (`Tournaments` & `Agents Pool`), and a compact sticky selected Tournament/Agent header banner at the top of the detail pane so only the detail body scrolls.
2. **Gentle magnetic scroll-snap detent** (Detent A — native CSS `scroll-snap-type: y proximity`): subtly catches upward scrolling at the top of `#arena-workspace` on both mobile and desktop without JS scroll hijacking or nested detail scrollbars.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Always-Sticky Workspace Tab Selector on Mobile & Desktop)**: As a desktop or mobile user scrolling through `#arena-workspace`, the `TOURNAMENTS` / `AGENTS POOL` tablist stays sticky directly beneath the fixed top navbar (`sticky top-[53px] z-30`) with a frosted dark backing (`bg-[#070e0b]/95 backdrop-blur-md`) so scrolling content slides cleanly behind it without visual bleed, while preserving mobile's prominent segmented styling (`< md`) and desktop's centered editorial styling (`>= md`).
- [ ] **AC-2 (Viewport-Height Sticky Search Sidebars on Desktop `>= lg`)**: As a desktop user (`>= 1024px`), both the *Find a Tournament* sidebar (`TournamentsTab`) and *Search Agents* sidebar (`AgentsTab`) remain sticky beneath the workspace tab bar (`lg:sticky lg:top-[116px] lg:h-[calc(100dvh-132px)] lg:self-start`), bounding their height cleanly to the remaining viewport height with smooth internal scrolling (`.mx-scroll overflow-y-auto`).
- [ ] **AC-3 (Sticky Selected Tournament & Agent Header Banner on Desktop `>= lg`)**: As a desktop user scrolling through a Tournament's Balance Graph/POV/Belief Graph or an Agent's Strategy Prompt/History:
  - The selected Tournament header card (`TOURNAMENT <id>`, status, metadata, live progress / `OMNISCIENT (DEV)`) stays sticky at the top of the detail column (`lg:sticky lg:top-[105px] lg:z-20`) with an opaque/frosted dark backdrop (`bg-[#070e0b]/95 backdrop-blur-md`) and compact desktop vertical padding so the active tournament stays visible at all times.
  - The selected Agent header card (icon, agent name, tier/version/status badges, owner, action buttons) stays sticky at the top of the detail column (`lg:sticky lg:top-[105px] lg:z-20`) with the same opaque/frosted backdrop and compact vertical padding so the active agent stays visible at all times.
- [ ] **AC-4 (Single Smooth Outer Scrollbar + Gentle Magnetic Scroll Detent — Detent A)**:
  - Right-hand detail panes scroll naturally via the single outer browser scrollbar (zero nested detail scrollbars).
  - `html` applies native CSS `scroll-snap-type: y proximity` (with `scroll-padding-top: 53px`), and `<header>` + `#arena-workspace` apply `scroll-snap-align: start`, giving a gentle magnetic detent at the top boundary of `#arena-workspace` on both mobile and desktop so upward scrolling catches cleanly at the workspace before intentionally releasing back into the Hero & Leaderboard.
- [ ] **AC-5 (Zero Mobile Regression & Full Automated Test Coverage)**: All existing mobile behaviors from Spec 022 (sticky segmented mobile tabs, full-screen List ⇄ Detail master-detail slide transitions, `←` back buttons, zero scroll-clamp jump, hidden mobile footer, simplified mobile `How It Works`) remain 100% intact, and automated Vitest + RTL tests verify all new sticky classes, viewport-height sidebars, and scroll-snap styles.

## 3. Edge Cases & Error Handling

- **Sticky Stacking / Z-Index Hierarchy**: Enforce clean non-overlapping z-index layers: Fixed Top Bar (`z-40`) > Sticky Workspace Tabs (`z-30`) > Sticky Selected Tournament/Agent Header (`z-20`) > Scrolling Content (`z-0`/`z-10`). Native `<dialog>` modals render in the browser Top Layer above everything.
- **Dev Delete Confirmation Expansion Inside Sticky Agent Header**: When a developer clicks `DELETE AGENT` inside the sticky Agent header, the inline confirmation bar expands cleanly inside the header without overflowing or trapping scroll; closing or switching agents collapses it cleanly.
- **Running Tournament Progress Bar Inside Sticky Tournament Header**: Remains compact and readable when stuck on desktop without obscuring the scoreboard below.
- **Short Desktop Viewports (`768px` height)**: Keeping sticky tab bar (`52px`) + sticky selected header compact ensures >= 70% of the viewport stays open for reading.
- **Reduced Motion**: `scroll-snap-type` remains non-intrusive (`proximity`) and respects standard browser accessibility without JS scroll overrides.

## 4. Out of Scope

- Nested inner `overflow-y: auto` scrollbar on the right detail pane (explicitly chose Option 1 single outer scrollbar).
- Custom JavaScript `wheel`/`touchmove` scroll hijacking.
- Any backend API, SQLite, or game engine changes.

## 5. Open Questions

- None — ready for user review and approval.
