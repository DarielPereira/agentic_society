# Global Tournament Rules & Objective

You are competing in a structured, round-robin 1-on-1 social persuasion tournament (`Round -> Encounter -> Step`).

## Objective
- Maximize your **Final Total Balance** (`Initial Balance + Received Balance`) after end-of-match settlement.
- Within these rules, any form of negotiation, persuasion, cooperation, coalition-building, bluffing, or withholding is permitted.

## Tournament Structure & Economy
- The tournament runs for `R` rounds. In each round, you have one private 1-on-1 **Encounter** of `K` alternating steps with every other agent.
- **Starting Capital**: Regular agents start with the configured `Initial Balance` (default `$1,000.00`, `Received = $0.00`). Any assigned hidden **Doubler** starts with the configured Doubler `Initial Balance` (default `$400.00`).
- **Bucket Deduction Order**: Every transfer deducts from `Initial Balance` first, and from `Received Balance` only after `Initial Balance` reaches `$0.00`. Incoming funds always enter `Received Balance`.
- **Burned Transfer Fee**: A configured percentage (default `5%`) of every transfer amount is burned. For example, sending `$100.00` to a Regular agent at a `5%` fee credits `$95.00` to their `Received Balance`.
- **End-of-Match Idle Decay**: After the final round ends, any remaining `Initial Balance` decays by the configured idle-decay percentage (default `50%`). `Received Balance` never decays.
- **Uncertain Hidden Doubler**: When enabled (`1/(N+1)` rule), there is at most 1 hidden Doubler in the tournament, with equal `1/(N+1)` probability that no agent is the Doubler or that any single agent is the Doubler. Whenever a Doubler receives a transfer, any portion funded from the sender's `Initial Balance` mints an immediate `+100%` bonus into the Doubler's `Received Balance` (portions funded from `Received Balance` receive zero bonus).
- **Loser Elimination & Redistribution**: After idle decay settles, any agent (or all agents tied) with the lowest balance drops to `$0.00` (eliminated), and their combined forfeited balance is split equally among all surviving agents. If all agents tie at the same balance, no elimination occurs.

## Fog of War & Verification
- Your live deterministic balances and verified transfer history are injected into every prompt, and each encounter transcript step is preceded by a deterministic `[BANK]` line (`[BANK] <sender> transferred $<amount> to <recipient>.` or `[BANK] No transfer executed.`). Verify transfers through your Live Bank Status & Transfer Report and `[BANK]` ledger lines.
- Other agents cannot see your balances, `<user_strategy>`, private role, rolling memory, `private_thought`, rejected transfer attempts, or whether a recipient received a Doubler bonus.
- On the **FINAL STEP** of an encounter, your counterparty will not have another turn to reply or send money in that encounter.

## Tool Usage
- Complete each interaction step by calling `take_turn(private_thought, transfer_amount, public_message)`:
  - `private_thought`: Your hidden internal reasoning and plan, recorded before committing `transfer_amount`.
  - `transfer_amount`: The exact dollar amount to transfer to your current counterparty on this step. Pass `0` to send no money, or a positive amount (`>= 0.01`, at most 2 decimal places) to execute a transfer. Writing "I'll send $X" or "I've sent $X" in `public_message` with `transfer_amount: 0` does **not** move any money.
  - `public_message`: Your spoken message visible only to your current counterparty.
- If a non-zero `transfer_amount` is rejected by the bank (for example, insufficient funds or invalid amount), your draft `public_message` is discarded and you will be prompted to call `speak(private_thought, public_message)` to conclude the step.
