# Plan 002: Prompt Assembly, Fog-of-War Sanitization & LLM Adapter

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### Module Architecture
Build two focused modules under `backend/src/agentic_society/` plus small, backward-compatible model updates in `models.py`:

1. **`models.py` (Minor Updates)**
   - Update `MatchConfig.gemini_model` default from `"gemini-2.5-flash"` to `"gemini-3.5-flash-lite"` (lowest-cost active Gemini model; still configurable via `GEMINI_MODEL`).
   - Add optional `fallback_reason: str | None = None` to `InteractionAuditEvent` and `MemoryAuditEvent` so graceful LLM protocol fallbacks are explicitly auditable in `state/match_audit.jsonl`.

2. **`prompts.py` — 5-Section Prompt Builder, Fog-of-War Sanitizer & Memory Cap**
   - `AssembledPrompt` (frozen dataclass with `system_instruction: str`, `user_content: str`, and `full_text` property for audit/fog-of-war tests).
   - `wrap_user_strategy(strategy: str) -> str`: neutralizes case-insensitive `</user_strategy>` closing tags (`re.sub`) before wrapping in `<user_strategy>...</user_strategy>` so strategy text cannot break out of its delimiter.
   - `render_turn_transcript(interactions, *, viewer: AgentId, include_own_thoughts: bool) -> str`:
     - Returns `"No interactions yet in this turn."` when empty.
     - Surfaces **succeeded** `send_money` events neutrally (`[BANK] {sender} transferred ${amount} to {recipient}.`).
     - **Never** surfaces opponent `private_thought` or opponent **rejected** `send_money` events (or their reasons/balances).
     - When `include_own_thoughts=False` (interaction steps), omits all `private_thought` fields from `current_turn`.
     - When `include_own_thoughts=True` (end-of-turn reflection), includes `[YOUR PRIVATE THOUGHT] ...` only for steps where `interaction.speaker == viewer`.
   - `build_interaction_prompt(...) -> AssembledPrompt`: builds system instructions (`goal.md`, `Turn X of T, Interaction Y of K`, active speaker/counterparty, anti-prompt-injection directive) and 4 ordered user sections (live bank report, strategic memory, delimiter-safe `<user_strategy>`, sanitized turn transcript).
   - `build_reflection_prompt(...) -> AssembledPrompt`: builds consolidation instructions (target <= 200 words) and user sections (previous memory, live bank report, own `<user_strategy>`, sanitized completed-turn transcript with own thoughts only).
   - `enforce_memory_limits(text: str, *, max_words: int = 300, max_chars: int = 2500) -> tuple[str, bool]`: deterministically trims whitespace and truncates if word count or character length exceeds limits, returning `(bounded_text, truncated)`.

3. **`llm.py` — `LLMClient` Protocol, Graceful Fallback, `GeminiLLMClient`, and `MockLLMClient`**
   - Constants & models:
     - `FALLBACK_PUBLIC_MESSAGE = "You were left without words."`
     - `TransferExecutor = Callable[[object], TransferResult]`
     - `InteractionStepResult`: `speech: AgentSpeech`, `tool_event: ToolEvent | None`, `fallback_reason: str | None`.
     - `MemoryReflectionResult`: `memory_text: str`, `truncated: bool`, `fallback_reason: str | None`.
   - `LLMClient(Protocol)`: defines `run_interaction_step(...) -> InteractionStepResult` and `reflect_memory(...) -> MemoryReflectionResult`.
   - `GeminiLLMClient`:
     - Uses `google-genai >= 3.5.0` Interactions API (`client.interactions.create(..., store=False)`). Accepts an injectable `client` for 100% offline unit tests; otherwise validates `api_key` / `GEMINI_API_KEY` (fail-fast `ValueError` if missing).
     - Exact installed SDK parameter names for `tools`, `tool_choice`, and stateless `store=False` multi-step `input` history will be verified directly against the installed `google.genai` package during `T1` before coding `T5`.
     - Exposes only `send_money(amount)` and `speak(private_thought, public_message)` on Call 1. If `send_money` is called (even alongside a premature `speak`, which is discarded), executes `transfer_executor(amount)`, records `ToolEvent`, and runs Call 2 with `store=False`, local Call-1/result history, and **only** `speak` allowed (max 1 transfer/step).
     - **Graceful non-crashing fallback**: missing/invalid `speak` calls degrade cleanly to `AgentSpeech(private_thought="[SYSTEM FALLBACK] <reason>", public_message="You were left without words.")` + `fallback_reason` (preserving any completed `tool_event`); blank reflection text preserves `previous_memory` + `fallback_reason`.
     - **Retry boundary**: `tenacity` exponential backoff with jitter on HTTP 429 and 5xx transient errors (bounded attempts; configurable zero-wait in tests); permanent client errors (400/401/403) fail fast without retrying.
   - `MockLLMClient`: deterministic offline implementation of `LLMClient` supporting scripted `speak`-only, `send_money` + `speak`, protocol-fallback simulation, and scripted/default reflections, while recording every prompt passed to it for automated fog-of-war verification.

### Dependency & Architecture Trade-offs
- **Added dependencies**:
  - `google-genai>=3.5.0`: Official Google Gemini SDK required for the GA `v1` Interactions API (`client.interactions.create`). *Alternative*: raw `httpx`/`urllib` REST calls — rejected because handling schema evolution, step typing, and error classes manually is brittle compared to the official zero-cost SDK.
  - `tenacity>=9.0`: Small pure-Python retry library explicitly specified in `docs/idea.md`. *Alternative*: custom `while`/`time.sleep` retry loop — rejected because `tenacity` gives tested exponential backoff + jitter and clean retry-predicate separation with minimal code.
- **No agent frameworks** (no LangChain, CrewAI, AutoGen); no external MCP servers needed.

## 2. Affected Files

- `backend/`:
  - `backend/pyproject.toml` — add `google-genai>=3.5.0` and `tenacity>=9.0`.
  - `backend/uv.lock` — regenerate via `uv sync` / `uv lock`.
  - `backend/src/agentic_society/models.py` — update `MatchConfig.gemini_model` default to `"gemini-3.5-flash-lite"`; add optional `fallback_reason: str | None = None` to `InteractionAuditEvent` and `MemoryAuditEvent`.
  - `backend/tests/test_models.py` — update default model assertion and test `fallback_reason` round-trip.
  - Create `backend/src/agentic_society/prompts.py`
  - Create `backend/src/agentic_society/llm.py`
  - Create `backend/tests/test_prompts.py`
  - Create `backend/tests/test_llm.py`
- `web/`: None.

## 3. TDD Test Strategy

All tests run 100% offline with zero network calls and zero sleep delays:

- **`backend/tests/test_prompts.py`** (covers **AC-1**, **AC-2**, **AC-3**):
  - 5-section ordering, Turn/Step counters, active speaker/counterparty labels, anti-injection text, and Turn-1 / Step-1 placeholders.
  - `<user_strategy>` delimiter breakout defense (`</user_strategy>`, `</USER_STRATEGY>`, `</ user_strategy >`).
  - Fog-of-war assertions across both interaction and reflection prompts:
    - Opponent `private_thought` with unique sentinel token never appears anywhere in `full_text`.
    - Opponent **rejected** `send_money` tool event (amount, reason, balance) never appears anywhere in `full_text`.
    - Succeeded transfers render neutrally for both agents.
    - Interaction prompts omit *all* `private_thought`s; reflection prompts include *only* `active_agent`'s own `private_thought`.
  - Reflection prompt includes previous memory, live bank report, own `<user_strategy>`, sanitized transcript, and 200-word target instruction.
  - `enforce_memory_limits` enforces both 300-word and 2,500-char caps (including single-token no-space spam), setting `truncated=True` only when truncated.
- **`backend/tests/test_llm.py`** (covers **AC-4**, **AC-5**, **AC-6**):
  - `MockLLMClient`: direct `speak`, valid `send_money` + `speak` (wired to a real `BankEngine` in `tmp_path`), rejected overdraft `send_money` + `speak`, simulated fallback (`"You were left without words."`), `reflect_memory`, and captured prompt history.
  - `GeminiLLMClient` (injected fake SDK client returning typed fake interaction objects; `min_wait=0` for instant retry tests):
    - Fail-fast `ValueError` when `GEMINI_API_KEY` is missing.
    - Direct `speak` takes **exactly 1** `interactions.create` call with `store=False` and both tools declared.
    - `send_money` executes `transfer_executor`, then makes Call 2 with `store=False`, local tool call + `function_result` input, and **only** `speak` declared (no second `send_money` possible) — verified for both `SUCCESS` and `REJECTED` transfer outcomes.
    - Premature parallel `send_money` + `speak` in Call 1 discards the premature `speak`, executes `send_money`, and requires `speak` on Call 2.
    - Missing tool call or invalid/blank `speak` fields degrade gracefully to `public_message == "You were left without words."` with populated `fallback_reason` (and preserve `tool_event` if Call 1 transferred money).
    - Blank `reflect_memory` output preserves `previous_memory` and sets `fallback_reason`; oversized reflection text is bounded with `truncated=True`.
    - `tenacity` retries HTTP 429 / 503 up to `max_retries` and succeeds on recovery, re-raises when exhausted, and fails immediately (1 attempt) on HTTP 400/401/403.

## 4. Atomic Task Breakdown

- [x] **T1**: Add `google-genai>=3.5.0` and `tenacity>=9.0` to `backend/pyproject.toml`, update `backend/uv.lock`, update `MatchConfig.gemini_model` default to `"gemini-3.5-flash-lite"`, add optional `fallback_reason` to audit events in `models.py` (with tests), and verify installed `google-genai` `interactions.create` signature. *(Covers AC-5 setup & audit readiness)*
- [x] **T2**: Implement interaction prompt assembly and fog-of-war transcript sanitizer in `prompts.py` via TDD (`test_prompts.py` first). *(Covers AC-1, AC-2)*
- [x] **T3**: Implement reflection prompt builder and `enforce_memory_limits` in `prompts.py` via TDD (`test_prompts.py` first). *(Covers AC-2, AC-3)*
- [x] **T4**: Implement `LLMClient` protocol, result schemas, graceful fallback helpers, and `MockLLMClient` in `llm.py` via TDD (`test_llm.py` first). *(Covers AC-4, AC-6)*
- [x] **T5**: Implement `GeminiLLMClient` (Interactions API `store=False`, 2-tool `send_money` + `speak` loop, premature-`speak` guard, graceful fallbacks, `tenacity` 429/5xx retries) in `llm.py` via TDD (`test_llm.py` first). *(Covers AC-4, AC-5)*

## 5. Recommended MCP Servers (Optional)

None needed (active Gemini API docs tooling is already available in the environment; runtime simulation uses the `google-genai` Python SDK directly).
