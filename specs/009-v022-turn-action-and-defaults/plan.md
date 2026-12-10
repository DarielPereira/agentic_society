# Plan 009: v0.2.2 Unified Turn-Action Tooling, Phantom-Transfer Grounding, and Calibrated Defaults

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

### 1.1 Unified `take_turn` Tool + Conditional Post-Rejection `speak` (`llm.py`)
- **Chosen Design**: Replace the Turn-1 2-tool choice (`["send_money", "speak"]`) in `GeminiLLMClient.run_interaction_step` with a single forced tool call (`tool_choice: {"allowed_tools": {"mode": "any", "tools": ["take_turn"]}}`):
  ```python
  _TAKE_TURN_TOOL = {
      "type": "function",
      "name": "take_turn",
      "parameters": {
          "type": "object",
          "properties": {
              "private_thought": {"type": "string", ...},
              "transfer_amount": {"type": "number", ...},  # 0 = no transfer; >= 0.01 = transfer
              "public_message": {"type": "string", ...},
          },
          "required": ["private_thought", "transfer_amount", "public_message"],
      },
  }
  ```
- **Execution Flow**:
  1. Parse `take_turn` function call and validate `AgentSpeech(private_thought, public_message)` **first**. If missing or malformed, return `make_fallback_speech(reason)` with `tool_event=None` (guaranteeing malformed calls never mutate `BankEngine`).
  2. Inspect `raw_amount = args_dict.get("transfer_amount")`:
     - Helper `_is_zero_transfer_amount(raw_amount)` returns `True` when `raw_amount is None` or (not `bool` and parses cleanly via `parse_money` to `Decimal("0.00")`). In that case, skip `transfer_executor` and return `InteractionStepResult(speech=speech, tool_event=None)` in **1 API call**.
     - Otherwise, call `transfer_executor(raw_amount)` deterministically on `BankEngine` and build `tool_event = tool_event_from_transfer_result(...)`:
       - **If `status == "succeeded"`**: Return `InteractionStepResult(speech=speech, tool_event=tool_event)` immediately in **1 API call**!
       - **If `status == "rejected"`**: Discard the premature `public_message` and issue a stateless follow-up `interactions.create` (`store=False`, preserving extracted `thought` steps / `thought_signature`, `function_call` for `take_turn`, and `function_result` with `is_error=True` and `{"status": "rejected", "reason": ...}`), forcing `_SPEAK_TOOL` (`speak(private_thought, public_message)`) so the agent reacts truthfully to the rejection without crashing.
- **Why this beats simpler/heavier alternatives**:
  - *Alternative A (Add `private_thought` to `send_money`)*: Fails structurally because autoregressive JSON tool calls emit `"name": "send_money" | "speak"` **before** generating arguments, so the model still cannot reason before picking a tool.
  - *Alternative B (Unconditional 2-phase `think`/`send` -> `speak`)*: Doubles API cost on every non-transfer step (~360+ calls/run at `K=6`).
  - *Alternative C (Enabling higher Gemini thinking budgets or switching to Pro/Flash)*: Higher token cost and still model-dependent.
  - *Chosen `take_turn`*: **Model-agnostic**, zero extra dependencies, eliminates `speak`-before-`send_money` structurally, AND **cuts transfer-step API calls in half** (`~240` calls/run at `K=6`, matching old `K=4` cost!).

### 1.2 Fog-of-War-Safe Transcript Bank Grounding (`prompts.py`)
- In `render_turn_transcript`, emit a deterministic `[BANK]` line before every interaction step:
  - Succeeded transfer: `[BANK] <sender_label> transferred $<amount> to <recipient_label>.` (unchanged—never exposes balances, fees, or Doubler bonuses).
  - No transfer OR rejected transfer: `[BANK] No transfer executed.` — byte-identical across `tool_event is None` and `tool_event.status == "rejected"`, preserving strict Fog of War while preventing accidental hallucination of unexecuted transfers.

### 1.3 Calibrated Defaults, Neutral `goal.md`, and Parameter-Agnostic Personas
- `models.py`:
  - `DEFAULT_TRANSFER_FEE_RATE = Decimal("0.05")` (`5%`)
  - `TournamentConfig.interactions_per_encounter: int = Field(default=6, ge=1)`
  - Keep `DEFAULT_DOUBLER_INITIAL_BALANCE = Decimal("400.00")`, `DEFAULT_IDLE_DECAY_RATE = Decimal("0.50")`, and legacy v0.1 `MatchConfig.interactions_per_turn = 4` unchanged.
- `cli.py`: Update `--interactions` and `--transfer-fee` help strings to reflect defaults `6` and `0.05` (runtime resolution already inherits from `TournamentConfig()`).
- `config/goal.md`: Strictly neutral documentation of `take_turn(private_thought, transfer_amount, public_message)` (including `0` for no transfer and conditional `speak` on bank rejection) and `5%` default transfer fee—zero strategy coaching.
- `config/agents/agent_1.md..agent_6.md`: Keep all 6 sharply contrasting aggressive personas while replacing hardcoded `10%` fee strings and `Step 3`/`Step 4` references with fee- and step-count-agnostic wording (*"the transfer fee"*, *"penultimate step"*, *"FINAL STEP"*).
- `.env.example` & `README.md`: Sync defaults (`INTERACTIONS_PER_ENCOUNTER=6`, `TRANSFER_FEE_RATE=0.05`) and tool contract notes.

## 2. Affected Files
- `backend/`:
  - `backend/src/agentic_society/llm.py`
  - `backend/src/agentic_society/prompts.py`
  - `backend/src/agentic_society/models.py`
  - `backend/src/agentic_society/cli.py`
  - `backend/tests/test_llm.py`
  - `backend/tests/test_prompts.py`
  - `backend/tests/test_models.py`
  - `backend/tests/test_cli.py`
- `config/` & repo docs:
  - `config/goal.md`
  - `config/agents/agent_1.md`..`config/agents/agent_6.md`
  - `.env.example`
  - `README.md`
- `web/`: None (existing `npm run check && npm run build` still verified before ship).

## 3. TDD Test Strategy

All tests run 100% offline with `$0` API cost. `_FakeInteractionsResource` in `test_llm.py` validates every outgoing Gemini Interactions payload against the real `google-genai` SDK schema (`CreateModelInteraction.model_validate`).

- `backend/tests/test_llm.py`:
  - `take_turn` with `transfer_amount=0` / `0.0` / `"0.00"` / `None` -> single stateless call (`tools=["take_turn"]`), `tool_event=None`, `BankEngine` untouched.
  - `take_turn` with valid positive `transfer_amount` (e.g., `50` / `50.00`) -> single stateless call, `BankEngine` mutated atomically, `tool_event.status == "succeeded"` with `fee_amount`/`minted_bonus`, `speech` returned without a second LLM call.
  - `take_turn` with rejected `transfer_amount` (overdraft, negative `-10`, sub-cent `0.001`, bool `True`, non-numeric `"abc"`) -> premature `public_message` discarded, `thought` steps (`thought_signature`) preserved, follow-up call sent with `function_result(is_error=True, status="rejected")` and `tools=["speak"]`, post-rejection speech returned with `tool_event.status == "rejected"`.
  - Malformed / missing `take_turn` or empty `private_thought`/`public_message` -> graceful `FALLBACK_PUBLIC_MESSAGE` with `tool_event=None` (no bank mutation even if `transfer_amount` was present).
  - Post-rejection malformed `speak` -> graceful fallback preserving `tool_event.status == "rejected"`.
  - Parameter ordering assertion: `list(_TAKE_TURN_TOOL["parameters"]["properties"].keys()) == ["private_thought", "transfer_amount", "public_message"]`.
- `backend/tests/test_prompts.py`:
  - `render_turn_transcript` emits `[BANK] No transfer executed.` when `tool_event is None`.
  - `render_turn_transcript` emits byte-identical `[BANK] No transfer executed.` when `tool_event.status == "rejected"` (strict Fog of War: never leaks rejected amount, reason, or attempt).
  - `render_turn_transcript` continues emitting `[BANK] <sender> transferred $<amount> to <recipient>.` when `tool_event.status == "succeeded"`.
- `backend/tests/test_models.py` & `backend/tests/test_cli.py`:
  - Verify `DEFAULT_TRANSFER_FEE_RATE == Decimal("0.05")`, `TournamentConfig().transfer_fee_rate == Decimal("0.05")`, `TournamentConfig().interactions_per_encounter == 6`, and `MatchConfig().interactions_per_turn == 4`.
  - Verify `resolve_runtime_settings` picks up `5%` fee and `6` interactions by default while preserving `--transfer-fee`, `--interactions`, and `.env` overrides.
  - Verify real-repo `config/goal.md` documents `take_turn` neutrally (zero strategy coaching) and `config/agents/agent_1.md..agent_6.md` contain no hardcoded `10%` or `Step 4` assumptions.

## 4. Atomic Task Breakdown

- [x] **T1**: Implement unified `take_turn` tool protocol + conditional post-rejection `speak` in `llm.py` with strict TDD in `test_llm.py` (`AC-1`).
- [ ] **T2**: Add Fog-of-War-safe `[BANK] No transfer executed.` transcript grounding in `prompts.py` with strict TDD in `test_prompts.py` (`AC-2`).
- [ ] **T3**: Calibrate v0.2.2 defaults (`5%` transfer fee, `K=6` encounter steps) in `models.py` and `cli.py` with unit tests in `test_models.py` and `test_cli.py` (`AC-3`).
- [ ] **T4**: Update neutral `config/goal.md`, parameter-agnostic `config/agents/agent_1.md..agent_6.md`, `.env.example`, `README.md`, and repo config smoke tests (`AC-4`, `AC-5`, `AC-6`).

## 5. Recommended MCP Servers (Optional)

None needed.
