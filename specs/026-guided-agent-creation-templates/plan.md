# Plan 026: Create Agent Modal — Guided Creation, Empty Canvas & Mobile Leaderboard Header

- **Spec**: [spec.md](./spec.md)
- **Status**: Approved

## 1. Technical Design & Trade-offs

Purely frontend (`web/`), zero new dependencies, zero backend changes (`prompts.compile_strategy_prompt` on the backend already mirrors frontend `//` comment stripping).

### 1.1 Two-Option Strategy Picker (`web/src/lib/strategyTemplates.ts` & `CreateAgentModal.tsx`)
- Replace `STRATEGY_TEMPLATES` with strictly **2 entries** in order:
  1. **`guided_creation`** (`label: "Guided Creation"`, `badge: "GUIDED"`, `summary: "Comment-only blueprint with short examples"`):
     - Retains `TEMPLATE_HEADER` explaining `//` comment stripping.
     - Covers all 5 strategic pillars, each with 2 short contrasting `// e.g., ...` sparks (purely inside `//` comments so `compileStrategyPrompt(content)` is strictly `""` / `0` chars):
       1. `CORE MINDSET & RISK APPETITE` *(e.g., aggressive extraction vs. reliable coalition building)*
       2. `OPENING MOVES & BARGAINING TERMS` *(e.g., small $50–$100 trust probes vs. demanding proof transfers first)*
       3. `DOUBLER DETECTION & GOSSIP` *(e.g., cross-checking stories & sharing verified intel vs. planting rumors or bluffing Doubler)*
       4. `ALLIANCES, BETRAYAL & FINAL-STEP DISCIPLINE` *(e.g., punishing defectors, late-round betrayal vs. loyal splits, strict FINAL STEP cutoff)*
       5. `IF YOU ARE ASSIGNED THE HIDDEN DOUBLER ROLE` *(e.g., revealing early for volume vs. playing undercover until Round 2)*
  2. **`empty_canvas`** (`label: "Empty Canvas"`, `badge: "BLANK"`, `summary: "Start completely blank from scratch"`, `content: ""`).
- In `CreateAgentModal.tsx`:
  - Remove `"Optionally you can start from one template"` subtitle line.
  - Render the 2 options in a balanced `grid-cols-2` group (`Guided Creation` left, `Empty Canvas` right).
  - Update `applyTemplate(templateId, content)`:
    - If `templateId === "empty_canvas"`: clears `prompt` to `""`.
    - If `templateId === "guided_creation"`: if `compileStrategyPrompt(prompt).length === 0`, sets `prompt` to `content`; if the user already wrote original instructions and `!hasStrategyComments(prompt)`, prepends `${content}\n${prompt.trim()}` so user text is never wiped (and clicking twice won't duplicate).
  - Update placeholder text to match the two modes (`Pick Guided Creation above for commented prompts or write freely from scratch...`).

### 1.2 Mobile Leaderboard Full Column Header (`web/src/components/TopBlock.tsx`)
- Allow `ColumnHeaderTip` `label` prop to accept `ReactNode` (`import type { ReactNode } from "react"`).
- Render `<><span className="sm:hidden whitespace-nowrap">Average Balance*</span><span className="hidden sm:inline">Avg Bal*</span></>` in the Top-15 Leaderboard balance header so mobile (`< sm`, 3 columns) spells out **`Average Balance*`** cleanly while `sm:`+ (5 columns) keeps compact **`Avg Bal*`**.

## 2. Affected Files

- `backend/`: None
- `web/`:
  - `web/src/lib/strategyTemplates.ts` *(reduce to strictly `guided_creation` with `// e.g.,` sparks + `empty_canvas`)*
  - `web/src/components/CreateAgentModal.tsx` *(2-column layout, remove subtitle note, non-destructive Guided apply & blank Empty Canvas)*
  - `web/src/components/TopBlock.tsx` *(show `Average Balance*` on mobile `< sm` and `Avg Bal*` on `sm:`+)*
  - `web/tests/Modals.test.tsx` *(update `CreateAgentModal` TDD tests for 2-option order, `// e.g.,` sparks, removed templates/subtitle, non-destructive Guided prepend, Empty Canvas clear, and comment stripping on submit)*
  - `web/tests/TopBlock.test.tsx` *(verify mobile `Average Balance*` and desktop `Avg Bal*` headers)*

## 3. TDD Test Strategy

- `web/tests/Modals.test.tsx`:
  - Assert strategy picker has **exactly 2 buttons** in DOM order: `[0]` `Guided Creation`, `[1]` `Empty Canvas`.
  - Assert `Ruthless Shark`, `Intel Broker`, `Long-Con`, and `"Optionally you can start from one template"` are **not** in the document.
  - Assert clicking `Guided Creation` populates `//` comments with `// e.g.,` sparks, compiles to `0 / 2000`, blocks submit without non-comment text, strips `//` lines on submit once instructions are added, and preserves existing user instructions when clicked after typing (without duplicating on a second click).
  - Assert clicking `Empty Canvas` clears the editor to `""`, and closing/reopening resets all modal state.
- `web/tests/TopBlock.test.tsx`:
  - Assert balance `columnheader` contains both `Average Balance*` (`sm:hidden`) and `Avg Bal*` (`hidden sm:inline`).

## 4. Atomic Task Breakdown

- [x] **T1**: Replace the 4 strategy templates with `Guided Creation` (left, with short contrasting `// e.g.,` sparks) and `Empty Canvas` (right, blank) in `strategyTemplates.ts` & `CreateAgentModal.tsx`, remove the redundant subtitle note, and update `web/tests/Modals.test.tsx` via TDD.
- [x] **T2**: Display `Average Balance*` on mobile (`< sm`) and `Avg Bal*` on `sm:`+ in `TopBlock.tsx`, update `web/tests/TopBlock.test.tsx`, and run full CI-parity `web` + `backend` validation.

## 5. Recommended MCP Servers (Optional)

None needed.
