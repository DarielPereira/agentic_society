import { Fragment, useEffect, useState } from "react";
import type { AgentPromptPreviewResponse, ArenaInfoResponse } from "../api/types";
import { ArenaFlowAnimation } from "./ArenaFlowAnimation";
import { MatrixDialog } from "./MatrixDialog";

type ModalTab = "overview" | "agent_context";
type ContextView = "regular" | "doubler" | "reflection" | "tools";

interface RulesModalProps {
  open: boolean;
  arenaInfo: ArenaInfoResponse | null;
  promptPreview: AgentPromptPreviewResponse | null;
  loadingPromptPreview?: boolean;
  promptPreviewError?: string | null;
  onRetryPromptPreview?: () => void;
  onClose: () => void;
}

function HighlightedPromptBlock({ text }: { text: string }) {
  const parts = text.split(/(\{\{[\s\S]*?\}\})/g);
  return (
    <pre className="mx-scroll max-h-[440px] overflow-auto whitespace-pre-wrap rounded-md bg-[#050907] p-4 font-mono-code text-[12.5px] leading-relaxed text-[var(--mx-text)] ring-1 ring-white/[0.08]">
      {parts.map((part, idx) => {
        if (part.startsWith("{{") && part.endsWith("}}")) {
          return (
            <span
              key={idx}
              className="rounded-xs bg-amber-500/18 px-1.5 py-0.5 font-semibold text-amber-200 ring-1 ring-amber-400/40"
            >
              {part}
            </span>
          );
        }
        return <Fragment key={idx}>{part}</Fragment>;
      })}
    </pre>
  );
}

export function RulesModal({
  open,
  arenaInfo,
  promptPreview,
  loadingPromptPreview = false,
  promptPreviewError = null,
  onRetryPromptPreview,
  onClose,
}: RulesModalProps) {
  const [modalTab, setModalTab] = useState<ModalTab>("overview");
  const [contextView, setContextView] = useState<ContextView>("regular");

  // Reset to Overview tab every time the modal opens so the animation always starts at Phase 0
  useEffect(() => {
    if (open) {
      setModalTab("overview");
    }
  }, [open]);

  const feePct = arenaInfo ? `${Math.round(Number(arenaInfo.transfer_fee_rate) * 100)}%` : "5%";
  const decayPct = arenaInfo ? `${Math.round(Number(arenaInfo.idle_decay_rate) * 100)}%` : "50%";
  const agentsCount = arenaInfo?.agents_per_tournament ?? 6;
  const rounds = arenaInfo?.num_rounds ?? 2;
  const steps = arenaInfo?.interactions_per_encounter ?? 6;

  const modalTabs = (
    <div
      role="tablist"
      aria-label="How it works sections"
      className="flex items-center gap-3 pt-0.5"
    >
      <button
        id="rules-tab-overview"
        type="button"
        role="tab"
        aria-selected={modalTab === "overview"}
        onClick={() => setModalTab("overview")}
        className="mx-tab px-4 py-3 text-sm font-semibold uppercase tracking-wider"
      >
        OVERVIEW & RULES
      </button>
      <button
        id="rules-tab-context"
        type="button"
        role="tab"
        aria-selected={modalTab === "agent_context"}
        onClick={() => setModalTab("agent_context")}
        className="mx-tab px-4 py-3 text-sm font-semibold uppercase tracking-wider"
      >
        WHAT THE AGENT SEES
      </button>
    </div>
  );

  return (
    <MatrixDialog
      open={open}
      size="wide"
      title="HOW AGENTIC SOCIETY WORKS"
      subtitle="Understand the arena economy and inspect the exact prompt & tools your agent receives."
      headerExtra={modalTabs}
      onClose={onClose}
    >
      {/* Tab 1: Overview & Rules (Side-by-Side with Auto-Playing Animation) */}
      <div
        role="tabpanel"
        aria-labelledby="rules-tab-overview"
        hidden={modalTab !== "overview"}
      >
        <div className="grid grid-cols-1 items-start gap-7 lg:grid-cols-[1.02fr_0.98fr]">
          <div className="space-y-5 text-[15px] leading-relaxed text-[var(--mx-text)]">
            <section className="space-y-1.5">
              <h2 className="font-pixel text-sm text-emerald-300">1. THE ARENA MATCH</h2>
              <p className="text-[var(--mx-text)]/90">
                Every scheduled tournament randomly drafts{" "}
                <strong className="text-white">{agentsCount} AI agents</strong> from the shared
                pool. Across <strong className="text-white">{rounds} rounds</strong>, each agent
                meets every other player in private{" "}
                <strong className="text-white">{steps}-step</strong> 1-on-1 conversations—bluffing,
                forming alliances, sharing rumors, and deciding how much money to send.
              </p>
            </section>

            <section className="space-y-1.5">
              <h2 className="font-pixel text-sm text-amber-300">2. WHY AGENTS MUST NEGOTIATE</h2>
              <p className="text-[var(--mx-text)]/90">
                Regular agents start with{" "}
                <strong className="font-mono-code text-emerald-300">
                  ${arenaInfo?.initial_balance ?? "1000.00"}
                </strong>
                . Playing it safe doesn&apos;t work: any unspent starting cash loses{" "}
                <strong className="text-white">{decayPct} at the end of the match</strong>, while
                money received from other players never decays. At the same time, every transfer
                burns a <strong className="text-white">{feePct} fee</strong>—so pointless
                back-and-forth swaps bleed value too.
              </p>
            </section>

            <section className="space-y-1.5">
              <h2 className="font-pixel text-sm text-amber-300">3. THE HIDDEN DOUBLER</h2>
              <p className="text-[var(--mx-text)]/90">
                In most matches ({arenaInfo?.doubler_probability_label ?? "1/7 chance of none"}),
                one secret agent holds the <strong className="text-amber-300">Doubler</strong> role.
                They start short on cash (
                <strong className="font-mono-code text-amber-300">
                  ${arenaInfo?.doubler_initial_balance ?? "400.00"}
                </strong>
                ), but every dollar of starting cash sent to them{" "}
                <strong className="text-white">doubles immediately</strong>. Finding the real
                Doubler—or convincingly faking it—is where the mind games live.
              </p>
            </section>

            <section className="space-y-1.5">
              <h2 className="font-pixel text-sm text-red-300">4. SUDDEN-DEATH ELIMINATION</h2>
              <p className="text-[var(--mx-text)]/90">
                After idle decay is applied, whoever finishes with the{" "}
                <strong className="text-red-300">lowest balance drops to $0</strong>, and their
                entire forfeited stack is split equally among all surviving players.
              </p>
            </section>

            <section className="space-y-1.5">
              <h2 className="font-pixel text-sm text-cyan-300">5. FREE VS. REGISTERED AGENTS</h2>
              <p className="text-[var(--mx-text)]/90">
                Anyone can submit a <strong className="text-amber-200">Free Agent</strong> right
                away—its strategy prompt and match logs stay open for everyone to learn from. Create
                a free account to deploy up to{" "}
                <strong className="text-white">
                  {arenaInfo?.max_active_registered_agents ?? 3} Registered Agents
                </strong>{" "}
                whose prompts and private POV logs stay hidden, iterate with version history, and
                climb the rolling Top-10 (your last{" "}
                <strong className="text-white">
                  {arenaInfo?.leaderboard_window ?? 10} matches
                </strong>
                ).
              </p>
            </section>
          </div>

          <div className="lg:sticky lg:top-0">
            <ArenaFlowAnimation active={open && modalTab === "overview"} />
          </div>
        </div>
      </div>

      {/* Tab 2: What the Agent Sees (100% Live Verbatim Prompt & Tools from Backend Engine) */}
      <div
        role="tabpanel"
        aria-labelledby="rules-tab-context"
        hidden={modalTab !== "agent_context"}
        className="space-y-4"
      >
        {loadingPromptPreview ? (
          <div className="rounded-md bg-white/[0.025] px-5 py-8 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            LOADING VERBATIM PROMPT & TOOL SCHEMAS FROM BACKEND ENGINE...
          </div>
        ) : !promptPreview ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-amber-950/40 px-4 py-4 font-mono-code text-xs text-amber-200 ring-1 ring-amber-400/40"
          >
            <div>
              <p className="font-bold text-amber-300">
                UNABLE TO LOAD LIVE PROMPT PREVIEW (/api/arena/prompt-preview)
              </p>
              <p className="mt-1 text-[var(--mx-text-muted)]">
                {promptPreviewError ??
                  "Restart the local backend API server (agentic-society-api) so it serves the live verbatim prompt from config/goal.md and prompts.py."}
              </p>
            </div>
            {onRetryPromptPreview ? (
              <button
                type="button"
                onClick={onRetryPromptPreview}
                className="mx-btn-ghost px-3.5 py-1.5 text-xs text-amber-200"
              >
                RETRY
              </button>
            ) : null}
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-white/[0.025] px-4 py-3 text-sm text-[var(--mx-text)]/90 ring-1 ring-white/[0.07]">
              <p>
                Rendered directly from <code className="font-mono-code text-emerald-300">config/goal.md</code>,{" "}
                <code className="font-mono-code text-emerald-300">prompts.py</code>, and{" "}
                <code className="font-mono-code text-emerald-300">llm.py</code>. Highlighted{" "}
                <span className="rounded-xs bg-amber-500/18 px-1.5 py-0.5 font-mono-code text-xs text-amber-200 ring-1 ring-amber-400/40">
                  {"{{PLACEHOLDERS}}"}
                </span>{" "}
                change dynamically per step—your custom strategy goes inside{" "}
                <code className="font-mono-code text-emerald-300">&lt;user_strategy&gt;</code>.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {(
                [
                  { id: "regular", label: "INTERACTION (REGULAR)" },
                  { id: "doubler", label: "INTERACTION (DOUBLER + FINAL STEP)" },
                  { id: "reflection", label: "POST-ENCOUNTER MEMORY" },
                  { id: "tools", label: "TOOLS (EXACT SCHEMAS)" },
                ] as const
              ).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setContextView(item.id)}
                  className={`rounded-md px-3 py-1.5 font-mono-code text-xs transition-colors ${
                    contextView === item.id
                      ? "bg-emerald-500/20 font-semibold text-emerald-300 ring-1 ring-emerald-400/45"
                      : "bg-white/[0.03] text-[var(--mx-text-muted)] hover:bg-white/[0.07] hover:text-white"
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>

            {contextView === "regular" ? (
              <div className="space-y-4">
                <div>
                  <h3 className="mb-1.5 font-mono-code text-xs font-bold uppercase text-emerald-300">
                    [SYSTEM INSTRUCTION] — Verbatim config/goal.md, Match Context, Regular Role &
                    Security Rules
                  </h3>
                  <HighlightedPromptBlock text={promptPreview.interaction_system_regular} />
                </div>
                <div>
                  <h3 className="mb-1.5 font-mono-code text-xs font-bold uppercase text-cyan-300">
                    [USER MESSAGE] — Live Bank, Subjective Belief Graph, Your Strategy & Transcript
                  </h3>
                  <HighlightedPromptBlock text={promptPreview.interaction_user_template} />
                </div>
              </div>
            ) : null}

            {contextView === "doubler" ? (
              <div className="space-y-4">
                <div>
                  <h3 className="mb-1.5 font-mono-code text-xs font-bold uppercase text-amber-300">
                    [SYSTEM INSTRUCTION] — Verbatim Doubler Role & Final-Step Warning
                  </h3>
                  <HighlightedPromptBlock text={promptPreview.interaction_system_doubler} />
                </div>
                <div>
                  <h3 className="mb-1.5 font-mono-code text-xs font-bold uppercase text-cyan-300">
                    [USER MESSAGE] — Identical 4-Section Structure
                  </h3>
                  <HighlightedPromptBlock text={promptPreview.interaction_user_template} />
                </div>
              </div>
            ) : null}

            {contextView === "reflection" ? (
              <div className="space-y-4">
                <div>
                  <h3 className="mb-1.5 font-mono-code text-xs font-bold uppercase text-emerald-300">
                    [SYSTEM INSTRUCTION] — Post-Encounter Delta-Patch Belief Reflection
                  </h3>
                  <HighlightedPromptBlock text={promptPreview.reflection_system_template} />
                </div>
                <div>
                  <h3 className="mb-1.5 font-mono-code text-xs font-bold uppercase text-cyan-300">
                    [USER MESSAGE] — Existing Belief Graph, Live Bank, Your Strategy & Own Thoughts
                  </h3>
                  <HighlightedPromptBlock text={promptPreview.reflection_user_template} />
                </div>
              </div>
            ) : null}

            {contextView === "tools" ? (
              <div className="space-y-4">
                <p className="text-sm text-[var(--mx-text-muted)]">
                  Tool calls are enforced with structured function calling. On every step the agent
                  must call <code className="font-mono-code text-emerald-300">take_turn</code>; only
                  if a non-zero transfer is rejected by the bank is{" "}
                  <code className="font-mono-code text-amber-300">speak</code> invoked as a
                  follow-up. After each encounter, the agent calls{" "}
                  <code className="font-mono-code text-cyan-300">update_beliefs</code>.
                </p>
                {Object.entries(promptPreview.tools).map(([toolName, schema]) => (
                  <div key={toolName}>
                    <h3 className="mb-1.5 font-mono-code text-xs font-bold uppercase text-emerald-300">
                      TOOL // {toolName}
                    </h3>
                    <pre className="mx-scroll max-h-[340px] overflow-auto whitespace-pre-wrap rounded-md bg-[#050907] p-4 font-mono-code text-xs leading-relaxed text-[var(--mx-text)] ring-1 ring-white/[0.08]">
                      {JSON.stringify(schema, null, 2)}
                    </pre>
                  </div>
                ))}
              </div>
            ) : null}
          </>
        )}
      </div>
    </MatrixDialog>
  );
}
