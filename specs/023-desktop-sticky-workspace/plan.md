# Plan 023: Desktop Sticky Workspace, Sticky Active Header & Magnetic Scroll Detent

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

We deliver a clean, 100% CSS-driven sticky desktop workspace (Option 1 — single smooth outer page scrollbar) and gentle magnetic scroll detent (Detent A — native CSS `scroll-snap-type: y proximity`) with zero new dependencies, zero backend changes, and zero mobile regressions.

### 1.1 Exact Sticky Stacking Geometry & Z-Index Hierarchy
- **Layer 1 — Fixed Top Utility Bar (`TopBlock.tsx`)**: `fixed inset-x-0 top-0 z-40` (`h-8` + `py-2.5` + `border-b` = `53px`).
- **Layer 2 — Sticky Workspace Tab Bar (`App.tsx`)**:
  - `sticky top-[53px] z-30` on **all** breakpoints (removing `md:static` from Spec 022).
  - Keeps mobile's prominent 2-column segmented switcher below `md:`, and on `md:`+ uses `md:h-[52px] md:bg-[#060c09]/95 md:backdrop-blur-md md:shadow-[0_8px_24px_rgba(0,0,0,0.45)]` so scrolling detail content glides cleanly behind it without bleed. Exact bottom edge on desktop = `53px + 52px = 105px`.
- **Layer 3 — Viewport-Height Sticky Left Search Sidebars (`TournamentsTab.tsx`, `AgentsTab.tsx`)**:
  - Both `<aside>` sidebars receive `lg:sticky lg:top-[121px] lg:h-[calc(100dvh-137px)] lg:self-start` (replacing fixed `lg:max-h-[820px]` / `lg:max-h-[680px]`).
  - The search/filter block stays pinned at top of `<aside>` (`shrink-0`), while the list container (`mx-scroll flex-1 overflow-y-auto`) smoothly scrolls inside the exact remaining viewport height.
- **Layer 4 — Compact Sticky Selected Tournament / Agent Header (`TournamentsTab.tsx`, `AgentsTab.tsx`)**:
  - Both active header cards receive `lg:sticky lg:top-[105px] lg:z-20 lg:bg-[#070e0b]/95 lg:backdrop-blur-md lg:py-3 lg:shadow-[0_12px_28px_rgba(0,0,0,0.55)]` so the active Tournament (`TOURNAMENT trn_...`) or Agent (`Alice · SYS · v1`) remains anchored beneath the tab bar while the user scrolls through standings, Balance Graph, POV timeline, Belief Graph, strategy prompt, or history.
  - Because `bg-[#070e0b]/95` is nearly opaque and layered over the subtle top emerald gradient via an inner backdrop or layered gradient, scrolling tables and cards never bleed visually through the sticky header.
- **Native CSS Magnetic Scroll Detent (`matrix.css`, `TopBlock.tsx`, `App.tsx`)**:
  - `html`: `scroll-padding-top: 53px; scroll-snap-type: y proximity;`
  - `<header>` (`TopBlock.tsx`) and `<main id="arena-workspace">` (`App.tsx`): `snap-start` (plus `scroll-mt-[53px]` on `#arena-workspace` across all breakpoints so Leaderboard jumps align flush below the fixed navbar on both desktop and mobile).
  - **Why `y proximity` over JS wheel/touch listeners**: Runs natively on the browser compositor thread at 60–120fps, never traps momentum or breaks accessibility, and keeps one single outer scrollbar.

## 2. Affected Files

- `backend/`: None
- `web/`:
  - `web/src/styles/matrix.css` *(add `scroll-snap-type: y proximity` & `scroll-padding-top: 53px` on `html`)*
  - `web/src/components/TopBlock.tsx` *(add `snap-start` on `<header>`)*
  - `web/src/App.tsx` *(keep workspace tablist sticky at `top-[53px]` on desktop too with `md:h-[52px]` frosted backdrop; add `snap-start` & `scroll-mt-[53px]` on `#arena-workspace`)*
  - `web/src/components/TournamentsTab.tsx` *(viewport-height sticky `<aside>` `lg:sticky lg:top-[121px] lg:h-[calc(100dvh-137px)] lg:self-start`; compact sticky Tournament header `lg:sticky lg:top-[105px] lg:z-20` with opaque frosted backdrop)*
  - `web/src/components/AgentsTab.tsx` *(viewport-height sticky `<aside>` `lg:sticky lg:top-[121px] lg:h-[calc(100dvh-137px)] lg:self-start`; compact sticky Agent header `lg:sticky lg:top-[105px] lg:z-20` with opaque frosted backdrop)*
  - `web/tests/App.test.tsx` *(update tablist assertion to verify always-sticky `sticky top-[53px]` without `md:static` + `snap-start` on `#arena-workspace`)*
  - `web/tests/TournamentsTab.test.tsx` *(assert viewport-height sticky sidebar classes & sticky tournament header classes)*
  - `web/tests/AgentsTab.test.tsx` *(assert viewport-height sticky sidebar classes & sticky agent header classes)*

## 3. TDD Test Strategy

All checks run offline via `npm --prefix web run check && npm --prefix web run build`:

- `web/tests/App.test.tsx`:
  - Verify workspace tablist has `sticky` and `top-[53px]` and does NOT revert to `md:static`.
  - Verify `#arena-workspace` has `snap-start` and `scroll-mt-[53px]` while keeping mobile `min-h-[calc(100dvh-53px)] md:min-h-0`.
- `web/tests/TournamentsTab.test.tsx`:
  - Verify `tournaments-list-pane` has `lg:sticky`, `lg:top-[121px]`, `lg:h-[calc(100dvh-137px)]`, `lg:self-start`.
  - Verify `tournaments-detail-header` has `lg:sticky`, `lg:top-[105px]`, `lg:z-20`.
- `web/tests/AgentsTab.test.tsx`:
  - Verify `agents-list-pane` has `lg:sticky`, `lg:top-[121px]`, `lg:h-[calc(100dvh-137px)]`, `lg:self-start`.
  - Verify `agents-detail-header` has `lg:sticky`, `lg:top-[105px]`, `lg:z-20`.

## 4. Atomic Task Breakdown

- [x] **T1**: Add native CSS `scroll-snap-type: y proximity` detent (`matrix.css`, `TopBlock.tsx`) and keep workspace tabs sticky across both mobile & desktop (`App.tsx`) with TDD tests in `web/tests/App.test.tsx`.
- [x] **T2**: Make `TournamentsTab` & `AgentsTab` left search sidebars viewport-height sticky (`lg:sticky lg:h-[calc(100dvh-137px)]`) and selected Tournament/Agent header banners compact & sticky (`lg:sticky lg:top-[105px] lg:z-20`) with TDD tests in `web/tests/TournamentsTab.test.tsx` & `web/tests/AgentsTab.test.tsx`, then run full CI-parity checks.

## 5. Recommended MCP Servers (Optional)

None needed.
