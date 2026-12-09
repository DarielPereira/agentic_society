# Plan 008: v0.2.1 Tournament Economy Rebalance, Loser Redistribution & Aggressive Personas

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

Spec 008 recalibrates v0.2's economic rules, role uncertainty, prompt clarity, error handling, and default agent personas using **zero new dependencies** and **no MCP servers**.

### Key Design Choices & Trade-offs

1. **Burned Transfer Fee (`transfer_fee_rate = 0.10`, `0.00–0.50`)**:
   - Stored in `BankState.transfer_fee_rate` (default `0.00` for legacy 2-agent callers; `0.10` in `TournamentConfig`).
   - On every `send_money(amount)`:
     - `fee_amount = min((amount * rate).quantize(CENT, rounding=ROUND_HALF_UP), amount)`
     - `minted_bonus = from_initial if recipient_is_doubler else ZERO`
     - `credited_amount = (amount - fee_amount + minted_bonus).quantize(CENT)`
   - Conservation invariant generalizes cleanly to:
     $$\sum \text{accounts.total} = \sum \text{starting\_initial} + \sum \text{minted\_bonus} - \sum \text{fee\_amount} - \text{total\_decayed}$$
   - `render_agent_report` displays `(fee $X.XX)` to both parties while continuing to hide `minted_bonus` and `credited_amount` from senders.

2. **Uncertain `1/(N+1)` Doubler Existence + Capital-Starved `$400.00` Doubler**:
   - Extend `assign_roles(agent_ids, *, num_doublers=1, seed=None, uncertain_doubler=False)`:
     - When `uncertain_doubler=True`: requires `num_doublers in (0, 1)` (rejecting `> 1` with `ValueError`); if `num_doublers == 1`, draws uniformly via `rng.choice([*validated, None])` so "no Doubler" and each individual agent have exact `1 / (N + 1)` probability.
   - `initialize_match_state` and `BankEngine.initialize` accept optional `doubler_initial_balance` (default `None` → uniform `initial_balance` for legacy tests; `$400.00` in `TournamentConfig`), initializing Doubler accounts at `$400.00` and Regulars at `$1,000.00` in both `accounts` and `starting_initial`.
   - **Airtight Uncertainty Fog of War**: When `uncertain_doubler=True`, `render_private_role_briefing(AgentRole.REGULAR, ...)` emits the **exact same text** regardless of whether `0` or `1` Doubler was drawn (`"There is AT MOST 1 hidden Doubler... with equal 1/(N+1) probability that NO agent is the Doubler"`).

3. **End-of-Match Loser(s) Elimination & Equal Split Redistribution**:
   - Extend `BankEngine.apply_idle_decay(decay_rate, *, redistribute_losers=False)` (default `False` for legacy tests; `config.loser_redistribution = True` in `run_tournament`):
     - After computing post-decay balances, find `min_total = min(post_decay_total)`.
     - If not all agents tie at `min_total`: mark all agents with `post_decay_total == min_total` as `eliminated=True`, zero their accounts (`redistribution_delta = -post_decay_total`), and split `forfeited_pool` equally across survivors ordered by `(-post_decay_total, -received, agent_id)` (using integer-cent `divmod` so any `$0.01` remainder cents go deterministically to top-ranked survivor(s) and `sum(redistribution_delta) == 0.00` exactly).
   - `AgentSettlement` records `eliminated: bool`, `redistribution_delta: SignedMoney`, and `final_total = initial_after + received + redistribution_delta`; `IdleDecaySettlement` records `forfeited_pool` and `loser_redistribution_applied`.

4. **Final-Step Warning, Adversarial Goal, 6 Aggressive Personas & Fail-Fast 429**:
   - `build_interaction_prompt` appends an explicit `FINAL STEP` notice whenever `step == interactions_per_turn`.
   - `_is_retryable_error` in `llm.py` inspects HTTP 429 messages for non-transient spending-cap/billing/quota keywords (`"spending cap"`, `"billing"`, `"monthly"`, `"insufficient_quota"`) and fails fast immediately.
   - `config/goal.md` explicitly frames competitive deception/bluffing/betrayal as legal tactics and documents all v0.2.1 rules; `config/agents/agent_1.md..agent_6.md` replace polite cooperative prompts with 6 sharply contrasting aggressive archetypes.

## 2. Affected Files

- `backend/`:
  - `backend/src/agentic_society/models.py` — `TransferFeeRate`, `SignedMoney`, `TransferRecord.fee_amount`, `AgentSettlement` / `IdleDecaySettlement` redistribution fields, `BankState.transfer_fee_rate` & updated `verify_conservation`, `ToolEvent.fee_amount`, `TournamentConfig` & `TournamentSetupAuditEvent` v0.2.1 fields.
  - `backend/src/agentic_society/scheduler.py` — `assign_roles(..., uncertain_doubler=...)`.
  - `backend/src/agentic_society/state.py` — `initialize_match_state(..., doubler_initial_balance=..., transfer_fee_rate=...)`.
  - `backend/src/agentic_society/bank.py` — fee burning in `send_money`, role-based starting balance in `initialize`, loser elimination & redistribution in `apply_idle_decay`, fee-aware fog-of-war `render_agent_report`.
  - `backend/src/agentic_society/prompts.py` — uncertain-Doubler fog-of-war briefing, `$400` Doubler note, fee/elimination rules, explicit `FINAL STEP` warning.
  - `backend/src/agentic_society/llm.py` — `ToolEvent.fee_amount`, sender tool response fee display, fail-fast spending-cap/billing `429`.
  - `backend/src/agentic_society/engine.py` — wire v0.2.1 config fields in `run_tournament`.
  - `backend/src/agentic_society/ui.py` — display fee/Doubler-capital/uncertain-draw/loser-elimination in `RichTournamentObserver` startup banner, bank banners, and leaderboard.
  - `backend/src/agentic_society/cli.py` — `--transfer-fee`, `--doubler-initial-balance`, `--guaranteed-doubler`, `--no-loser-redistribution` + `.env` parsing.
  - `backend/tests/test_models.py`, `test_scheduler.py`, `test_state.py`, `test_bank.py`, `test_prompts.py`, `test_llm.py`, `test_engine.py`, `test_ui.py`, `test_cli.py`.
- Repo root & `config/`:
  - `config/goal.md`, `config/agents/agent_1.md`..`agent_6.md`, `.env.example`, `README.md`.
- `web/`: None.

## 3. TDD Test Strategy

All unit and E2E tests run offline at `$0` cost via `uv run --no-sync --directory backend pytest`:
- `test_models.py` & `test_scheduler.py`: `TransferFeeRate` (`0.00–0.50`), `SignedMoney`, `TransferRecord` fee math, `BankState` generalized conservation with fees + minting + decay + redistribution, `TournamentConfig` validation, and `assign_roles(..., uncertain_doubler=True)` exact `1/(N+1)` distribution across seeds (verifying both `0`-Doubler and `1`-Doubler draws).
- `test_state.py` & `test_bank.py`: `$400` Doubler vs `$1,000` Regular initialization, `10%` transfer fee burning (both Regular and Doubler recipients, odd-cent rounding), loser elimination (single loser, multiple tied losers, all-way tie no-op, `$0.01` remainder penny assignment, already-zero loser), exact conservation across all operations, and Fog-of-War-safe fee reporting.
- `test_prompts.py` & `test_llm.py`: byte-identical Regular briefing when `0` vs `1` Doubler is drawn under `uncertain_doubler=True`, explicit `FINAL STEP` warning only on `step == interactions_per_turn`, `ToolEvent.fee_amount` population, and fail-fast spending-cap/billing `429` vs retryable transient `429`.
- `test_engine.py`, `test_ui.py`, `test_cli.py`: full 6-agent `run_tournament` tests covering both `1`-Doubler and `0`-Doubler uncertain seeds with exact conservation and zero Fog-of-War leaks, `RichTournamentObserver` leaderboard `ELIMINATED` / `Redist.` display, new CLI flags & `.env` precedence, and real-repo 6-agent smoke run.

## 4. Atomic Task Breakdown

- [x] **T1**: Add v0.2.1 domain schemas (`TransferFeeRate`, `SignedMoney`, fee/redistribution/uncertain-doubler fields, updated `BankState.verify_conservation`) in `models.py` and `uncertain_doubler` (`1/(N+1)` uniform draw) in `scheduler.py` with TDD tests in `test_models.py` and `test_scheduler.py` (covers AC-1, AC-2).
- [x] **T2**: Implement role-based starting capital (`$400` Doubler), `10%` burned transfer fee, loser(s) elimination & equal split redistribution, and fee-aware fog-of-war `render_agent_report` in `state.py` and `bank.py` with TDD tests in `test_state.py` and `test_bank.py` (covers AC-1, AC-2, AC-3, AC-4).
- [x] **T3**: Add uncertain-Doubler Fog-of-War role briefing, public v0.2.1 rules, and explicit `FINAL STEP` warning in `prompts.py`, plus `ToolEvent.fee_amount` and fail-fast spending-cap/billing `429` in `llm.py` with TDD tests in `test_prompts.py` and `test_llm.py` (covers AC-4, AC-5).
- [ ] **T4**: Wire v0.2.1 economy & uncertain Doubler in `engine.py` and update `RichTournamentObserver` (startup banner, fee banners, `ELIMINATED` + redistribution leaderboard) in `ui.py` with TDD tests in `test_engine.py` and `test_ui.py` (covers AC-1, AC-2, AC-3, AC-6).
- [ ] **T5**: Add `--transfer-fee`, `--doubler-initial-balance`, `--guaranteed-doubler`, and `--no-loser-redistribution` in `cli.py` with TDD tests in `test_cli.py` (covers AC-6).
- [ ] **T6**: Rewrite `config/goal.md` and the 6 aggressive personas (`config/agents/agent_1.md..agent_6.md`), update `.env.example` & `README.md`, and verify full 6-agent smoke run & test suite (covers AC-6).

## 5. Recommended MCP Servers (Optional)
None needed.
