# Spec 016: Provider-Agnostic LLM Interface & Prompt Caching

- **Status**: In Progress
- **Branch**: `feat/016-provider-agnostic-llm-and-caching`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

The simulation engine (`engine.py`) already abstracts model calls behind an `LLMClient` protocol, but both the CLI (`cli.py`) and the Web Arena runner (`arena/runner.py`) are currently wired exclusively to `GeminiLLMClient` (`google-genai` Interactions API). This prevents running or benchmarking tournaments against lower-cost or free-tier OpenAI-compatible providers (such as Mistral AI, Fireworks, DeepInfra, DeepSeek, OpenAI, OpenRouter, Groq, or self-hosted vLLM/Ollama) without code rewrites.

At the same time, the current prompt layout in `prompts.py` places step- and encounter-dynamic fields (`Counterparty`, `Round/Encounter/Step`, `FINAL STEP`, `Live Bank Status`, `Belief Graph`/`Memory`) *above* tournament-static rules (`Roster`, `Transfer Fee`, `Idle Decay`, `Loser Elimination`, security rules) and agent-static sections (private role briefing, `<user_strategy>`). This breaks implicit prefix caching on modern LLM providers on roughly token ~150 instead of reusing ~1,500–2,000 static tokens across steps, and the engine currently neither records nor reports token or cache-hit metrics.

This spec introduces:
1. A clean, provider-agnostic LLM configuration and client factory supporting `gemini`, `openai_compatible`, and `mock`.
2. A standards-compliant `OpenAICompatibleLLMClient` (OpenAI `/v1/chat/completions` with forced tool calling and full parity with `GeminiLLMClient`).
3. **Static-First prefix prompt ordering** across interaction and reflection prompts so implicit prefix caching triggers automatically across providers, paired with **token and cache-hit observability** so real cost and caching efficiency can be measured directly.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Unified Provider Configuration & Backwards Compatibility)**: As a developer or arena operator, I can configure the LLM backend via unified environment variables (`LLM_PROVIDER=gemini|openai_compatible`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`, and optional `LLM_PROMPT_CACHE_KEY` / `LLM_TIMEOUT_SEC`) and CLI flags (`--provider`, `--model`, `--base-url`) with strict `CLI > OS env > .env > defaults` precedence. Existing `GEMINI_API_KEY` and `GEMINI_MODEL` configurations continue to work unchanged when `LLM_PROVIDER` is omitted or set to `gemini`, and unified `LLM_*` variables take precedence when both are present.
- [ ] **AC-2 (Provider-Agnostic Client Factory)**: As a maintainer, both the CLI (`cli.py`) and Web Arena runner (`arena/runner.py`) obtain their `LLMClient` through a single shared factory function (`create_llm_client`) rather than instantiating `GeminiLLMClient` directly. Switching providers requires only config changes and zero changes to `engine.py`, `bank.py`, `beliefs.py`, or tournament mechanics.
- [ ] **AC-3 (OpenAI-Compatible Adapter with Forced Tool Calling)**: As a user running `LLM_PROVIDER=openai_compatible`, the engine executes full tournaments (`take_turn`, conditional post-rejection `speak`, `update_beliefs`, and Markdown `reflect_memory`) over standard `/v1/chat/completions` endpoints using forced function calling (`tools` + `tool_choice`). Tool arguments are validated through the same Pydantic schemas as `GeminiLLMClient`, and protocol glitches (missing/malformed tool calls, invalid fields, blank reflection) degrade gracefully with `fallback_reason` (never crashing the tournament).
- [ ] **AC-4 (Retries, Timeouts & Spending-Cap Fail-Fast Parity)**: As an arena operator, `OpenAICompatibleLLMClient` retries transient HTTP `429` / `5xx` and network/timeout errors with exponential backoff and jitter, while failing fast (zero retries) on non-transient client/auth errors (`400`, `401`, `403`, `404`) and hard billing/spending-cap `429` errors. Both CLI error reporting and the Arena scheduler's spending-cap auto-pause (`is_spending_cap_error`) handle `OpenAICompatibleLLMClient` errors cleanly.
- [ ] **AC-5 (Static-First Prompt Prefix Ordering)**: As a cost-conscious operator, all prompt builders (`build_interaction_prompt`, `build_reflection_prompt`, `build_belief_reflection_prompt`) order sections strictly from most-static to most-dynamic so providers with implicit prefix caching reuse maximum shared prefixes:
  - **Interaction prompts**: `system_instruction` places Tournament-Static content first (`config/goal.md`, static tournament rules: roster, transfer fee, idle decay, loser elimination, and security/tool directives), followed by Agent-Static content (`Active Speaker` identity and confidential `Private Role` briefing). `user_content` places Agent-Static `## Your Strategy` (`<user_strategy>`) first, followed by Encounter/Step-Dynamic sections (`## Current Turn/Encounter Context` with counterparty, round/encounter/step progress, and `FINAL STEP` notice; `## Live Bank Status & Transfer Report`; `## Your Strategic Memory`; and `## Current Encounter Transcript`).
  - **Reflection prompts (Belief Graph & Markdown)**: `system_instruction` places static reflection instructions and tournament roster first, followed by Agent-Static identity and confidential role briefing. `user_content` places `## Your Strategy` first, followed by Encounter-Dynamic context (counterparty, round/encounter header, current belief graph/previous memory, live bank report, and completed encounter transcript).
  - **Strict Fog of War preserved**: All existing Fog-of-War guarantees (no opponent `private_thought`, no opponent rejected transfer attempts, no hidden Doubler role/bonus leaks, identical Regular-role text under `uncertain_doubler`) remain 100% verified by automated tests.
- [ ] **AC-6 (Optional Cache Routing Hint)**: As an operator using providers that support cache routing hints (such as OpenAI's `prompt_cache_key`), I can opt in via configuration (`LLM_PROMPT_CACHE_KEY` or auto-scoped key mode) to attach `prompt_cache_key` to chat completion requests. By default (when unset), no non-standard extra fields are sent so strict OpenAI-compatible gateways (e.g., Mistral, vLLM, Fireworks, DeepInfra) never reject requests with HTTP `400`.
- [ ] **AC-7 (Token & Cache-Hit Usage Observability)**: As a developer benchmarking providers and caching effectiveness, every live LLM call extracts provider-reported token usage when present (`input_tokens`, `cached_input_tokens`, `output_tokens` — supporting OpenAI `prompt_tokens_details.cached_tokens`, DeepSeek `prompt_cache_hit_tokens`, and Gemini `cached_content_token_count` / `total_cached_tokens`). Totals and overall cache-hit percentage are aggregated across the tournament and surfaced in `TournamentResult`, the `match_summary` record in `state/match_audit.jsonl`, and the Rich CLI end-of-match summary (gracefully showing zero/unavailable when a provider or mock omits usage).
- [ ] **AC-8 (Arena Info, Prompt Preview & Docs Alignment)**: As a Web Arena user or operator, `GET /api/arena/info` reports the active standardized `llm_provider` and `llm_model`, `GET /api/arena/prompt-preview` renders the updated Static-First prompt layout verbatim, and `.env.example` documents all `LLM_*` variables cleanly (with example configurations for Gemini, Mistral, OpenAI, and local vLLM/Ollama).

## 3. Edge Cases & Error Handling

- **Invalid or incomplete provider config**:
  - Unknown `LLM_PROVIDER` value fails fast at config load with an actionable error listing valid providers (`gemini`, `openai_compatible`).
  - `LLM_PROVIDER=openai_compatible` without `LLM_BASE_URL` or `LLM_MODEL` fails fast before starting a tournament or server scheduler run.
  - Missing `LLM_API_KEY` fails fast for remote endpoints (`https://...` or non-loopback hosts), while allowing an omitted/blank `LLM_API_KEY` for local loopback URLs (`http://localhost...`, `http://127.0.0.1...`, `http://[::1]...`) so local Ollama/vLLM servers work without fake keys.
  - `--mock` (CLI) and `ARENA_MODE=mock` (Arena) never require `LLM_API_KEY`, `LLM_BASE_URL`, or network access.
- **OpenAI-compatible response quirks**:
  - Tool call `arguments` returned as a JSON string (standard OpenAI format), malformed JSON string, or already-decoded dict are all handled safely without crashing; invalid JSON degrades cleanly via `fallback_reason`.
  - Providers returning `tool_calls: []`, plain assistant text instead of a forced tool call, or multiple tool calls in one response are handled deterministically (selecting the matching tool call or degrading gracefully with `fallback_reason`).
  - Rejected `take_turn` transfers follow up with a second chat-completion request appending the assistant `tool_calls` message and `role: "tool"` rejection payload, then forcing `speak(private_thought, public_message)` — preserving exact single-transfer-per-step bank semantics.
- **Missing or partial usage metadata**:
  - If a provider omits `usage` or omits cached-token breakdown fields, `cached_input_tokens` defaults cleanly to `0` without failing the call or corrupting totals.
- **Prompt ordering & existing consumers**:
  - `MockLLMClient.reflect_belief_graph` and any tests inspecting prompt sections must remain compatible with dynamic counterparty context now residing in `user_content`.
  - Zero-regression on existing `state/bank.json`, `state/beliefs/<id>.json`, and SQLite `arena.db` schemas (no breaking DB migration required).

## 4. Out of Scope

- Native Anthropic Messages API adapter (non-OpenAI-compatible wire protocol).
- Explicit server-side cache lifecycle management (`Gemini CachedContent` create/delete/TTL or Anthropic `cache_control` blocks).
- Non-tool-calling / JSON-mode prompt fallbacks (e.g., for legacy models that lack function calling) — deferred unless real model benchmarks show a need.
- Parallel encounter execution within Berger waves or adaptive/demand-gated Arena scheduling (tracked for a separate future spec).
- Changing game mechanics, default economy parameters, or the frontend Web UI layout (beyond exposing `llm_provider`/`llm_model` in `/api/arena/info`).

## 5. Open Questions

- None.
