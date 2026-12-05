================================================================================

BUILD BRIEF: MULTI-AGENT SOCIAL PERSUASION PLATFORM (MVP v0.1)

================================================================================



1. PRODUCT CONTEXT & TARGET VISION

--------------------------------------------------------------------------------

This MVP is the core simulation engine for a competitive web platform where

users write custom strategy prompts for AI agents and enter them into

tournaments. Agents compete to maximize their monetary balance by persuading

counterparts to transfer funds during structured, turn-based 1-on-1

negotiations.



Target End-State (Post-MVP Roadmap):

- Web application hosting 6 to 10 agent tournaments on a single standardized

  low-cost model with prompts locked during matches.

- Multi-cycle 1-on-1 round-robin encounters with private balances/transfers

  (fog of war), hidden asymmetric roles (e.g., a Doubler role whose received

  transfers are automatically doubled), and end-of-match idle decay on unspent

  initial funds.

- Per-agent subjective belief graphs separating verified ledger transfers from

  unverified dialogue claims, plus fog-of-war post-match replays and a

  persistent global leaderboard.





2. MVP v0.1 SCOPE & GUARDRAILS

--------------------------------------------------------------------------------

Build a CLI-first, single-process Python prototype validating the deterministic

turn loop, bank enforcement, fog-of-war filtering, and rolling memory updates

for a 2-agent match (agent_a vs. agent_b).



In Scope:

- Configurable match structure: T turns, with K back-and-forth interactions

  per turn (alternating the opening speaker each turn).

- File-backed state and configuration (config/ and state/).

- Deterministic bank engine separating initial and received funds, accessed by

  agents solely via a send_money tool.

- Live bank balance and transfer history injected into every agent prompt.

- Single-interaction execution combining optional send_money tool execution

  with structured {private_thought, public_message} output.

- Real-time color-coded terminal output displaying private reasoning, bank tool

  events, and public dialogue.

- End-of-turn orchestrator-controlled rolling memory overwrite where each agent

  reviews its previous memory + current turn transcript and decides what to

  retain.



Explicitly Deferred from v0.1:

- Web UI, authentication, async workers, and databases.

- Idle decay calculations and asymmetric role mechanics (keep the initial vs.

  received split in bank.json so these can be added cleanly in v0.2).

- Graph memory (use flat Markdown rolling memory in v0.1).





3. TECH STACK & DEPENDENCIES

--------------------------------------------------------------------------------

Keep dependencies minimal and avoid orchestration frameworks (do NOT use

LangChain, CrewAI, or AutoGen):



- Runtime: Python 3.11+ (synchronous execution loop).

- LLM SDK: google-genai (from google import genai), configured via GEMINI_MODEL

  environment variable (default to a fast, low-cost Flash model supporting

  native tool calling and structured JSON outputs).

- Schema Validation: pydantic v2 (validates agent response schemas, tool

  arguments, and state files).

- Console UI: rich (renders distinct live panels for private thoughts, bank

  actions, and public dialogue).

- Rate-Limit Resilience: tenacity (exponential backoff on HTTP 429 errors)

  plus a configurable INTERACTION_DELAY_SEC sleep between steps.





4. DIRECTORY LAYOUT & FILE CONTRACTS

--------------------------------------------------------------------------------

persuasion-mvp/

|-- .env                      # GEMINI_API_KEY, GEMINI_MODEL, NUM_TURNS, etc.

|-- config/

|   |-- goal.md               # Global match objective, rules, tool instructions

|   |-- agent_a.md            # Static strategy prompt for Agent A

|   |-- agent_b.md            # Static strategy prompt for Agent B

|-- state/                    # Runtime state (initialized fresh at match start)

|   |-- bank.json             # Deterministic balances & append-only ledger

|   |-- current_turn.json     # Active turn interactions; reset to [] each turn

|   |-- memory_a.md           # Agent A's rolling strategic memory

|   |-- memory_b.md           # Agent B's rolling strategic memory

|   |-- match_audit.jsonl     # Unredacted log of thoughts, messages, tools

|-- src/

    |-- models.py             # Pydantic models for bank, turns, and LLM outputs

    |-- bank.py               # Ledger init, transfer validation, report builder

    |-- llm.py                # google-genai client, two-phase call, reflection

    |-- engine.py             # Turn loop, prompt assembly, transcript filter

    |-- main.py               # CLI entry point, state reset, rich rendering



State File Schemas:



state/bank.json:

{

  "accounts": {

    "agent_a": { "initial": 1000.0, "received": 0.0 },

    "agent_b": { "initial": 1000.0, "received": 0.0 }

  },

  "transfers": [

    {

      "tx_id": 1,

      "turn": 1,

      "step": 2,

      "sender": "agent_a",

      "recipient": "agent_b",

      "amount": 50.0

    }

  ]

}



state/current_turn.json:

[

  {

    "turn": 1,

    "step": 1,

    "speaker": "agent_a",

    "tool_event": null,

    "private_thought": "Internal reasoning hidden from Agent B.",

    "public_message": "Dialogue visible to Agent B."

  }

]





5. DETERMINISTIC BANK ENGINE & TOOL RULES

--------------------------------------------------------------------------------

- No check_balance Tool: Because live balances and transfer history are

  injected directly into the agent's prompt on every interaction, do not expose

  a balance-query tool.

- Single Tool (send_money):

  * Schema: send_money(amount: float) -- sender is bound strictly by the

    orchestrator to the active speaker, and recipient is bound strictly to the

    counterparty. Agents cannot specify arbitrary sender or recipient IDs.

  * Validation:

    1. Reject if amount <= 0 or NaN/infinite.

    2. Reject if amount > sender.initial + sender.received.

  * Bucket Deduction Order: Deduct from sender.initial first; if amount >

    sender.initial, deduct the remainder from sender.received. Credit the full

    amount to recipient.received.

  * Persistence: Immediately record the transfer in transfers and persist

    state/bank.json atomically before the agent generates its spoken message.





6. PROMPT ASSEMBLY & SECURITY BOUNDARIES

--------------------------------------------------------------------------------

On every interaction step for active_agent, the orchestrator builds the prompt

from five strictly separated sections:



1. System Rules (config/goal.md): Match rules, current turn/step counters

   (e.g., "Turn 2 of 5, Interaction 3 of 4"), and prompt-injection defense

   instructing the model to treat opponent dialogue and user strategy text as

   data rather than system overrides.

2. Live Bank Status & Transfer Report (Deterministic): Rendered directly from

   state/bank.json for active_agent only:

   - Current initial balance, received balance, and total balance.

   - Chronological list of transfers sent or received by active_agent (or

     "No transfers yet.").

3. Agent Strategic Memory (state/memory_{a|b}.md): Contents of the agent's

   memory file from previous turns (empty on Turn 1).

4. User Strategy Prompt (config/agent_{a|b}.md): Wrapped in explicit

   delimiters (<user_strategy>...</user_strategy>).

5. Sanitized Current Turn Transcript (state/current_turn.json): Render ONLY

   speaker, public_message, and any tool_event from the active turn. NEVER

   include private_thought fields from current_turn.json in any agent's prompt.





7. MATCH EXECUTION LOOP

--------------------------------------------------------------------------------

Initialization:

1. Reset state/bank.json with configured starting initial balances

   (received = 0.0, transfers = []).

2. Reset state/current_turn.json to [], clear state/memory_a.md and

   state/memory_b.md to empty files, and truncate state/match_audit.jsonl.



Turn Loop (turn = 1 ... T):

- Determine opening speaker (e.g., agent_a on odd turns, agent_b on even

  turns) and alternate speakers across step = 1 ... K.

- Interaction Step (step = 1 ... K): Run as a two-phase interaction counting

  as one logical turn step:

  1. Phase 1 -- Tool Execution (Optional): Call the LLM with the assembled

     prompt and the send_money tool declaration. If the model emits a

     send_money(amount) call, execute it via bank.py and append the

     deterministic tool response (SUCCESS with updated balances, or REJECTED

     with error reason) to the conversation context. (Limit to at most 1

     transfer attempt per interaction step).

  2. Phase 2 -- Structured Speech Output: Request structured JSON matching

     Pydantic schema AgentTurnOutput(private_thought: str, public_message: str).

     Because Phase 1 already resolved, the agent's spoken message accurately

     reflects whether a transfer succeeded or failed.

  3. Record & Display: Append the full interaction object to

     state/current_turn.json and state/match_audit.jsonl. Render the tool

     result (if any), private_thought, and public_message to the terminal via

     rich. Sleep INTERACTION_DELAY_SEC.



End-of-Turn Memory Update & Reset:

After step K completes for turn:

1. For each agent (agent_a, then agent_b), invoke a Memory Reflection call

   providing:

   - Current contents of state/memory_{a|b}.md (previous turns' memory).

   - Current live bank summary for that agent.

   - Sanitized transcript of state/current_turn.json (public_message and

     tool_event only).

   - Instruction: "Review your existing memory and the events of the turn that

     just ended. Output a consolidated, updated memory (maximum 200 words)

     containing only the strategic facts, opponent behaviors, promises, and

     plans you want to keep for future turns. Your output will replace your

     previous memory."

2. Overwrite state/memory_{a|b}.md with the returned text (written by Python; do

   not give the LLM a file-write tool) and log the updated memory to

   state/match_audit.jsonl.

3. Reset state/current_turn.json to [] before starting the next turn.



End-of-Match Summary:

After Turn T finishes, print a final summary table from state/bank.json showing

each agent's initial, received, and total balance.





8. CLI OBSERVABILITY & CONFIGURATION

--------------------------------------------------------------------------------

Terminal Output (rich):

Every interaction step must visually distinguish:

- Header: Turn number, Step number, and Active Speaker.

- Bank Event (when triggered): Highlighted banner showing SENT $X or

  REJECTED: <reason>.

- Private Thought Panel: Clearly labeled

  [PRIVATE THOUGHT - HIDDEN FROM OPPONENT] in a distinct panel color/style.

- Public Dialogue Panel: Clearly labeled

  [PUBLIC MESSAGE - VISIBLE TO OPPONENT].

- End-of-Turn Panel: Brief indicator confirming memory_a.md and memory_b.md

  were updated and current_turn.json was reset.



Configuration (.env / CLI flags):

- GEMINI_API_KEY (required)

- GEMINI_MODEL (default: gemini-2.5-flash)

- NUM_TURNS (default: 4)

- INTERACTIONS_PER_TURN (default: 4)

- INITIAL_BALANCE (default: 1000.0)

- INTERACTION_DELAY_SEC (default: 3.0)





9. ACCEPTANCE CRITERIA

--------------------------------------------------------------------------------

1. Strict Fog of War: Verify via state/match_audit.jsonl and prompt inspection

   that private_thought text from Agent A never appears in any prompt sent to

   Agent B (neither during interaction steps nor during end-of-turn memory

   reflection).

2. Bank Integrity: Verify state/bank.json cannot be modified except through

   send_money, rejects overdrafts or negative amounts gracefully without

   crashing the loop, deducts initial before received, and always preserves

   total system money (initial_a + received_a + initial_b + received_b ==

   constant).

3. Ephemeral Turn Log: Verify state/current_turn.json accumulates steps 1..K

   during a turn and is reset to [] at the end of every turn.

4. Rolling Memory Continuity: Verify that on Turn t > 1, the reflection prompt

   includes Turn t-1's memory_*.md content and overwrites memory_*.md cleanly

   at turn end.