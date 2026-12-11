# Plan 014: v0.4 Matrix-Bit Web Arena Shell, Top-10 Leaderboard, Modals & Agents Tab

- **Spec**: [spec.md](./spec.md)
- **Status**: Done

## 1. Technical Design & Trade-offs

We upgrade `web/` into a lean, strict-TypeScript **React 19 + Vite + Tailwind CSS v4** single-page application following **Modern Web Guidance** Baseline best practices and consuming the Spec 012–013 FastAPI endpoints directly via Vite's `/api` dev proxy (zero extra runtime state libraries, zero heavy UI kits, zero external image/icon dependencies).

### Key Architectural Choices & Low-Cost Alternatives Evaluated

1. **React 19 + Vite + Tailwind CSS v4 (`@tailwindcss/vite`)**
   - *Why*: Fast zero-config HMR and production bundling, tiny CSS output, strict TypeScript JSX checking, and seamless Vitest + React Testing Library integration (`jsdom`).
   - *Simpler alternative evaluated*: Vanilla TypeScript DOM templates — rejected because maintaining synchronized modals, live character counters, inline version editing, filterable master-detail lists, and the upcoming Spec 015 interactive SVG Belief Graph is substantially cleaner and less bug-prone in React.

2. **Native `<dialog>` Modals & Semantic Tabs (Modern Web Guidance)**
   - *Why*: Using native `<dialog>` opened via `showModal()` with `closedby="any"` (plus pointer-coordinate backdrop fallback for browsers lacking `closedby`) and `overscroll-behavior: contain` on `dialog:modal` + `overflow: hidden; overscroll-behavior: contain` on `dialog::backdrop` avoids third-party modal libraries (Radix/Headless UI) while providing built-in focus management, top-layer rendering, `Esc` dismissal, and zero body-scroll layout shifts.
   - *Tabs*: Native `<button type="button" role="tab" aria-selected>` styled from `aria-selected` with a `::after` border underline (WCAG 1.4.1 safe, no layout shift).

3. **Zero-Asset 16-Icon Matrix-Bit Pixel-Art SVG Catalogue**
   - *Why*: Crisp `16x16` pixel-grid `<svg shapeRendering="crispEdges">` artwork mapped 1-to-1 to the 16 backend `icon_id`s (`cipher_skull`, `neon_fox`, `byte_viper`, etc.) renders razor-sharp at every size, inherits Matrix-bit emerald/amber/cyan palettes, and avoids external CDNs or binary image bloat.

4. **Plain `fetch` Typed Client + Lightweight React Hooks (Zero Redux/TanStack Query Bloat)**
   - *Why*: The entire SPA talks to ~12 clean JSON endpoints with `credentials: "include"`. A small typed `api/client.ts` with typed `ApiError(status, detail)` and focused React state + 15s polling of `/api/arena/info` keeps bundle size tiny and unit tests 100% deterministic via mocked `fetch`.

5. **Readable Modern Matrix-Bit Palette**
   - *Why*: Deep obsidian surfaces (`#070B09` / `#0D1411` / `#121C17`), subtle dot-matrix canvas, crisp `1px` phosphor-emerald borders (`#1F4D35` / `#22C55E`), high-contrast soft-mint body text (`#E2F5EA`) with clean monospace/sans for long strategy prompts, amber (`#F59E0B`) for warnings/Doubler/paused alerts, and crimson (`#EF4444`) for errors/eliminations. `color-scheme: dark` on `:root`.

### Module Boundaries (`web/src/`)
- `styles/matrix.css` — Tailwind v4 import, Matrix-bit CSS custom properties, dot-matrix canvas, native `<dialog>` scroll-containment rules, tab `[aria-selected="true"]::after` underline, and subtle phosphor scrollbars.
- `api/types.ts` & `api/client.ts` — Strict TypeScript DTOs mirroring backend Pydantic models + `fetch` wrapper (`credentials: "include"`, `ApiError`).
- `lib/urlState.ts` — Pure URL query-param parser/serializer (`?tab=tournaments|agents&agent=<id>&match=<id>&pov=<id>`) with `history.replaceState` helper.
- `components/AgentIcon.tsx` — 16 crisp pixel-art SVG icons keyed by `icon_id` with deterministic fallback.
- `components/MatrixDialog.tsx` — Reusable native `<dialog>` wrapper implementing `showModal()`, `closedby="any"` + fallback light-dismiss, and accessible title/close button.
- `components/TopBlock.tsx` — Slim header bar (brand, Arena Pulse countdown/status, `RULES`, `+ CREATE AGENT`, `LOGIN / REGISTER` or user quota + `DEV`), economy strip, and compact 2-column Top-10 Leaderboard (`#1–#5` / `#6–#10`).
- `components/RulesModal.tsx`, `AuthModal.tsx`, `CreateAgentModal.tsx`, `DevSchedulerModal.tsx` — Interactive native `<dialog>` modals.
- `components/AgentsTab.tsx` — Left scrollable filterable directory + Right agent detail inspector (stats, visibility-scoped prompt, owner inline version editor + version history comparison, retire/reactivate, clickable tournament history).
- `components/TournamentsPreviewTab.tsx` — Spec 014 scrollable tournament feed + public standings preview shell (upgraded to full FoW POV timeline + SVG Belief Graph in Spec 015).
- `App.tsx` & `main.tsx` — Top-level arena state coordinator, polling, URL sync, error/retry banner, and cross-tab navigation.

## 2. Affected Files

- `web/`:
  - Modify: `web/package.json`, `web/package-lock.json`, `web/tsconfig.json`, `web/eslint.config.js`
  - Remove starter placeholder: `web/src/index.ts`, `web/tests/index.test.ts` (replaced by real SPA modules & tests)
  - Create:
    - `web/index.html`
    - `web/vite.config.ts`
    - `web/src/main.tsx`
    - `web/src/App.tsx`
    - `web/src/styles/matrix.css`
    - `web/src/api/types.ts`
    - `web/src/api/client.ts`
    - `web/src/lib/urlState.ts`
    - `web/src/components/AgentIcon.tsx`
    - `web/src/components/MatrixDialog.tsx`
    - `web/src/components/TopBlock.tsx`
    - `web/src/components/RulesModal.tsx`
    - `web/src/components/AuthModal.tsx`
    - `web/src/components/CreateAgentModal.tsx`
    - `web/src/components/DevSchedulerModal.tsx`
    - `web/src/components/AgentsTab.tsx`
    - `web/src/components/TournamentsPreviewTab.tsx`
  - Create tests:
    - `web/tests/setup.ts`
    - `web/tests/apiClient.test.ts`
    - `web/tests/urlState.test.ts`
    - `web/tests/AgentIcon.test.tsx`
    - `web/tests/TopBlock.test.tsx`
    - `web/tests/Modals.test.tsx`
    - `web/tests/AgentsTab.test.tsx`
    - `web/tests/App.test.tsx`
- `backend/`:
  - None in Spec 014 (FastAPI static bundle serving lands in Spec 015).

## 3. TDD Test Strategy

All frontend tests run 100% offline in Vitest (`jsdom` + `@testing-library/react` + `@testing-library/user-event`) with deterministic mocked `fetch` responses (zero live backend required during unit tests):

- `tests/apiClient.test.ts`: Verifies `credentials: "include"`, query serialization, JSON parsing, and typed `ApiError` extraction (`401`, `403`, `409`, `422`, `429`).
- `tests/urlState.test.ts`: Verifies parsing/sanitizing `?tab=&agent=&match=&pov=`, defaults, and clean URL serialization.
- `tests/AgentIcon.test.tsx`: Verifies all 16 catalogue icon IDs render crisp SVG elements plus graceful fallback for unknown IDs.
- `tests/TopBlock.test.tsx`: Verifies slim header controls, live Arena Pulse states (`RUNNING`, `PAUSED`, `NEXT MATCH`), 2-column Top-10 Leaderboard rendering (`#1–#5` and `#6–#10`), empty state, click-to-inspect callback, and developer button gating.
- `tests/Modals.test.tsx`: Verifies native `<dialog>` Rules modal, Login/Register submission + inline errors, Create Agent Free vs. Registered notice + 16-icon visual picker + live char counter + rate-limit/conflict error handling, and Developer Scheduler Pause/Resume/Trigger actions.
- `tests/AgentsTab.test.tsx`: Verifies search + tier/mine/status filters, public Free/System prompt display, `[CLASSIFIED]` locked panel for another user's Registered agent, owner inline **Edit -> Save New Version** + Version History per-version stats, Retire/Reactivate toggle, and clickable Tournament History callback.
- `tests/App.test.tsx`: End-to-end SPA integration verifying initial bootstrap, tab switching with URL sync, creating an agent and selecting it, clicking a leaderboard/history entry to navigate across tabs, and backend-offline retry banner.

## 4. Atomic Task Breakdown

- [x] **T1**: Upgrade `web/` to React 19 + Vite + Tailwind CSS v4 + Vitest (`jsdom` + Testing Library), configure `vite.config.ts` (`/api` proxy), `tsconfig.json`, `eslint.config.js`, `index.html`, and `src/styles/matrix.css` (`AC-1`).
- [x] **T2**: Implement typed API client (`src/api/types.ts`, `src/api/client.ts`) and URL query sync (`src/lib/urlState.ts`) with TDD unit tests (`AC-1`, `AC-4`).
- [x] **T3**: Implement 16-icon Matrix-bit pixel-art SVG catalogue (`src/components/AgentIcon.tsx`) and native `<dialog>` wrapper (`src/components/MatrixDialog.tsx`) with TDD tests (`AC-1`, `AC-3`).
- [x] **T4**: Implement `TopBlock.tsx` (slim header, Arena Pulse, economy strip, 2-column Top-10 Leaderboard) and modals (`RulesModal.tsx`, `AuthModal.tsx`, `CreateAgentModal.tsx`, `DevSchedulerModal.tsx`) with TDD RTL tests (`AC-2`, `AC-3`).
- [x] **T5**: Implement Bottom Block tabs (`AgentsTab.tsx` directory + visibility-scoped detail/version editor/history + `TournamentsPreviewTab.tsx` standings preview shell) with TDD RTL tests (`AC-4`, `AC-5`).
- [x] **T6**: Wire `App.tsx` + `main.tsx` (bootstrap, polling, URL sync, cross-tab navigation, error/retry banner), write end-to-end `tests/App.test.tsx`, and validate full `web/` + `backend/` CI gates (`AC-1`–`AC-6`).
- [x] **T7**: Visual polish pass from user review — wire approved Playwright MCP into `.agents/plugins/mcp-template/mcp_config.json`, replace boxy green borders with modern dark surface depth & prominent Hero brand header, remove redundant metadata/rules clutter, and rebuild `RulesModal` side-by-side with larger friendly prose + continuous auto-playing `ArenaFlowAnimation.tsx` SVG explainer (`AC-2`, `AC-3`).
- [x] **T8**: Add backend `GET /api/arena/prompt-preview` serving verbatim prompts & exact tool schemas (`take_turn`, `speak`, `update_beliefs`), upgrade `RulesModal` into a wide 3-tab modal (`OVERVIEW`, `RULES`, `WHAT THE AGENT SEES` with color-coded subtabs, enriched syntax-highlighted prompt blocks, and `COPY PLAIN TEXT` / `COPY JSON`), and polish `ArenaFlowAnimation.tsx` into a 9-stage (`7.0s`/step) explainer with a `Create → Pool` opening stage, progressive CSS fill bar, 3-layer human-friendly turn protocol stack, physical seat rotation, curved survivor split, and sorted final scoreboard (`AC-3`).

## 5. Recommended MCP Servers (Optional — Opt-In for Live Browser Visual Testing)

Vetted from official vendor publishers (`stdio` transport, Antigravity-compatible, $0 local cost). Neither is auto-enabled; confirm which you want added to `.agents/plugins/mcp-template/mcp_config.json`:

| Server | Source / Publisher | Transport | Why Useful | Env / Auth |
| :--- | :--- | :--- | :--- | :--- |
| **Playwright MCP** (`@playwright/mcp`) | Microsoft (`github.com/microsoft/playwright-mcp`) | `Stdio` (`npx -y @playwright/mcp`) | Structured accessibility-tree navigation, automated UI interaction checks, and visual screenshot verification of the rendered Matrix-bit SPA. | None |
| **Chrome DevTools MCP** (`chrome-devtools-mcp`) | Google Chrome (`github.com/ChromeDevTools/chrome-devtools-mcp`) | `Stdio` (`npx -y chrome-devtools-mcp@latest`) | Live Chrome DOM/CSS inspection, console/network request auditing, responsive viewport checks, and Core Web Vitals diagnostics. | None |
