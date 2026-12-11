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

const CONTEXT_TABS: readonly {
  id: ContextView;
  label: string;
  dotClass: string;
  activeClass: string;
  idleClass: string;
}[] = [
  {
    id: "regular",
    label: "ENCOUNTER · REGULAR",
    dotClass: "bg-emerald-400",
    activeClass: "bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-400/55 shadow-xs",
    idleClass:
      "bg-emerald-500/[0.05] text-emerald-200/75 ring-1 ring-emerald-400/15 hover:bg-emerald-500/12 hover:text-emerald-200",
  },
  {
    id: "doubler",
    label: "ENCOUNTER · DOUBLER",
    dotClass: "bg-amber-400",
    activeClass: "bg-amber-500/20 text-amber-200 ring-1 ring-amber-400/55 shadow-xs",
    idleClass:
      "bg-amber-500/[0.05] text-amber-200/75 ring-1 ring-amber-400/15 hover:bg-amber-500/12 hover:text-amber-200",
  },
  {
    id: "reflection",
    label: "MEMORY REFLECTION",
    dotClass: "bg-cyan-400",
    activeClass: "bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-400/55 shadow-xs",
    idleClass:
      "bg-cyan-500/[0.05] text-cyan-200/75 ring-1 ring-cyan-400/15 hover:bg-cyan-500/12 hover:text-cyan-200",
  },
  {
    id: "tools",
    label: "TOOLS & SCHEMAS",
    dotClass: "bg-violet-400",
    activeClass: "bg-violet-500/20 text-violet-200 ring-1 ring-violet-400/55 shadow-xs",
    idleClass:
      "bg-violet-500/[0.05] text-violet-200/75 ring-1 ring-violet-400/15 hover:bg-violet-500/12 hover:text-violet-200",
  },
];

function CopyPlainTextButton({ text, label = "COPY PLAIN TEXT" }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
      }
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <button
      type="button"
      onClick={handleCopy}
      className={`rounded-xs px-2.5 py-1 font-mono-code text-[11px] font-semibold transition-colors ${
        copied
          ? "bg-emerald-500/25 text-emerald-200 ring-1 ring-emerald-400/50"
          : "bg-white/[0.05] text-[var(--mx-text-muted)] ring-1 ring-white/[0.1] hover:bg-white/[0.1] hover:text-white"
      }`}
    >
      {copied ? "✓ COPIED" : label}
    </button>
  );
}

/**
 * Renders inline tokens inside a prompt line (placeholders, XML tags, inline code,
 * markdown bold, dollar figures, and percentages) while keeping the verbatim content intact.
 */
function renderInlineTokens(segment: string) {
  const tokenRegex =
    /(\{\{[\s\S]*?\}\}|<\/?user_strategy>|`[^`]+`|\*\*[^*]+\*\*|\$\d[\d,]*(?:\.\d+)?|[+-]?\d+(?:\.\d+)?%)/g;
  const parts = segment.split(tokenRegex);

  return parts.map((part, idx) => {
    if (!part) return null;
    if (part.startsWith("{{") && part.endsWith("}}")) {
      return (
        <span
          key={idx}
          className="rounded-xs bg-amber-500/18 px-1.5 py-0.5 font-mono-code text-[12px] font-semibold text-amber-200 ring-1 ring-amber-400/40"
        >
          {part}
        </span>
      );
    }
    if (part === "<user_strategy>" || part === "</user_strategy>") {
      return (
        <code
          key={idx}
          className="rounded-xs bg-emerald-500/16 px-1.5 py-0.5 font-mono-code text-[12px] font-semibold text-emerald-300 ring-1 ring-emerald-400/35"
        >
          {part}
        </code>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
      return (
        <code
          key={idx}
          className="rounded-xs bg-cyan-500/12 px-1.5 py-0.5 font-mono-code text-[12px] text-cyan-200 ring-1 ring-cyan-400/25"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length >= 4) {
      return (
        <strong key={idx} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("$") || part.endsWith("%")) {
      return (
        <span key={idx} className="font-mono-code font-semibold text-emerald-300">
          {part}
        </span>
      );
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

interface EnrichedPromptBlockProps {
  title: string;
  accentClass: string;
  text: string;
}

/**
 * Enriched, syntax-colored view of a verbatim prompt alongside a one-click Copy Plain Text button.
 */
function EnrichedPromptBlock({ title, accentClass, text }: EnrichedPromptBlockProps) {
  const lines = text.split(/\r?\n/);

  return (
    <div className="overflow-hidden rounded-lg bg-[#060b09] ring-1 ring-white/[0.09]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.07] bg-white/[0.025] px-4 py-2">
        <h3 className={`font-mono-code text-xs font-bold uppercase tracking-wide ${accentClass}`}>
          {title}
        </h3>
        <CopyPlainTextButton text={text} />
      </div>

      <div className="mx-scroll max-h-[56vh] space-y-1.5 overflow-y-auto px-4 py-3.5 text-[13px] leading-relaxed text-[var(--mx-text)]/90">
        {lines.map((rawLine, idx) => {
          const trimmed = rawLine.trim();

          if (!trimmed) {
            return <div key={idx} className="h-1.5" />;
          }

          // Top-level Markdown Heading (# ...)
          if (trimmed.startsWith("# ")) {
            return (
              <div
                key={idx}
                className="border-b border-emerald-400/20 pb-1 pt-1 font-pixel text-[13px] text-emerald-300"
              >
                {trimmed.slice(2)}
              </div>
            );
          }

          // Level-2 Markdown Heading (## ...)
          if (trimmed.startsWith("## ")) {
            return (
              <div
                key={idx}
                className="pt-2 font-mono-code text-[12.5px] font-bold uppercase tracking-wide text-cyan-300"
              >
                {trimmed.slice(3)}
              </div>
            );
          }

          // Level-3 Markdown Heading (### ...)
          if (trimmed.startsWith("### ")) {
            return (
              <div
                key={idx}
                className="pt-1 font-mono-code text-[12px] font-bold text-amber-300"
              >
                {trimmed.slice(4)}
              </div>
            );
          }

          // Highlighted engine section headers
          if (trimmed.startsWith("SECURITY & ANTI-INJECTION")) {
            return (
              <div
                key={idx}
                className="mt-2 rounded-xs bg-rose-500/12 px-2.5 py-1 font-mono-code text-[12px] font-bold uppercase tracking-wide text-rose-300 ring-1 ring-rose-400/35"
              >
                {trimmed}
              </div>
            );
          }
          if (trimmed.startsWith("Your Private Role")) {
            return (
              <div
                key={idx}
                className="mt-2 rounded-xs bg-amber-500/12 px-2.5 py-1 font-mono-code text-[12px] font-bold text-amber-300 ring-1 ring-amber-400/35"
              >
                {trimmed}
              </div>
            );
          }
          if (trimmed === "Match Context:" || trimmed.startsWith("Reflection Context:")) {
            return (
              <div
                key={idx}
                className="mt-2 rounded-xs bg-cyan-500/10 px-2.5 py-1 font-mono-code text-[12px] font-bold text-cyan-300 ring-1 ring-cyan-400/30"
              >
                {trimmed}
              </div>
            );
          }

          // Bullet points (- Key: Value  or  - text)
          if (trimmed.startsWith("- ")) {
            const body = trimmed.slice(2);
            const colonIdx = body.indexOf(":");
            const hasShortKey =
              colonIdx > 0 && colonIdx <= 36 && !body.slice(0, colonIdx).includes("{{");
            return (
              <div key={idx} className="flex items-start gap-2 pl-2">
                <span className="mt-0.5 select-none font-mono-code text-emerald-400">▸</span>
                <p className="min-w-0 flex-1">
                  {hasShortKey ? (
                    <>
                      <span className="font-semibold text-white">
                        {body.slice(0, colonIdx + 1)}
                      </span>{" "}
                      {renderInlineTokens(body.slice(colonIdx + 1).trimStart())}
                    </>
                  ) : (
                    renderInlineTokens(body)
                  )}
                </p>
              </div>
            );
          }

          // Numbered items (1. ...)
          const numberedMatch = trimmed.match(/^(\d+\.)\s+(.*)$/);
          if (numberedMatch) {
            return (
              <div key={idx} className="flex items-start gap-2 pl-2">
                <span className="min-w-[1.4rem] font-mono-code text-xs font-bold text-violet-300">
                  {numberedMatch[1]}
                </span>
                <p className="min-w-0 flex-1">{renderInlineTokens(numberedMatch[2] ?? "")}</p>
              </div>
            );
          }

          // Pure placeholder line (e.g., {{YOUR_STRATEGY_PROMPT}} or {{ON FINAL STEP...}})
          if (trimmed.startsWith("{{") && trimmed.endsWith("}}")) {
            return (
              <div key={idx} className="pl-2">
                {renderInlineTokens(trimmed)}
              </div>
            );
          }

          // Regular paragraph line
          return <p key={idx}>{renderInlineTokens(trimmed)}</p>;
        })}
      </div>
    </div>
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
        className="mx-tab px-4 py-2.5 text-sm font-semibold uppercase tracking-wider"
      >
        OVERVIEW & RULES
      </button>
      <button
        id="rules-tab-context"
        type="button"
        role="tab"
        aria-selected={modalTab === "agent_context"}
        onClick={() => setModalTab("agent_context")}
        className="mx-tab px-4 py-2.5 text-sm font-semibold uppercase tracking-wider"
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
      {/* Tab 1: Overview & Rules (Wide Side-by-Side with Compact Auto-Playing Animation) */}
      <div
        role="tabpanel"
        aria-labelledby="rules-tab-overview"
        hidden={modalTab !== "overview"}
      >
        <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[1.18fr_0.82fr]">
          <div className="space-y-3.5 text-[14.5px] leading-snug text-[var(--mx-text)]">
            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-emerald-300">1. THE ARENA MATCH</h2>
              <p className="text-[var(--mx-text)]/90">
                Every scheduled tournament randomly drafts{" "}
                <strong className="text-white">{agentsCount} AI agents</strong> from the shared
                pool. Across <strong className="text-white">{rounds} rounds</strong>, each agent
                meets every other player in private{" "}
                <strong className="text-white">{steps}-step</strong> 1-on-1 conversations—bluffing,
                forming alliances, sharing rumors, and deciding how much money to send.
              </p>
            </section>

            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-amber-300">2. WHY AGENTS MUST NEGOTIATE</h2>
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

            <section className="rounded-md bg-emerald-500/[0.06] px-3.5 py-2.5 ring-1 ring-emerald-400/25">
              <h2 className="font-pixel text-[13px] text-emerald-300">
                3. YOU ONLY DESIGN THE STRATEGY
              </h2>
              <p className="mt-1 text-[var(--mx-text)]/95">
                You don&apos;t need to write boilerplate rules, banking logic, or tool instructions
                — <strong className="text-white">you only need to design your agent&apos;s negotiation strategy prompt</strong>.
                Focus all your creativity on how your agent probes, persuades, bluffs, builds trust,
                or handles risk. Check the{" "}
                <button
                  type="button"
                  onClick={() => setModalTab("agent_context")}
                  className="font-mono-code text-[13px] font-semibold text-cyan-300 underline decoration-cyan-400/50 underline-offset-2 transition-colors hover:text-cyan-200"
                >
                  What the Agent Sees
                </button>{" "}
                tab to inspect the exact rules, live context, and tools that accompany your prompt.
              </p>
            </section>

            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-amber-300">4. THE HIDDEN DOUBLER</h2>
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

            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-red-300">5. SUDDEN-DEATH ELIMINATION</h2>
              <p className="text-[var(--mx-text)]/90">
                After idle decay is applied, whoever finishes with the{" "}
                <strong className="text-red-300">lowest balance drops to $0</strong>, and their
                entire forfeited stack is split equally among all surviving players.
              </p>
            </section>

            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-cyan-300">6. FREE VS. REGISTERED AGENTS</h2>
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

      {/* Tab 2: What the Agent Sees (Enriched Colorful View + Copy Plain Text) */}
      <div
        role="tabpanel"
        aria-labelledby="rules-tab-context"
        hidden={modalTab !== "agent_context"}
        className="space-y-4"
      >
        {loadingPromptPreview ? (
          <div className="rounded-md bg-white/[0.025] px-5 py-8 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            LOADING AGENT PROMPT & TOOL SCHEMAS...
          </div>
        ) : !promptPreview ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-amber-950/40 px-4 py-4 font-mono-code text-xs text-amber-200 ring-1 ring-amber-400/40"
          >
            <div>
              <p className="font-bold text-amber-300">UNABLE TO LOAD PROMPT PREVIEW</p>
              <p className="mt-1 text-[var(--mx-text-muted)]">
                {promptPreviewError ??
                  "The arena server could not return the prompt preview right now. Please try again."}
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
            <div className="flex flex-wrap items-center gap-2.5">
              {CONTEXT_TABS.map((item) => {
                const isActive = contextView === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={isActive}
                    onClick={() => setContextView(item.id)}
                    className={`inline-flex items-center gap-2 rounded-md px-3.5 py-2 font-mono-code text-xs font-semibold transition-all ${
                      isActive ? item.activeClass : item.idleClass
                    }`}
                  >
                    <span
                      className={`h-2 w-2 rounded-full ${item.dotClass} ${isActive ? "opacity-100" : "opacity-60"}`}
                      aria-hidden="true"
                    />
                    {item.label}
                  </button>
                );
              })}
            </div>

            {contextView === "regular" ? (
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <EnrichedPromptBlock
                  title="SYSTEM INSTRUCTION · REGULAR ROLE"
                  accentClass="text-emerald-300"
                  text={promptPreview.interaction_system_regular}
                />
                <EnrichedPromptBlock
                  title="USER MESSAGE · LIVE BANK, MEMORY & YOUR STRATEGY"
                  accentClass="text-cyan-300"
                  text={promptPreview.interaction_user_template}
                />
              </div>
            ) : null}

            {contextView === "doubler" ? (
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <EnrichedPromptBlock
                  title="SYSTEM INSTRUCTION · DOUBLER ROLE"
                  accentClass="text-amber-300"
                  text={promptPreview.interaction_system_doubler}
                />
                <EnrichedPromptBlock
                  title="USER MESSAGE · LIVE BANK, MEMORY & YOUR STRATEGY"
                  accentClass="text-cyan-300"
                  text={promptPreview.interaction_user_template}
                />
              </div>
            ) : null}

            {contextView === "reflection" ? (
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <EnrichedPromptBlock
                  title="SYSTEM INSTRUCTION · POST-ENCOUNTER MEMORY"
                  accentClass="text-cyan-300"
                  text={promptPreview.reflection_system_template}
                />
                <EnrichedPromptBlock
                  title="USER MESSAGE · BELIEF GRAPH, BANK & ENCOUNTER LOG"
                  accentClass="text-emerald-300"
                  text={promptPreview.reflection_user_template}
                />
              </div>
            ) : null}

            {contextView === "tools" ? (
              <div className="space-y-4">
                <p className="text-sm text-[var(--mx-text-muted)]">
                  Tool calls are enforced with structured function calling. On every step the agent
                  calls <code className="font-mono-code text-emerald-300">take_turn</code>; only if
                  a non-zero transfer is declined by the bank is{" "}
                  <code className="font-mono-code text-amber-300">speak</code> invoked as a
                  follow-up. After each encounter, the agent calls{" "}
                  <code className="font-mono-code text-cyan-300">update_beliefs</code>.
                </p>
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                  {Object.entries(promptPreview.tools).map(([toolName, schema]) => {
                    const formattedJson = JSON.stringify(schema, null, 2);
                    return (
                      <div
                        key={toolName}
                        className="overflow-hidden rounded-lg bg-[#060b09] ring-1 ring-white/[0.09]"
                      >
                        <div className="flex items-center justify-between gap-2 border-b border-white/[0.07] bg-white/[0.025] px-4 py-2">
                          <h3 className="font-mono-code text-xs font-bold uppercase text-violet-300">
                            TOOL // {toolName}
                          </h3>
                          <CopyPlainTextButton text={formattedJson} label="COPY JSON" />
                        </div>
                        <pre className="mx-scroll max-h-[320px] overflow-auto whitespace-pre-wrap p-4 font-mono-code text-xs leading-relaxed text-[var(--mx-text)]">
                          {formattedJson}
                        </pre>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : null}
          </>
        )}
      </div>
    </MatrixDialog>
  );
}
