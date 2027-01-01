# Spec 025: Developer-Only Failure Details, Morphing Top-Bar Mascot Icon, Tab Focus Shift & Scroll Cue

- **Status**: In Progress
- **Branch**: `feat/025-ui-navigation-and-error-visibility`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

Four targeted UX, branding, and operational-hygiene refinements remain before the public launch:

1. **Public exposure of raw failure diagnostics**: Currently, `replay.py` returns `error_message` on failed tournaments to *all* viewers (`is_dev or t_status == "failed"`), causing `TournamentsTab.tsx` to display raw upstream billing/provider error strings (e.g., `TOURNAMENT FAILED // Error code: 429 - Your project has exceeded its monthly spending cap...`) to anonymous public visitors. That banner and its underlying API field should be visible **only when logged in as a developer**.
2. **Disconnected top-bar brand mark**: The fixed navbar icon beside `TRUST ME` still uses the generic `prism_eye` pixel icon instead of the platform's signature Hero mascot, and does not react when the Hero transitions from friendly green to scheming red on scroll.
3. **Passive workspace tab clicks**: Clicking `TOURNAMENTS` or `AGENTS POOL` switches the tab without shifting the viewport to the workspace block, which is especially noticeable when clicked from the upper half of the page on both desktop and mobile.
4. **No below-the-fold scroll cue**: Visitors landing on the top block (or partway through long replays/lists) have no subtle visual cue indicating there is more content below the current viewport.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Developer-Only Tournament Failure Diagnostics — Backend + Frontend)**:
  - **Backend (`replay.py`)**: `GET /api/tournaments/{tournament_id}` returns `error_message` **only** when `viewer is not None and viewer.is_developer`; anonymous and non-developer authenticated users receive `error_message: null` even when `status == "failed"`.
  - **Frontend (`TournamentsTab.tsx`)**: The red `TOURNAMENT FAILED // ...` diagnostic alert box renders **only** when `user?.is_developer` is true and `selectedTournament.error_message` is non-empty. Non-developers still see the tournament's `FAILED` status badge in the header/feed without any internal error details.
  - Existing developer omniscient & diagnostic workflows remain intact.
- [ ] **AC-2 (Morphing Hero-Mascot Top-Bar Icon)**:
  - Replaces the `prism_eye` icon next to `TRUST ME` in the fixed navbar (`TopBlock.tsx`) with a crisp, inline-SVG miniature **Hero Mascot head** (matching the Hero mascot's white rounded helmet, antenna bulb, ear pods, dark visor, and green scarf) sized cleanly for the `32×32` badge.
  - Transitions smoothly between **friendly (emerald visor eyes + smile + cyan antenna/ear pods + emerald badge ring)** and **evil (crimson angled visor eyes + sinister smirk + crimson antenna/ear pods + crimson badge ring)** driven by the **exact same `evilProgress` (`0..1`)** scroll state as the main Hero mascot and `PixelMorphHeadline`—so both morph in perfect lockstep.
- [ ] **AC-3 (Workspace Focus Shift on Tab Click — Desktop & Mobile)**:
  - Clicking either the `TOURNAMENTS` or `AGENTS POOL` tab button in `App.tsx` (`handleSelectTab`) smoothly scrolls the workspace block (`#arena-workspace`) into view directly beneath the fixed top bar (`scrollToWorkspace()`, respecting `prefers-reduced-motion: reduce`), on both desktop and mobile viewports.
  - Preserves existing mobile list-reset behavior (`setMobileListResetSeq`) and URL `?tab=` sync.
- [ ] **AC-4 (Subtle Scroll-Down Content Indicator — Desktop & Mobile)**:
  - Displays a lightweight, non-invasive fixed arrow-only scroll cue (animated downward chevrons in Matrix-emerald styling, no text label) centered near the bottom edge (`bottom-1.5` on mobile, `md:bottom-3` on desktop) whenever meaningful scrollable content remains below the viewport (`scrollHeight - (scrollY + innerHeight) > 48px`) **and** the bottom workspace (`#arena-workspace`) is not yet covering most of the screen (`rect.top > 0.35 * innerHeight`).
  - Automatically hides (`opacity-0 pointer-events-none`) once the workspace panels cover most of the viewport, when near the bottom of the page, OR whenever a modal (`<dialog>`) is open so it never overlaps dialogs, replays, or mobile panels.
  - Updates reactively on scroll, viewport resize, and dynamic content height changes (`ResizeObserver` on `document.body` / tab switches).
  - Clicking the cue smoothly advances the viewport downward (to `#arena-workspace` when above it, or by ~70% of viewport height otherwise, respecting `prefers-reduced-motion: reduce`).
  - Uses GPU-only CSS `@keyframes` (`transform`/`opacity`) that pause cleanly under `@media (prefers-reduced-motion: reduce)`.
- [ ] **AC-5 (Validation & Zero Regressions)**:
  - Backend unit/API tests verify `error_message` is redacted (`None`) for anonymous & regular users and exposed for developer users on failed tournaments.
  - Web unit/integration tests cover: dev-only failed-tournament banner visibility, top-bar Hero mascot icon sync with `evilProgress` scroll morph, `TOURNAMENTS`/`AGENTS POOL` tab-click scroll-to-workspace behavior, and scroll-down cue show/hide/click behavior.
  - Full `backend/` (`ruff`, `pytest`) and `web/` (`eslint`, `tsc --noEmit`, `vitest`, `vite build`) suites pass cleanly.

## 3. Edge Cases & Error Handling

- **Non-developer reloads a failed tournament URL directly**: Backend returns `error_message: null` and UI renders no red diagnostic box; standings/header still render cleanly.
- **User clicks an already-active tab while scrolled partway up**: Still scrolls cleanly to `#arena-workspace` (and resets mobile detail pane back to the list) so clicking a tab always feels responsive and predictable.
- **Short pages / tall 4K monitors where everything fits in one screen**: `scrollHeight - (scrollY + innerHeight) <= 48` evaluates false immediately, so the scroll-down cue stays hidden.
- **Dynamic height changes (switching tabs, expanding step cards, loading async API data)**: `ResizeObserver` recalculates whether more content exists below without polling intervals.
- **Reduced motion (`prefers-reduced-motion: reduce`)**: Scroll-down chevron stops bouncing and tab/cue smooth scrolling degrades cleanly to `behavior: "auto"`.

## 4. Out of Scope

- Agent Creation modal template cleanup (`Empty Canvas` + `Guided Creation`) — deferred to **Spec 026** as requested.
- Changing how `error_message` is stored in SQLite (it stays persisted in `tournaments.error_message` for developer debugging).
- Git history email trace cleanup (pre-public operational step).

## 5. Open Questions

- None — ready for user review and approval.
