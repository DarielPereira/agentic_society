# Plan 022: Simplified Mobile Experience & Viewport Overflow Fix

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

We keep a **single React SPA** and apply targeted responsive breakpoints (`< sm` 640px / `< md` 768px) with **zero desktop (`>= 768px`) visual or behavioral changes**, zero backend changes, and zero new dependencies. Following Modern Web Guidance (`responsive-design`, `form-factor-adaptation`, `responsive-table`), we fix the **actual overflowing containers** rather than hiding overflow on `html`/`body`.

### 1.1 Root Viewport, Flex/Grid Sizing & Mobile Dialog Fixes (AC-1)
- **`web/src/styles/matrix.css`**:
  - Add `scroll-padding-top: 4.5rem;` on `html` so keyboard/anchor focus never lands under the fixed top bar.
  - Upgrade `dialog.mx-dialog` / `dialog.mx-dialog-wide` to use dynamic viewport units:
    - `max-width: min(calc(100dvw - 1rem), 680px);` (and `min(calc(100dvw - 1rem), 1320px)` for wide dialogs)
    - `max-height: 90dvh;` (with `92vh` fallback declared first)
  - Add `overflow-wrap: break-word;` on `body` so long IDs/strings never widen a mobile viewport.
- **`web/src/components/MatrixDialog.tsx`**:
  - Tighten mobile padding cleanly: header `px-4 py-3 sm:px-6`, headerExtra `px-4 sm:px-6`, body `px-4 py-3.5 sm:px-6 sm:py-4`, ensuring full usable width on 360px phones while keeping `sm:`+ desktop spacing identical.
- **`web/src/App.tsx`**:
  - Add `min-w-0` on `<main>` and both `<div role="tabpanel">` containers so child tables/flex rows can never stretch the document width.
  - Tighten mobile tablist spacing (`gap-6 sm:gap-24 md:gap-32` and `text-xs sm:text-base`) so `TOURNAMENTS (N)` and `AGENTS POOL (N)` fit cleanly on 360px screens.
- **`web/src/components/TopBlock.tsx`**:
  - Add `overflow-x-clip` on the Hero `<section>` ONLY so the decorative `PixelMorphHeadline` particle `<canvas>` (`left: -28px` / `+56px` bleed) never pushes page width past `100dvw`.
  - Scale mobile headline slightly (`text-2xl sm:text-5xl xl:text-[3.2rem]`) so `"I'LL MAKE YOU RICH"` / `"YOU'LL MAKE ME RICH"` fits cleanly without overflow on 360px screens.

### 1.2 Simplified Mobile Top Bar & Top-15 Leaderboard (AC-2, AC-3)
- **`web/src/components/TopBlock.tsx`**:
  - **Top Bar (`< md`)**:
    - Hide the top-bar `+ CREATE AGENT` button on mobile (`hidden md:inline-flex`), keeping the Hero block's `+ CREATE AGENT` CTA as the primary mobile deploy button.
    - Keep `TRUST ME` logo + `HOW IT WORKS` + `LOGIN` (`< sm`: compact `LOGIN`; `sm:`+: `LOGIN / REGISTER`) / signed-in user pill on **one crisp row** (`flex-nowrap`, compact `px-2.5 py-1 text-[11px] sm:px-3.5 sm:py-1.5 sm:text-xs`, `max-w-[84px] truncate sm:max-w-none` on `@username`).
    - On `md:`+ desktop, every button, label, and spacing stays identical.
  - **Top-15 Leaderboard (`< sm`)**:
    - Keep `#`, `Agent` (icon + name + tier badge), and `Avg Bal*` on mobile; mark `Win` and `GP` headers/cells `hidden sm:table-cell` (updating the empty-row `colSpan` cleanly via responsive empty cells so table structure remains valid at all widths).

### 1.3 Simplified Mobile `TOURNAMENTS` & `AGENTS POOL` Tabs — Option B (AC-4, AC-5)
- **`web/src/components/TournamentsTab.tsx`**:
  - Add `min-w-0` on `<aside>` and cap mobile list height (`max-h-[260px] lg:max-h-[820px]`) so mobile users immediately see both the tournament picker and selected match KPIs.
  - Wrap `TOURNAMENT {id}` cleanly on narrow screens (`break-words text-sm sm:text-xl`) and hide the dev `OMNISCIENT (DEV)` toggle below `md:` (`hidden md:flex`) since POV/Omniscient replays are desktop-only.
  - Hide the `SCOREBOARD ⇄ BALANCE GRAPH` switcher (`hidden md:flex`) and `BalanceHistoryChart` on mobile (`< md`), always rendering the simplified standings table on mobile.
  - In the standings table, mark `Start`, `Sent`, `Received`, and `See agent card` headers & cells `hidden md:table-cell` so mobile renders a crisp 4-column table (`Rank`, `Agent`, `Role`, `Final`) that fits inside 360px with zero horizontal blowout!
  - Mark the entire `pov-analysis-panel` container `hidden md:block`, and render a clean `md:hidden` Matrix desktop callout directly beneath the standings:
    > *"Desktop View: Open Trust Me on a larger screen to inspect Balance Graphs, step-by-step POV negotiations, and Subjective Belief Graphs."*
- **`web/src/components/AgentsTab.tsx`**:
  - Add `min-w-0` on `<aside>` and `<section>`, cap mobile directory height (`max-h-[260px] lg:max-h-[680px]`).
  - Keep Agent Header, 4 core KPIs, and Strategy Prompt section (with owner edit/retire & dev delete) fully usable on mobile.
  - Mark the **Version History** and **Tournament History** blocks `hidden md:block`, and render a compact `md:hidden` Matrix note:
    > *"Desktop View: Open Trust Me on a larger screen to inspect full prompt version diffs and tournament replay history."*

### 1.4 Simplified Mobile `HOW IT WORKS` Modal (AC-6)
- **`web/src/components/RulesModal.tsx`**:
  - Mark the `WHAT THE AGENT SEES` tab button `hidden md:inline-flex` so mobile users see only **`OVERVIEW`** and **`RULES`**.
  - Inside `OVERVIEW` (section 1): render the interactive `What the Agent Sees` button as `hidden md:inline`, paired with a `md:hidden` inline note: *"Check What the Agent Sees on desktop to inspect the exact system prompt, live context, and tools paired with your strategy."*
  - Inside `RULES` (Card 5): hide the `INSPECT WHAT THE AGENT SEES →` button on mobile (`hidden md:inline-flex`) and show a compact `md:hidden` note pointing users to the desktop version to inspect the exact prompt & tool schemas.
  - Mark the `agent_context` tabpanel wrapper with `md:block` (keeping `hidden={modalTab !== "agent_context"}` behavior intact on desktop while never rendering wide prompt dumps on mobile).

### Trade-offs & Why This Approach
- **Alternative considered**: JS `matchMedia` conditional unmounting (`isMobile` hook).
  - **Why CSS breakpoints (`sm:` / `md:`) are better**: Zero SSR/hydration mismatch, instant response on browser resize/orientation change, zero extra React state/listeners, and **zero impact on existing desktop RTL/jsdom tests** (which render full DOM and assert desktop interactions cleanly!).

## 2. Affected Files

- `backend/`: None
- `web/`:
  - `web/src/styles/matrix.css` *(html `scroll-padding-top`, `body overflow-wrap`, `dvw`/`dvh` dialog sizing)*
  - `web/src/components/MatrixDialog.tsx` *(tighter mobile `px-4 sm:px-6` padding)*
  - `web/src/App.tsx` *(`min-w-0` on `<main>` & tabpanels; responsive tablist gap/font)*
  - `web/src/components/TopBlock.tsx` *(mobile-only `HOW IT WORKS` + `LOGIN` top bar, hero `overflow-x-clip` & responsive heading, simplified mobile leaderboard columns)*
  - `web/src/components/TournamentsTab.tsx` *(compact mobile feed, 4-col mobile standings, desktop-only Balance Graph & POV/Belief panel + mobile desktop-view callout)*
  - `web/src/components/AgentsTab.tsx` *(`min-w-0`, compact mobile directory, desktop-only Version/Tournament History + mobile desktop-view callout)*
  - `web/src/components/RulesModal.tsx` *(hide `WHAT THE AGENT SEES` tab/buttons below `md:` + mobile desktop-only mentions)*
  - `web/tests/TopBlock.test.tsx` *(assert mobile top-bar responsive hiding of `+ CREATE AGENT`, compact `LOGIN`, and simplified mobile leaderboard columns)*
  - `web/tests/TournamentsTab.test.tsx` *(assert `min-w-0`, 4-col mobile standings responsive classes, desktop-only `pov-analysis-panel`, and mobile desktop callout)*
  - `web/tests/AgentsTab.test.tsx` *(assert desktop-only history sections and mobile desktop callout)*
  - `web/tests/Modals.test.tsx` *(assert `WHAT THE AGENT SEES` tab/CTA hidden below `md:` + mobile desktop mention while desktop tab navigation still works)*

## 3. TDD Test Strategy

All tests run offline via `npm --prefix web run check` (`eslint`, `tsc --noEmit`, `vitest run`) + `npm --prefix web run build`:

- `web/tests/TopBlock.test.tsx`:
  - Verify top-bar `+ CREATE AGENT` has `hidden md:inline-flex` while hero `+ CREATE AGENT` remains always visible.
  - Verify leaderboard `Win` and `GP` headers/cells use `hidden sm:table-cell` while `#`, `Agent`, and `Avg Bal*` stay visible on mobile.
- `web/tests/TournamentsTab.test.tsx`:
  - Verify `Start`, `Sent`, `Received`, and `See agent card` columns use `hidden md:table-cell`, `pov-analysis-panel` uses `hidden md:block`, and the mobile desktop-experience callout (`md:hidden`) renders cleanly.
- `web/tests/AgentsTab.test.tsx`:
  - Verify Tournament History & Version History sections use `hidden md:block` and the mobile desktop-experience note (`md:hidden`) renders cleanly.
- `web/tests/Modals.test.tsx`:
  - Verify `WHAT THE AGENT SEES` tab has `hidden md:inline-flex`, the mobile desktop-only prompt-inspector note is present with `md:hidden`, and clicking `WHAT THE AGENT SEES` / `INSPECT WHAT THE AGENT SEES` on desktop continues working identically.

## 4. Atomic Task Breakdown

- [x] **T1**: Fix root viewport overflow & mobile `<dialog>` sizing (`matrix.css`, `MatrixDialog.tsx`, `App.tsx`, Hero `overflow-x-clip`) + simplify mobile Top Bar & Top-15 Leaderboard (`TopBlock.tsx`) with TDD tests in `web/tests/TopBlock.test.tsx`.
- [x] **T2**: Implement Option B simplified mobile `TOURNAMENTS` and `AGENTS POOL` tabs (`TournamentsTab.tsx`, `AgentsTab.tsx`) with TDD tests in `web/tests/TournamentsTab.test.tsx` and `web/tests/AgentsTab.test.tsx`.
- [x] **T3**: Simplify mobile `HOW IT WORKS` modal (`RulesModal.tsx` — `Overview` + `Rules` on mobile, desktop-only mention for `What the Agent Sees`) with TDD tests in `web/tests/Modals.test.tsx`, and run full `web` + `backend` CI-parity checks.
- [x] **T4**: Upgrade mobile workspace UX: sticky prominent `TOURNAMENTS` / `AGENTS POOL` tabs below top bar, fluid full-screen List ⇄ Detail slide transitions with `←` back-arrow navigation in `TournamentsTab` & `AgentsTab`, proportional mobile Agent Card title & KPI typography, and hiding the `PUBLIC BETA` footer on mobile (`hidden md:block`) with zero desktop regressions and full TDD coverage.

## 5. Recommended MCP Servers (Optional)

None needed.
