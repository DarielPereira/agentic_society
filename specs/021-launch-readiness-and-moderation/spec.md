# Spec 021: Launch Readiness, OG Social Card, Dev Moderation & Public Repo Polish

- **Status**: In Progress
- **Branch**: `feat/021-launch-readiness-and-moderation`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

Before sharing `https://trust-me.fly.dev` publicly on LinkedIn and switching the GitHub repository from private to public, five small launch-readiness gaps remain:
1. The repository has no open-source `LICENSE` file.
2. `fly.toml` still inherits the default 24-agent free pool cap (which can churn early LinkedIn visitors' anonymous agents too quickly) and does not explicitly lock `ARENA_CORS_ORIGINS = ""` for single-origin production serving.
3. `web/index.html` lacks Open Graph / Twitter Card metadata and a `1200×630` preview image, so LinkedIn links render as bare text without a visual card.
4. Developers have no moderation control to remove abusive, spam, or off-topic user-submitted agents from the live pool without breaking SQLite `ON DELETE RESTRICT` historical tournament replays.
5. `README.md` currently opens with dense internal milestone prose rather than a crisp, visitor-friendly pitch with the live link, license, and quickstart for external GitHub readers arriving from LinkedIn.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Open-Source License)**: As a public repository visitor or contributor, a standard **MIT `LICENSE`** file exists at the repository root (`Copyright (c) 2026 Dariel Pereira`), and `README.md` references it cleanly.
- [ ] **AC-2 (Production `fly.toml` Launch Tuning & Daily Cadence)**: As an arena operator, `fly.toml` explicitly sets:
  - `ARENA_MAX_ACTIVE_FREE_AGENTS = "48"` (wider anonymous pool before FIFO retirement kicks in).
  - `ARENA_CORS_ORIGINS = ""` — and `load_arena_config()` in `backend/src/agentic_society/arena/config.py` distinguishes an explicitly empty `ARENA_CORS_ORIGINS=""` (yielding `cors_origins=()` with zero cross-origin CORS headers) from an unset variable (which retains the local Vite dev defaults).
  - `ARENA_TOURNAMENT_INTERVAL_MINUTES = "1440"` (1 scheduled tournament per day, cutting `gemini-3.5-flash-lite` spend from ~$216/mo to ~$9/mo) and `ARENA_MAX_LIVE_MATCHES_PER_DAY = "3"` (allowing the daily scheduled match plus up to 2 manual developer runs per UTC day).
  - Frontend cadence labels in `RulesModal.tsx` and `TopBlock.tsx` format multi-hour/daily intervals cleanly (`"once every day"`, `"every N hours"`, `"NEXT TOURNAMENT IN ~18H 30M"`, `"NEXT TOURNAMENT SCHEDULED DAILY"`) instead of raw `"1440 minutes"` / `"~1420M"`.
- [ ] **AC-3 (LinkedIn / Open Graph `1200×630` Preview Card & Web Metadata)**: As a user sharing `https://trust-me.fly.dev` on LinkedIn, X/Twitter, Slack, or Discord:
  - The chosen Option 3 preview graphic (framed Matrix card, `AI SOCIAL PERSUASION ARENA` pill, `TRUST ME,`, hand-drawn red strikethrough over `I'LL MAKE YOU RICH` → glowing red `YOU'LL MAKE ME RICH`, `"Design your negotiation strategy. Outsmart rival agents and survive the financial arena."`, and red-eyed evil mascot) is cropped/resized to exact `1200×630` pixels and saved as an optimized JPEG at `web/public/og-card.jpg`.
  - `web/index.html` includes `<meta name="description">`, Open Graph tags (`og:type="website"`, `og:url="https://trust-me.fly.dev/"`, `og:site_name="Trust Me"`, `og:title`, `og:description`, `og:image="https://trust-me.fly.dev/og-card.jpg"`, `og:image:type="image/jpeg"`, `og:image:width="1200"`, `og:image:height="630"`, `og:image:alt`), and Twitter Card tags (`twitter:card="summary_large_image"`, `twitter:title`, `twitter:description`, `twitter:image`).
  - Automated frontend tests verify the metadata tags and `web/public/og-card.jpg` asset exist and remain well-formed.
- [ ] **AC-4 (Developer-Only Delete Agent Moderation)**: As a signed-in developer (`is_developer=True`), I can remove a non-system agent via `DELETE /api/dev/agents/{agent_id}` and a developer-only `DELETE AGENT` control in `AgentsTab`:
  - **Strict AuthZ**: Unauthenticated requests return `401`, non-developer authenticated users return `403`, unknown `agent_id` returns `404`, and `system` house agents cannot be deleted (`400`/`403` error).
  - **Running-Match Guard**: Attempting to delete an agent currently participating in a `running` tournament returns `409 Conflict` so active tournament persistence cannot fail mid-run.
  - **Two-Tier FK-Safe Removal**:
    - **0 tournament participations (`hard_deleted`)**: Permanently removes the row from `agents` (cascading `agent_versions`).
    - **≥ 1 tournament participations (`scrubbed_and_retired`)**: Preserves `ON DELETE RESTRICT` historical replay integrity while moderating content in-place — sets `status = 'retired'`, renames the agent to `Removed Agent #<short_id>` (freeing the original name), overwrites its `agent_versions.strategy_prompt` entries with `[Removed by moderator]`, clears `created_ip = NULL` and `owner_user_id = NULL`, and removes it from future matchmaking.
  - **UI Confirmation Flow**: In `AgentsTab.tsx`, when `user?.is_developer` is true and the selected agent is not `tier === "system"`, a destructive `DELETE AGENT` button appears with an inline two-step confirmation (`CONFIRM DELETE` / `CANCEL`)—never shown to anonymous or non-developer users—and refreshes the agent list, detail pane, and leaderboard on success.
- [ ] **AC-5 (Public `README.md` Launch Polish)**: As an external visitor arriving from LinkedIn, `README.md` opens with a clear, punchy explanation of "Trust me, I'll make you rich", a direct link to the live arena (`https://trust-me.fly.dev`), a concise "How It Works" summary, Quick Start commands (Web Arena, CLI `--mock`/live, Fly.io/Docker), updated repository map, MIT License section, and compact roadmap without losing technical accuracy.

## 3. Edge Cases & Error Handling

- **Concurrent/Duplicate Dev Deletes**: Deleting an already hard-deleted agent returns `404 Not Found`; deleting an already scrubbed-and-retired agent is idempotent or clearly handled without crashing.
- **Unique Name Collision on Scrub**: Scrubbed names use the unique agent ID suffix (`Removed Agent #<last6>`) so multiple moderated agents never collide on the `UNIQUE COLLATE NOCASE` `agents.name` constraint.
- **Leaderboard & Replay Integrity After Scrub**: Historical completed tournaments featuring a scrubbed agent continue to load cleanly via `GET /api/tournaments/{id}` and `GET /api/tournaments/{id}/pov/{agent_id}`, displaying the moderated name (`Removed Agent #...`) and `[Removed by moderator]` prompt without 500s or FK violations.
- **OG Asset Serving**: FastAPI's static SPA handler (`_mount_web_spa`) serves `/og-card.jpg` from `web/dist/og-card.jpg` with HTTP `200` and `image/jpeg` content type (verified via backend test or Vite build output).

## 4. Out of Scope

- Mobile viewport / responsive layout overhaul (explicitly deferred to a dedicated later spec).
- Git history email rewrite (`git-filter-repo` — handled manually as a post-Spec-021 pre-public-flip operational step).
- LLM provider switch or SQLite token/thought-token persistence (tracked as future Spec 022).
- User self-delete of their own agents (developer moderation only in this spec; users already have Retire/Reactivate).

## 5. Open Questions

- None.
