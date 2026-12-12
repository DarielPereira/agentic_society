# Plan 015: v0.4 Tournament Logs, Fog-of-War POV Replay, Interactive SVG Belief Graph & Static Bundle Serving

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

Spec 015 completes the v0.4 Web Arena with **zero new PyPI or npm dependencies**:

1. **Zero-Dependency Interactive Matrix SVG Belief Graph (`BeliefGraphViewer.tsx`)**
   - *Why*: With 6 participants per tournament, a radial 1-center + 5-satellite geometric SVG layout (`viewBox="0 0 460 320"`) renders razor-sharp Matrix-bit trust edges, verified net-flow badges, amber Doubler suspicion halos, and keyboard/pointer-selectable opponent nodes cleanly in ~280 lines of pure React SVG—zero layout jitter, 100% deterministic in `jsdom` Vitest tests, and 0 kB added bundle weight.
   - *Heavier alternative rejected*: D3-force / Cytoscape / React Flow — unnecessary bundle bloat, non-deterministic force simulation layouts that jump between encounters, and fragile DOM mocking in unit tests for a fixed 6-node graph.

2. **Server-Enforced Fog of War + Clean Client POV Controller (`TournamentsTab.tsx`)**
   - *Why*: The frontend never attempts to redact omniscient payloads; it calls `GET /api/tournaments/{id}/pov/{agent_id}` for every participant POV and `GET /api/tournaments/{id}/omniscient` exclusively when a developer selects `[OMNISCIENT]`. Locked registered participants (`pov_accessible === false`) short-circuit cleanly to a `[CLASSIFIED // REGISTERED AGENT POV]` state without issuing failing `403` calls (and still gracefully handle `403` if a direct `?pov=` deep link targets a private agent).
   - *Smart Default POV*: Pure helper `pickDefaultPov(participants, requestedPov, currentUser)` resolves URL `?pov=` (`omniscient` for devs, or matching participant ID) -> logged-in user's own participating agent -> highest-ranked unlocked participant -> first participant.

3. **FastAPI Optional Static Bundle Serving (`arena/config.py`, `arena/app.py`)**
   - *Why*: Uses FastAPI/Starlette's built-in `StaticFiles` and `FileResponse` (zero extra deps) gated on `web_dist_dir/index.html` existing (default `<base_dir>/web/dist`, configurable via `ARENA_WEB_DIST_DIR`). Mounts `/assets` for hashed Vite bundles and registers a catch-all GET route that explicitly raises `404` for `/api` or `/api/...` paths and serves real files inside `web_dist_dir` (guarded against path traversal via `.resolve().is_relative_to(...)`) or falls back to `index.html` for SPA deep links (`?tab=...`).
   - *Simpler alternative evaluated*: Always requiring Nginx/Caddy in front of Uvicorn — adds deployment friction for local demos and single-container hosting.

### Module Boundaries

- **Backend (`backend/src/agentic_society/arena/`)**:
  - `config.py`: Add `web_dist_dir: Path | None = None` (`ARENA_WEB_DIST_DIR`, defaulting to `(resolved_base / "web" / "dist").resolve()`).
  - `app.py`: Add `_mount_web_spa(app, web_dist_dir)` mounting `/assets` and safe SPA fallback route after all `/api/*` routes.
  - `.env.example`: Document optional `ARENA_WEB_DIST_DIR`.
- **Frontend (`web/src/`)**:
  - `api/types.ts` & `api/client.ts`: Add strict TypeScript DTOs matching `AgentBeliefGraph`, `VerifiedCounterpartyStats`, `OpponentBelief`, `AttributedClaim`, `BeliefSnapshotRecord`, `ReplayStep`, `ReplayEncounter`, `TournamentPovReplay`, `OmniscientEncounter`, `TournamentOmniscientReplay`, plus `arenaApi.getTournamentPov(tid, agentId)` and `arenaApi.getTournamentOmniscient(tid)`.
  - `components/BeliefGraphViewer.tsx`: Pure interactive Matrix SVG radial Belief Graph + Counterparty Inspector + Strategic Plan + Attributed Claims & Rumors cards.
  - `components/TournamentsTab.tsx`: Replaces `TournamentsPreviewTab.tsx` — left scrollable feed with status filters (`ALL`, `COMPLETED`, `RUNNING`), right standings table (with idle decay & post-match Doubler reveal), 6-agent POV switcher + dev `[OMNISCIENT]` chip, chronological encounter scrubber + Prev/Next controls, Fog-of-War step timeline, and side-by-side (`xl:`) `BeliefGraphViewer` (with 6-agent graph selector in Omniscient mode).
  - `App.tsx`: Swap `TournamentsPreviewTab` -> `TournamentsTab`, wire `urlState.povId` <-> `onSelectPov`, and verify cross-tab deep-link jumps (`AgentsTab` history -> `TOURNAMENTS` + POV; `TournamentsTab` standings -> `AGENTS`).

## 2. Affected Files

- `backend/`:
  - Modify: `backend/src/agentic_society/arena/config.py`, `backend/src/agentic_society/arena/app.py`, `.env.example`
  - Modify/Add tests: `backend/tests/test_arena_api_tournaments.py` (add static SPA serving, traversal guard, `/api/*` 404 preservation, and missing `web/dist` boot tests)
- `web/`:
  - Modify: `web/src/api/types.ts`, `web/src/api/client.ts`, `web/src/App.tsx`, `web/tests/App.test.tsx`, `web/tests/apiClient.test.ts`
  - Create: `web/src/components/BeliefGraphViewer.tsx`, `web/src/components/TournamentsTab.tsx`, `web/tests/BeliefGraphViewer.test.tsx`, `web/tests/TournamentsTab.test.tsx`
  - Remove superseded preview shell: `web/src/components/TournamentsPreviewTab.tsx`

## 3. TDD Test Strategy

- **Backend (`pytest`)**:
  - Temporary `tmp_path / "dist"` containing `index.html`, `assets/app.js`, and `favicon.svg`:
    - `GET /` returns `200` with `index.html`.
    - `GET /assets/app.js` returns `200` with JS content.
    - `GET /some/spa/route` falls back to `200` `index.html`.
    - `GET /api/nonexistent` still returns JSON `404` (never HTML!).
    - `GET /../../etc/passwd` traversal attempt cannot escape `web_dist_dir`.
  - Non-existent `web_dist_dir`: `create_app()` boots cleanly and `/api/health` returns `200`.
- **Frontend (`Vitest` + `jsdom` + `@testing-library/react`)**:
  - `tests/apiClient.test.ts`: Tests `getTournamentPov` and `getTournamentOmniscient` paths & `credentials: "include"`.
  - `tests/BeliefGraphViewer.test.tsx`: Verifies radial focal + 5 counterparty nodes, trust edge color/styling, amber Doubler suspicion halo, clicking an opponent node to inspect Layer-1 verified stats & Layer-2 notes, Strategic Plan, Attributed Claims stance badges, and graceful empty snapshot state.
  - `tests/TournamentsTab.test.tsx`: Verifies status filters (`ALL`, `COMPLETED`, `RUNNING`), standings table with decay & post-match Doubler reveal, smart default POV selection, clicking a locked registered chip shows `[CLASSIFIED]` without leaking thoughts, clicking an unlocked POV renders encounter scrubber + Prev/Next + own `PRIVATE THOUGHT` + `[BANK]` succeeded/rejected/no-transfer badges + synchronized `BeliefGraphViewer`, developer `[OMNISCIENT]` mode with dual-speaker thoughts & 6-agent belief graph selector, and `FAILED` / empty tournament states.
  - `tests/App.test.tsx`: End-to-end SPA test verifying Agent Tournament History jump -> `TOURNAMENTS` tab with `?match=&pov=` synced and POV replay loaded, plus Standings agent click -> `AGENTS` tab.

## 4. Atomic Task Breakdown

- [x] **T1 (Backend Static SPA Serving)**: Add `web_dist_dir` (`ARENA_WEB_DIST_DIR`) to `arena/config.py`, document in `.env.example`, implement safe SPA static serving + `/api/*` 404 preservation in `arena/app.py`, and add TDD integration tests (`AC-6`, `AC-7`).
- [ ] **T2 (Replay Types & API Client)**: Add strict TypeScript replay & belief-graph DTOs to `web/src/api/types.ts` and `getTournamentPov` / `getTournamentOmniscient` methods to `web/src/api/client.ts` with TDD unit tests (`AC-2`, `AC-3`, `AC-4`).
- [ ] **T3 (Interactive Matrix SVG Belief Graph Viewer)**: Implement `web/src/components/BeliefGraphViewer.tsx` (radial SVG, trust edges, verified cashflow labels, Doubler suspicion halo, clickable Counterparty Inspector, Strategic Plan, Attributed Claims cards) with TDD tests (`AC-4`).
- [ ] **T4 (Full TournamentsTab POV & Omniscient Replay Explorer)**: Implement `web/src/components/TournamentsTab.tsx` (filtered feed, standings with decay/role reveal, 6-agent POV chips + `[LOCKED]` + dev `[OMNISCIENT]`, encounter scrubber + Prev/Next, Fog-of-War step timeline, side-by-side synchronized `BeliefGraphViewer`) with TDD tests (`AC-1`, `AC-2`, `AC-3`, `AC-4`).
- [ ] **T5 (App Integration, Cross-Tab Deep Links & Full CI Parity)**: Replace `TournamentsPreviewTab` with `TournamentsTab` in `web/src/App.tsx`, remove superseded `TournamentsPreviewTab.tsx`, verify cross-tab `?tab=&match=&pov=` restoration in `web/tests/App.test.tsx`, and run full `backend/` + `web/` CI checks (`AC-5`, `AC-7`).

## 5. Recommended MCP Servers

None needed — official Microsoft Playwright MCP (`@playwright/mcp`) was already approved and added to `.agents/plugins/mcp-template/mcp_config.json` in Spec 014 for optional live browser visual testing.
