# Plan 016: Provider-Agnostic LLM Interface & Prompt Caching

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### HTTP Transport for `OpenAICompatibleLLMClient`
- **Chosen**: Promote `httpx>=0.28` (already present in `backend/pyproject.toml` dev dependencies and `uv.lock`) to runtime `dependencies` and implement `OpenAICompatibleLLMClient` directly over `POST {base_url}/chat/completions`.
- **Alternatives considered**:
  - *Official `openai` Python SDK*: Adds a large wrapper tree for a single REST endpoint and couples error handling to SDK internals.
  - *Stdlib `urllib.request`*: Lacks persistent HTTP connection pooling across 240 sequential calls/tournament, ergonomic timeout control, and clean transport mocking.
- **Justification**: `httpx` adds **zero new packages to `uv.lock`**, provides HTTP keep-alive connection pooling, clean timeout/transport exception types, and `httpx.MockTransport` for 100% deterministic offline TDD tests.

### Unified Configuration & Factory (`LLMProvider`, `LLMConfig`, `resolve_llm_config`, `create_llm_client`)
- `LLMProvider` (`StrEnum`): `"gemini"` | `"openai_compatible"`.
- `LLMConfig` (frozen Pydantic model): `provider`, `model`, `api_key`, `base_url`, `prompt_cache_key`, `timeout_sec` (default `60.0`).
- `resolve_llm_config(...)` enforces strict precedence (`CLI > OS env > .env > defaults`) with seamless backwards compatibility:
  - When `LLM_PROVIDER` is omitted or `"gemini"`, `LLM_MODEL` falls back to `GEMINI_MODEL` → `DEFAULT_GEMINI_MODEL`, and `LLM_API_KEY` falls back to `GEMINI_API_KEY`.
  - When `LLM_PROVIDER="openai_compatible"`, `LLM_BASE_URL` and `LLM_MODEL` are required; `LLM_API_KEY` is required for remote hosts and optional for loopback URLs (`localhost`, `127.0.0.1`, `[::1]`) so local Ollama/vLLM servers work without fake keys.
- `create_llm_client(llm_config, *, mock=False)` becomes the single entry point used by both `cli.py` and `arena/runner.py`.
- `TournamentConfig` adds `llm_provider: LLMProvider = LLMProvider.GEMINI` while keeping `gemini_model` as the model field (or synced alias) so existing callers and tests remain backwards-compatible.

### OpenAI-Compatible Adapter & Parity with `GeminiLLMClient`
- `LLMAPIError(RuntimeError)` carries `status_code`, `body`, and `provider`, integrating directly with `_is_retryable_error` (retries transient `429`/`5xx` and `httpx.TimeoutException`/`httpx.TransportError`; fails fast on `400`/`401`/`403`/`404` and hard billing/spending-cap `429` via `is_spending_cap_error`).
- Translates `_TAKE_TURN_TOOL`, `_SPEAK_TOOL`, and `_UPDATE_BELIEFS_TOOL` to standard OpenAI tool schemas (`{"type": "function", "function": {...}}`) with forced `tool_choice: {"type": "function", "function": {"name": "..."}}`.
- On rejected `take_turn` transfers, appends the assistant `tool_calls` message (preserving exact provider-returned `tool_call["id"]`, important for strict providers like Mistral) + `role: "tool"` rejection JSON and issues a follow-up forced `speak` call.
- Normalizes tool arguments (JSON string, malformed JSON, or dict) through the same Pydantic validators and graceful `fallback_reason` paths as `GeminiLLMClient`.
- Opt-in `prompt_cache_key`: included in the JSON request body **only** when configured (supports literal key or `"auto"` mode scoped deterministically per provider/model/prefix), omitted by default so strict gateways never return HTTP `400`.

### Static-First Prompt Prefix Ordering (`prompts.py`)
- **Interaction prompts (`build_interaction_prompt`)**:
  - `system_instruction`: (1) `goal.md` → (2) Tournament-Static rules (`Tournament Rules:` roster, transfer fee, idle decay, loser elimination) → (3) `_ANTI_INJECTION_DIRECTIVE` → (4) Agent-Static identity (`Active Speaker`) → (5) Agent-Static `Private Role` briefing.
  - `user_content`: (1) Agent-Static `## Your Strategy` (`<user_strategy>`) → (2) `## Current Encounter Context` (or `## Current Turn Context`: counterparty, round/encounter/step progress, conditional `FINAL STEP`) → (3) `## Live Bank Status & Transfer Report` → (4) `## Your Strategic Memory` → (5) `## Current Encounter Transcript`.
- **Reflection prompts (`build_belief_reflection_prompt` & `build_reflection_prompt`)**:
  - `system_instruction`: (1) Static reflection directive (counterparty-agnostic wording so it stays identical across all reflections) + static `Tournament Roster IDs` → (2) Agent-Static `Agent: <label>` → (3) Agent-Static `Private Role` briefing.
  - `user_content`: (1) `## Your Strategy` → (2) `## Encounter Context` / `## Turn Context` (counterparty, round/encounter) → (3) `## Current Belief Graph` / `## Previous Memory` → (4) `## Current Live Bank Status & Transfer Report` → (5) `## Completed Encounter Transcript`.
- **Why implicit caching over explicit `CachedContent` APIs**: Static-First ordering produces ~1,530 shared tournament-static tokens and ~1,900–2,000 agent-static tokens, crossing the 1,024-token implicit prefix caching threshold on OpenAI, DeepSeek, Mistral, Fireworks, DeepInfra, and vLLM at `$0` overhead and zero cache-lifecycle complexity.

### Token & Cache-Hit Usage Observability
- `TokenUsage` Pydantic model (`input_tokens`, `cached_input_tokens`, `output_tokens`, `calls`, plus `total_tokens` and `cache_hit_rate` properties and `combine` / `+`).
- Optional `usage: TokenUsage | None = None` on `InteractionStepResult`, `MemoryReflectionResult`, and `BeliefReflectionResult`.
- Usage extractors parse OpenAI (`prompt_tokens`, `completion_tokens`, `prompt_tokens_details.cached_tokens`), DeepSeek (`prompt_cache_hit_tokens`), and Gemini (`total_input_tokens`/`prompt_token_count`, `total_output_tokens`/`candidates_token_count`, `total_cached_tokens`/`cached_content_token_count`), summing both calls on rejected-transfer follow-ups.
- `run_tournament` aggregates `TokenUsage` into `TournamentResult.token_usage`, `MatchSummaryAuditEvent.token_usage`, and passes it to `TournamentObserver.on_tournament_complete` (optional kwarg defaulting to `None` for backwards compatibility) so `RichTournamentObserver` prints a compact token/cache summary line.

## 2. Affected Files

- `backend/`:
  - `backend/pyproject.toml` — promote `httpx>=0.28` to runtime `dependencies`.
  - `backend/src/agentic_society/models.py` — add `LLMProvider`, `LLMConfig`, `TokenUsage`, optional `token_usage` on `MatchSummaryAuditEvent`, and `llm_provider` on `TournamentConfig`.
  - `backend/src/agentic_society/prompts.py` — Static-First prefix reordering in `build_interaction_prompt`, `build_reflection_prompt`, and `build_belief_reflection_prompt`.
  - `backend/src/agentic_society/llm.py` — add `LLMAPIError`, `resolve_llm_config`, `create_llm_client`, `OpenAICompatibleLLMClient`, `usage` field on step/reflection results, usage extraction for both OpenAI-compatible and Gemini clients, and update `MockLLMClient.reflect_belief_graph` counterparty extraction.
  - `backend/src/agentic_society/engine.py` — aggregate `TokenUsage` across `run_tournament`, store on `TournamentResult` and `MatchSummaryAuditEvent`, pass optionally to `on_tournament_complete`.
  - `backend/src/agentic_society/ui.py` — show `llm_provider` + model in startup banner and render token/cache-hit summary line when usage is present.
  - `backend/src/agentic_society/cli.py` — add `--provider`, `--model`, `--base-url` flags, resolve unified `LLMConfig` (`LLM_*` > `GEMINI_*`), instantiate via `create_llm_client`, and format `LLMAPIError` cleanly.
  - `backend/src/agentic_society/arena/config.py` — resolve unified `LLMConfig` fields on `ArenaConfig` with `GEMINI_*` backwards compatibility.
  - `backend/src/agentic_society/arena/runner.py` — use `create_llm_client`, record `llm_provider`/`llm_model` in `config_json` snapshot.
  - `backend/src/agentic_society/arena/models.py` & `backend/src/agentic_society/arena/service.py` — expose `llm_provider`/`llm_model` on `ArenaInfoResponse`, update `get_agent_prompt_preview` placeholder substitutions for the new Static-First layout.
  - `backend/tests/test_models.py`, `test_prompts.py`, `test_llm.py`, `test_engine.py`, `test_ui.py`, `test_cli.py`, `test_arena_config_icons.py`, `test_arena_runner.py`, `test_arena_api.py`.
- `web/`:
  - `web/src/api/types.ts` — add optional `llm_provider?: string` and `llm_model?: string` to `ArenaInfoResponse`.
- Root:
  - `.env.example` — document `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_PROMPT_CACHE_KEY`, `LLM_TIMEOUT_SEC` with concise provider examples.

## 3. TDD Test Strategy

All tests run 100% offline with zero network/API calls:
- `backend/tests/test_models.py`: `TokenUsage` arithmetic/clamping/cache-hit-rate edge cases (`0` input tokens), `LLMConfig` validation (unknown provider, missing base_url/model, localhost vs remote API key rules), `MatchSummaryAuditEvent` round-trip with and without `token_usage`.
- `backend/tests/test_prompts.py`:
  - **Prefix-stability tests**: verify identical shared `system_instruction` tournament prefix across different agents, counterparties, rounds, encounters, and steps; verify identical per-agent `system_instruction` + `<user_strategy>` prefix across encounters/steps; verify same for `build_belief_reflection_prompt` and `build_reflection_prompt`.
  - **Fog-of-War regression tests**: verify zero leaks of opponent thoughts, rejected transfers, hidden Doubler role/bonuses, and byte-identical Regular briefings under `uncertain_doubler`.
- `backend/tests/test_llm.py`:
  - Mock `OpenAICompatibleLLMClient` via `httpx.MockTransport`: test `take_turn` (no transfer, succeeded transfer, rejected transfer → `role: "tool"` + forced `speak` preserving exact `tool_call_id`), `update_beliefs`, `reflect_memory`, malformed JSON / missing tool call fallbacks, transient `429`/`503`/timeout retry, fail-fast `401`/`400`/spending-cap `429`, localhost omitted `Authorization` header, optional `prompt_cache_key` sent only when configured, and OpenAI + DeepSeek + Gemini token/cached-token extraction.
  - Test `resolve_llm_config` precedence (`LLM_*` over `GEMINI_*`) and `create_llm_client` factory (`gemini`, `openai_compatible`, `mock`).
- `backend/tests/test_engine.py` & `test_ui.py`: verify `TournamentResult.token_usage` aggregation across steps + reflections, `MatchSummaryAuditEvent.token_usage` in `match_audit.jsonl`, and Rich CLI banner + token/cache summary line rendering.
- `backend/tests/test_cli.py`: verify `--provider`, `--model`, `--base-url`, `LLM_*` vs `GEMINI_*` env precedence, and clean `LLMAPIError` exit handling.
- `backend/tests/test_arena_config_icons.py`, `test_arena_runner.py`, `test_arena_api.py`: verify `ArenaConfig` unified LLM resolution, `execute_arena_tournament` using `create_llm_client` + spending-cap auto-pause on `LLMAPIError`, `/api/arena/info` returning `llm_provider`/`llm_model`, and `/api/arena/prompt-preview` rendering valid placeholders with the new Static-First order.

## 4. Atomic Task Breakdown

- [x] **T1**: Add `LLMProvider`, `LLMConfig`, `TokenUsage` models, `MatchSummaryAuditEvent.token_usage`, `TournamentConfig.llm_provider`, and promote `httpx>=0.28` to runtime dependencies (`models.py`, `pyproject.toml`, `test_models.py`).
- [x] **T2**: Reorder prompts to Static-First prefix layout (`prompts.py`), update `MockLLMClient` counterparty matching (`llm.py`) and `/api/arena/prompt-preview` placeholders (`arena/service.py`), and add prefix-stability + Fog-of-War tests (`test_prompts.py`, `test_arena_api.py`).
- [ ] **T3**: Implement `LLMAPIError`, `resolve_llm_config`, `create_llm_client`, `OpenAICompatibleLLMClient`, and token/cache-hit extraction on both `OpenAICompatibleLLMClient` and `GeminiLLMClient` (`llm.py`, `test_llm.py`).
- [ ] **T4**: Aggregate `TokenUsage` in `run_tournament` (`engine.py`) and render provider/model + token/cache-hit summary in `RichTournamentObserver` (`ui.py`, `test_engine.py`, `test_ui.py`).
- [ ] **T5**: Wire unified provider config, CLI flags (`--provider`, `--model`, `--base-url`), `create_llm_client`, and clean `LLMAPIError` handling into `cli.py` (`cli.py`, `test_cli.py`).
- [ ] **T6**: Wire unified provider config and `create_llm_client` into Arena (`arena/config.py`, `arena/runner.py`, `arena/models.py`, `arena/service.py`), sync `web/src/api/types.ts`, update `.env.example`, and add tests (`test_arena_config_icons.py`, `test_arena_runner.py`, `test_arena_api.py`).

## 5. Recommended MCP Servers (Optional)

None needed — this feature is pure local Python/HTTP backend work plus a 2-line TypeScript type sync, fully testable offline via `httpx.MockTransport` and `pytest`.
