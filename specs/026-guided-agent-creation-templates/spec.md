# Spec 026: Create Agent Modal — Guided Creation & Empty Canvas Only

- **Status**: In Progress
- **Branch**: `feat/026-guided-agent-creation-templates`
- **Owner**: DarielPereira

## 1. Goal & Problem Statement

Currently, `CreateAgentModal.tsx` offers four strategy templates (`Free Creation`, `Ruthless Shark`, `Intel Broker`, `Long-Con`) under a subtitle reading *"Optionally you can start from one template"*. Providing three pre-written, ready-to-deploy persona templates risks filling the Arena pool with identical copy-pasted agents instead of original player strategies.

This spec replaces the four-template picker with strictly **two clean starting modes**—**`Guided Creation`** (placed on the **left** so visitors naturally explore guidance first) and **`Empty Canvas`** (placed on the **right**)—and removes the *"Optionally you can start from one template"* note. `Guided Creation` provides a structured `//`-comment outline enriched with short, contrasting `// e.g., ...` sparks across each strategic dimension, inspiring original designs without providing copy-pasteable prompts.

## 2. User Stories & Acceptance Criteria

- [ ] **AC-1 (Two-Option Picker Ordered Guided Left / Empty Right)**:
  - `STRATEGY_TEMPLATES` in `web/src/lib/strategyTemplates.ts` contains **exactly 2 entries** in order:
    1. **`Guided Creation`** (left, badge `GUIDED`): comment-only `//` outline covering all 5 core strategic dimensions (Core Mindset & Risk, Opening Moves & Bargaining, Doubler Detection & Gossip, Alliances/Betrayal & Final-Step Discipline, Hidden Doubler Playbook), with **short contrasting `// e.g., ...` sparks** in every section.
    2. **`Empty Canvas`** (right, badge `BLANK`): completely empty content (`""`) for writing freely from scratch.
  - All three full persona templates (`Ruthless Shark`, `Intel Broker`, `Long-Con`) are completely removed.
  - The picker renders as a clean 2-column grid (`grid-cols-2`) with `Guided Creation` on the left and `Empty Canvas` on the right.
- [ ] **AC-2 (Remove Redundant Subtitle Note)**:
  - The subtitle reading `"Optionally you can start from one template"` is removed from `CreateAgentModal.tsx`, leaving the clean `"YOUR AGENT STRATEGY PROMPT"` header (plus `CLEAR` button when non-empty).
- [ ] **AC-3 (Comment-Only Guidance & Non-Destructive Switching)**:
  - Selecting **`Guided Creation`** compiles to `0` characters on its own (`compileStrategyPrompt` strips all `//` lines), preventing accidental deployment of an unedited guide and surfacing the existing inline validation warning if submitted without original instructions.
  - If the user has already typed original non-comment instructions and clicks **`Guided Creation`**, the guide comments are prepended cleanly above their text (when not already present) rather than erasing their work.
  - Selecting **`Empty Canvas`** resets the textarea cleanly to `""`.
  - Closing and reopening the modal resets name, prompt, selection, and error state cleanly.
- [ ] **AC-4 (Mobile Leaderboard Full Column Header — `Average Balance*`)**:
  - In `TopBlock.tsx`, the Top-15 Leaderboard balance column header displays **`Average Balance*`** on mobile (`< sm`, where only 3 columns are shown) while preserving **`Avg Bal*`** on `sm:` and desktop (where all 5 columns fit in the 448px rail).
- [ ] **AC-5 (Tests & Validation)**:
  - `web/tests/Modals.test.tsx` verifies: strictly 2 options in order (`Guided Creation` left, `Empty Canvas` right), absence of removed templates (`Ruthless Shark`, `Intel Broker`, `Long-Con`) and removed subtitle (`Optionally you can start...`), presence of `// e.g.,` sparks inside `Guided Creation` compiling to `0` chars until user instructions are added, non-destructive prepend when user text exists, comment stripping on submit, `Empty Canvas` clearing to `""`, and clean reset on reopen.
  - `web/tests/TopBlock.test.tsx` verifies mobile shows `Average Balance*` (`sm:hidden`) while `sm:`+ shows `Avg Bal*` (`hidden sm:inline`).
  - Full `web/` (`eslint`, `tsc --noEmit`, `vitest run`, `vite build`) and `backend/` (`ruff`, `pytest`) checks pass cleanly.

## 3. Edge Cases & Error Handling

- **Submitting `Guided Creation` without adding real instructions**: `compileStrategyPrompt` yields `""` (`0 / 2000`), submission is blocked, and the inline alert explains that instructions must be written outside `//` comment lines.
- **User writes custom instructions below `//` guidance comments**: Only non-comment lines count toward `maxPromptChars` and only non-comment lines are sent to the backend on submit.
- **Clicking `Guided Creation` twice**: Does not duplicate the `//` guide header/sections.
- **Mobile 360px width**: 2-column picker (`grid-cols-2`) stays balanced and readable with zero horizontal overflow.

## 4. Out of Scope

- Backend prompt compilation changes (`compile_strategy_prompt` in `prompts.py` already mirrors frontend `//` comment stripping).
- Changing agent version editing in `AgentsTab.tsx` (which edits existing agent prompts directly).
- Git history email trace cleanup (operational step before flipping repo public).

## 5. Open Questions

- None — ready for user review and approval.
