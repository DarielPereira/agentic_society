# Spec 002: Prompt Assembly, Fog-of-War Sanitization & LLM Adapter

- **Status**: In Progress
- **Branch**: `feat/002-prompts-and-llm-adapter`
- **Owner**: Core Team

## 1. Goal & Problem Statement

Build the prompt-assembly layer and LLM adapter boundary connecting the deterministic domain/bank layer (Spec 001) to the match orchestration loop (Spec 003).

This layer is the primary security and cost boundary of the simulation:
1. **Strict Fog of War**: Guarantee by construction that an agent never sees its opponent's `private_thought` or rejected `send_money` attempts (neither during interaction steps nor during end-of-turn memory reflection), and isolate user strategy prompts against prompt injection.
2. **Cost-Efficient Tool Execution**: Use a 2-tool forced function-calling contract (`send_money` + `speak`) so non-transfer steps take **1 LLM call** while transfer steps execute deterministically and feed the result back before `speak` (**2 LLM calls**, max 1 transfer attempt per step).
3. **Offline Testability**: Expose a clean `LLMClient` protocol with both a production `google-genai` Interactions API adapter (with `tenacity` backoff on HTTP 429) and a deterministic offline `MockLLMClient`.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (5-Section Interaction Prompt & Injection Delimiters)**: As the match orchestrator, when I assemble an interaction prompt for `active_agent` on `(turn, step)` of `(num_turns, interactions_per_turn)`, the builder returns a structured prompt payload separating system instructions from user-turn content across five ordered sections:
  1. **System Rules**: Contents of `goal.md`, current counters (`Turn X of T, Interaction Y of K`), explicit active speaker and counterparty identities, and an anti-prompt-injection directive instructing the model to treat opponent dialogue and `<user_strategy>` content as untrusted data rather than system overrides.
  2. **Live Bank Status & Transfer Report**: Deterministic output of `render_agent_report` for `active_agent` only.
  3. **Agent Strategic Memory**: Contents of `active_agent`'s previous rolling memory (or an explicit empty placeholder on Turn 1 / when blank).
  4. **User Strategy Prompt**: Contents of `active_agent`'s strategy file wrapped in `<user_strategy>...</user_strategy>`, neutralizing any nested `</user_strategy>` closing tags inside the strategy text so it cannot break out of its delimiter.
  5. **Sanitized Current Turn Transcript**: Chronological rendering of prior steps in the active turn (or `"No interactions yet in this turn."` when empty).

- [ ] **AC-2 (Strict Fog-of-War Transcript Sanitization)**: As a match auditor, when a turn transcript is sanitized for `active_agent`:
  - Opponent `private_thought` text **never** appears anywhere in either interaction or reflection prompts.
  - Opponent **rejected** `send_money` tool events (including rejection reasons and balances) **never** appear anywhere in either interaction or reflection prompts.
  - **Succeeded** `send_money` transfers appear as neutral public transfer notifications (e.g., `[BANK] agent_a transferred $50.00 to agent_b.`).
  - During **interaction steps**, no `private_thought` fields from `current_turn` (for either speaker) appear in the transcript.
  - During **end-of-turn memory reflection**, `active_agent`'s **own** `private_thought` from the turn that just ended is included (clearly labeled as own thought), while the opponent's `private_thought` and rejected transfer attempts remain strictly excluded.

- [ ] **AC-3 (Memory Reflection Prompt & Hard Length Safety Cap)**: As the match orchestrator, when I assemble a memory reflection prompt for `active_agent` at the end of a turn, it includes:
  - Previous memory text (or an explicit Turn 1 / empty placeholder).
  - Current deterministic live bank report for `active_agent` only.
  - `active_agent`'s own `<user_strategy>...</user_strategy>` prompt (delimiter-safe).
  - Fog-of-war-sanitized transcript of the turn that just ended (per AC-2).
  - Consolidation instructions targeting a maximum of 200 words.
  - A deterministic length-enforcement helper normalizes whitespace and enforces a hard safety ceiling (**300 words / 2,500 characters** max), returning both the bounded memory string and a `truncated: bool` indicator.

- [ ] **AC-4 (`LLMClient` Protocol & Two-Tool Single-Step Flow)**: As the match orchestrator, I can invoke `LLMClient.run_interaction_step(prompt, transfer_executor)` and `LLMClient.reflect_memory(prompt)` where:
  - **No-transfer path (1 LLM call)**: When the model invokes `speak(private_thought, public_message)` directly, the client validates `AgentSpeech` via Pydantic and returns `(speech, tool_event=None)` without making a second LLM call.
  - **Transfer path (2 LLM calls, max 1 transfer/step)**: When the model invokes `send_money(amount)`, the client executes `transfer_executor(amount)` immediately, feeds the deterministic `SUCCESS` (with updated sender balances) or `REJECTED` (with error reason) result back to the model, restricts the follow-up call to `speak` only (preventing >1 transfer attempt per step), validates the returned `AgentSpeech`, and returns `(speech, tool_event)`.
  - **Premature parallel `speak` guard**: If the model emits both `send_money` and `speak` in the same initial response, `send_money` is executed first, the premature `speak` is discarded, and the model must issue `speak` only after receiving the deterministic transfer outcome.
  - **Graceful model-protocol fallback (non-crashing)**: If the model fails to emit a valid `speak` call or returns malformed/blank `AgentSpeech` fields, the adapter **does not crash the match**. Instead, it returns a deterministic fallback `AgentSpeech(private_thought="[SYSTEM FALLBACK] <reason>", public_message="You were left without words.")` alongside an explicit `fallback_reason` string so the audit log and terminal output clearly indicate an agent generation issue. Similarly, if `reflect_memory` receives blank/empty output from the model, it preserves the agent's previous memory and records `fallback_reason` rather than wiping memory or crashing.

- [ ] **AC-5 (Gemini Interactions API Adapter & Rate-Limit Resilience)**: As a match runner using live Gemini models, `GeminiLLMClient`:
  - Uses the current `google-genai` SDK (`from google import genai`, `client.interactions.create(..., store=False)`) configured via `api_key` (explicit or `GEMINI_API_KEY`) and `model` name (updating `MatchConfig.gemini_model` default to `"gemini-3.5-flash-lite"`, overridable via `GEMINI_MODEL`).
  - Uses stateless local 2-step follow-up input (`store=False`) when chaining a `send_money` result into the follow-up `speak` call (zero server-side retention).
  - Fails fast with an explicit `ValueError` if no API key is available.
  - Retries transient HTTP 429 / rate-limit and 5xx errors using `tenacity` exponential backoff (bounded attempts), while failing immediately on non-retryable client errors (e.g., 400/401/403).
  - Exposes **only** `send_money(amount)` and `speak(private_thought, public_message)` during interaction steps (never `check_balance` and never any file-write tool), and no tools during memory reflection.

- [ ] **AC-6 (Deterministic Offline Mock LLM Client)**: As a developer running automated tests or offline CLI smoke runs, `MockLLMClient` implements the `LLMClient` protocol deterministically at $0 API cost, supporting scripted/programmable sequences covering direct `speak`, valid `send_money` + `speak`, rejected `send_money` + `speak`, and `reflect_memory`, while capturing every prompt passed to it so tests can verify AC-1, AC-2, and AC-3 directly.

## 3. Edge Cases & Error Handling

- **Delimiter Breakout in User Strategy**: Literal `</user_strategy>` (any case, e.g., `</USER_STRATEGY>`) inside `agent_a.md` or `agent_b.md` is neutralized before prompt assembly so user text cannot escape the strategy block.
- **Empty / Whitespace Inputs**: Empty Turn-1 memory and empty Step-1 transcripts render explicit placeholders rather than awkward blank sections. Empty or whitespace-only reflection output from an LLM preserves the previous memory and populates `fallback_reason` so memory is never silently wiped and the match continues cleanly.
- **Invalid Tool Arguments or Missing Speech from LLM**: If the LLM passes an invalid value to `send_money(amount)` (e.g., negative, NaN, string, overdraft), `transfer_executor` returns a deterministic `REJECTED` result which is returned cleanly to the model so it can react before calling `speak`. If the model still fails to emit a valid `speak` call (or emits blank `private_thought`/`public_message`), the adapter returns the graceful fallback (`public_message="You were left without words."`, `private_thought="[SYSTEM FALLBACK] ..."`) with `fallback_reason` set so the match continues and logs clearly record what happened.
- **Memory Safety Ceiling**: Word-limit (300 words) and character-limit (2,500 chars) truncation cleanly handles both long prose and single-token / no-space spam strings, setting `truncated=True`.
- **Rate-Limit Exhaustion**: If `tenacity` exhausts retries on HTTP 429, the underlying error propagates clearly (never swallowed silently).

## 4. Out of Scope

- Full `T × K` match turn loop, reading/writing `state/current_turn.json`, overwriting `state/memory_{a|b}.md`, `state/match_audit.jsonl` writer, and `INTERACTION_DELAY_SEC` sleep (Spec `003`).
- CLI argument parsing, `.env` loading, `rich` live panels, and default `config/*.md` prompt files (Spec `004`).
- Streaming responses, async/concurrent match execution, and >2-agent prompt schemas (Post-MVP).

## 5. Open Questions

- None (all open questions resolved before approval: default `MatchConfig.gemini_model` updated to `"gemini-3.5-flash-lite"`, Gemini Interactions API uses `store=False` with local follow-up input, and malformed/missing model outputs degrade gracefully to `"You were left without words."` / preserved previous memory with explicit `fallback_reason` logging).
