# Plan 025: Developer-Only Failure Details, Morphing Top-Bar Mascot Icon, Tab Focus Shift & Scroll Cue

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

All four improvements stay strictly zero-dependency and low-cost across `backend/` and `web/`:

### 1.1 Developer-Only Failure Diagnostics (`replay.py` + `TournamentsTab.tsx`)
- **Backend (`backend/src/agentic_society/arena/replay.py`)**: In `_build_tournament_detail`, change:
  ```python
  error_msg = row["error_message"] if is_dev else None
  ```
  (instead of `if (is_dev or t_status == "failed")`).
  - *Trade-off*: Enforcing redaction at the API boundary prevents raw billing/429 error URLs from leaking in HTTP responses/DevTools Network tab, while keeping `tournaments.error_message` persisted in SQLite for developer inspection.
- **Frontend (`web/src/components/TournamentsTab.tsx`)**: Defense-in-depth UI check: render the red `TOURNAMENT FAILED // ...` alert only when `Boolean(user?.is_developer) && selectedTournament.status === "failed" && Boolean(selectedTournament.error_message)`.

### 1.2 Scroll-Synced Morphing Hero-Mascot Top-Bar Icon (`TopBlock.tsx`)
- Replace `<AgentIcon iconId="prism_eye" size={20} />` inside the fixed navbar `TRUST ME` button with a dedicated `HeroBrandIcon` inline SVG (`24×24` inside the `32×32` ring container) sharing the exact visual DNA of the Hero mascot (white rounded helmet, ear pods, antenna bulb, dark visor, green scarf).
- Drive two overlaid expression/accent layers (`data-testid="topbar-mascot-friendly"` and `data-testid="topbar-mascot-evil"`) directly from `evilProgress` (`0..1`):
  - **Friendly layer (`opacity: 1 - evilProgress`)**: cyan antenna & ear pods, glowing emerald rounded eyes + friendly smile.
  - **Evil layer (`opacity: evilProgress`)**: crimson antenna & ear pods, glowing crimson angled eyes + sinister smirk.
  - **Outer ring tint**: shifts smoothly from emerald (`emerald-500/10 ring-emerald-400/35`) to crimson (`red-500/15 ring-red-400/50`) as `evilProgress >= 0.5`.
- *Trade-off vs. shrinking the 364px WebP*: At `32×32` CSS pixels, the full-body mascot+money-pile WebP shrinks the face to ~8px (muddy); an inline vector Hero head stays razor-sharp on every DPR, adds ~1 KB, and cross-fades cleanly in lockstep with `evilProgress`.

### 1.3 Workspace Focus Shift on Tab Click (`App.tsx`)
- In `App.tsx`, update `handleSelectTab(tab: ArenaTab)` to call `scrollToWorkspace()` after updating mobile list reset & URL state.
- `scrollToWorkspace()` already targets `#arena-workspace` (`scroll-mt-[53px]`, directly under the fixed top bar) and honors `prefers-reduced-motion: reduce` (`behavior: "auto"` vs. `"smooth"`). Works identically on desktop and mobile.

### 1.4 Subtle Reactive Scroll-Down Cue (`ScrollDownCue.tsx` + `matrix.css`)
- Create a small, self-contained `web/src/components/ScrollDownCue.tsx` mounted in `App.tsx`, taking `hidden: boolean` (true when any modal — `rulesOpen || createOpen || authOpen || devOpen` — is open) and `onScrollNext: () => void`.
- Visibility check (`computeHasMoreBelow`):
  - Checks `document.documentElement.scrollHeight - (window.scrollY + window.innerHeight) > 48`.
  - Subscribes to passive `window` `scroll` & `resize` events (throttled via `requestAnimationFrame`) and `ResizeObserver` on `document.body` (guarded with `typeof ResizeObserver !== "undefined"` for jsdom/older environments).
  - Hides smoothly (`opacity-0 pointer-events-none translate-y-2`) when at/near bottom or when `hidden` is true.
- Click behavior:
  - If `#arena-workspace` top is still below the top bar (`rect.top > 72`), calls `scrollToWorkspace()` to jump directly to the workspace; otherwise smoothly scrolls down by `Math.round(window.innerHeight * 0.7)` (honoring `prefers-reduced-motion: reduce`).
- Visual styling:
  - Fixed arrows-only circular badge centered near the bottom edge (`bottom-1.5 left-1/2 -translate-x-1/2 md:bottom-3`), dark frosted `#07110c/88` with subtle emerald ring (`ring-emerald-400/35`), stacked dual SVG chevrons gently bobbing with GPU-only CSS `@keyframes mx-scroll-cue` (disabled under `prefers-reduced-motion: reduce`), automatically hidden once `#arena-workspace` covers most of the viewport (`rect.top <= 0.35 * innerHeight`), near page bottom, or while any modal is open.
  - Zero polling intervals, zero external dependencies.

## 2. Affected Files

- `backend/`:
  - `backend/src/agentic_society/arena/replay.py` *(restrict `error_message` to developer viewers only)*
  - `backend/tests/test_arena_api_tournaments.py` *(TDD test verifying failed tournament `error_message` is hidden from anonymous/regular users and shown to developers)*
- `web/`:
  - `web/src/styles/matrix.css` *(add subtle GPU `@keyframes mx-scroll-cue` + reduced-motion disable)*
  - `web/src/components/ScrollDownCue.tsx` *(new lightweight reactive scroll-down indicator component)*
  - `web/src/components/TournamentsTab.tsx` *(gate `TOURNAMENT FAILED // ...` alert on `user?.is_developer`)*
  - `web/src/components/TopBlock.tsx` *(replace `prism_eye` with scroll-synced good↔evil `HeroBrandIcon`)*
  - `web/src/App.tsx` *(call `scrollToWorkspace()` in `handleSelectTab` and mount `<ScrollDownCue />`)*
  - `web/tests/TournamentsTab.test.tsx` *(test failed tournament error banner hidden for anonymous/regular users and shown for developer)*
  - `web/tests/TopBlock.test.tsx` *(test top-bar Hero mascot icon friendly→evil transition synced with scroll `evilProgress`)*
  - `web/tests/ScrollDownCue.test.tsx` *(new TDD suite for show/hide on scroll/bottom/modal-open and click scroll behavior)*
  - `web/tests/App.test.tsx` *(test clicking `TOURNAMENTS` / `AGENTS POOL` tabs shifts focus to `#arena-workspace`)*

## 3. TDD Test Strategy

- `backend/tests/test_arena_api_tournaments.py`:
  - Insert/trigger a `failed` tournament with a realistic `error_message` (`Error code: 429 ...`).
  - Verify anonymous `GET /api/tournaments/{id}` returns `status == "failed"` and `error_message is None`.
  - Verify non-developer registered user gets `error_message is None`.
  - Verify developer user gets the exact stored `error_message`.
- `web/tests/TournamentsTab.test.tsx`:
  - Render a `failed` tournament with `error_message`: assert `TOURNAMENT FAILED` alert is absent for `user={null}` and non-dev `user`, and present for `user={{ ..., is_developer: true }}`.
- `web/tests/TopBlock.test.tsx`:
  - Verify `topbar-mascot-friendly` starts at `opacity: 1` and `topbar-mascot-evil` at `opacity: 0`, and after scrolling (`scrollY = 180`) transitions to `opacity: 0` / `opacity: 1` in sync with `mascot-evil-overlay`.
- `web/tests/ScrollDownCue.test.tsx`:
  - Mock viewport metrics (`scrollHeight`, `innerHeight`, `scrollY`): verify cue is visible when >48px remains below, hides cleanly when scrolled to bottom or when `hidden={true}` (modal open), and invokes `onScrollNext` when clicked.
- `web/tests/App.test.tsx`:
  - Verify clicking `AGENTS POOL` and `TOURNAMENTS` tabs invokes `scrollIntoView` on `#arena-workspace`.

## 4. Atomic Task Breakdown

- [x] **T1**: Restrict failed tournament `error_message` to developers in `backend/src/agentic_society/arena/replay.py` and `web/src/components/TournamentsTab.tsx` with backend + frontend TDD tests.
- [x] **T2**: Replace the navbar icon next to `TRUST ME` with the scroll-synced friendly↔evil inline-SVG `HeroBrandIcon` in `web/src/components/TopBlock.tsx` with TDD coverage in `web/tests/TopBlock.test.tsx`.
- [x] **T3**: Add `ScrollDownCue` (`web/src/components/ScrollDownCue.tsx` + `matrix.css`), wire workspace focus shift on tab click (`handleSelectTab`) and `<ScrollDownCue />` in `web/src/App.tsx`, add TDD tests in `ScrollDownCue.test.tsx` & `App.test.tsx`, and run full CI-parity validation across `backend/` and `web/`.

## 5. Recommended MCP Servers (Optional)

None needed.
