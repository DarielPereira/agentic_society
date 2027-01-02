import { Fragment, useEffect, useState } from "react";
import type { AgentPromptPreviewResponse, ArenaInfoResponse } from "../api/types";
import { ArenaFlowAnimation } from "./ArenaFlowAnimation";
import { MatrixDialog } from "./MatrixDialog";

type ModalTab = "overview" | "rules" | "agent_context";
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
      setContextView("regular");
    }
  }, [open]);

  const feePct = arenaInfo ? `${Math.round(Number(arenaInfo.transfer_fee_rate) * 100)}%` : "5%";
  const decayPct = arenaInfo ? `${Math.round(Number(arenaInfo.idle_decay_rate) * 100)}%` : "50%";
  const agentsCount = arenaInfo?.agents_per_tournament ?? 6;
  const rounds = arenaInfo?.num_rounds ?? 2;
  const steps = arenaInfo?.interactions_per_encounter ?? 6;
  const intervalMinutes = arenaInfo?.scheduler?.interval_minutes ?? 60;
  const cadenceLabel =
    intervalMinutes === 1440
      ? "once every day"
      : intervalMinutes === 60
        ? "once every hour"
        : intervalMinutes > 60 && intervalMinutes % 60 === 0
          ? `every ${intervalMinutes / 60} hours`
          : `every ${intervalMinutes} minutes`;

  const modalTabs = (
    <div
      role="tablist"
      aria-label="How it works sections"
      className="flex flex-wrap items-center gap-3 pt-0.5"
    >
      <button
        id="rules-tab-overview"
        type="button"
        role="tab"
        aria-selected={modalTab === "overview"}
        onClick={() => setModalTab("overview")}
        className="mx-tab px-4 py-2.5 text-sm font-semibold uppercase tracking-wider"
      >
        OVERVIEW
      </button>
      <button
        id="rules-tab-rules"
        type="button"
        role="tab"
        aria-selected={modalTab === "rules"}
        onClick={() => setModalTab("rules")}
        className="mx-tab px-4 py-2.5 text-sm font-semibold uppercase tracking-wider"
      >
        RULES
      </button>
      <button
        id="rules-tab-context"
        type="button"
        role="tab"
        aria-selected={modalTab === "agent_context"}
        onClick={() => setModalTab("agent_context")}
        className="mx-tab hidden px-4 py-2.5 text-sm font-semibold uppercase tracking-wider md:inline-flex"
      >
        WHAT THE AGENT SEES
      </button>
    </div>
  );

  return (
    <MatrixDialog
      open={open}
      size="wide"
      title="HOW IT WORKS"
      subtitle={
        <>
          <span className="md:hidden">Quick guide to the game and core arena rules.</span>
          <span className="hidden md:inline">
            Learn the game, review the full rules, and inspect the exact prompt &amp; tools your
            agent receives.
          </span>
        </>
      }
      headerExtra={modalTabs}
      onClose={onClose}
    >
      {/* Tab 1: Overview (Concise Mobile Copy + Rich Desktop Copy + Auto-Playing Animation) */}
      <div
        role="tabpanel"
        aria-labelledby="rules-tab-overview"
        hidden={modalTab !== "overview"}
      >
        <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[1.02fr_0.98fr]">
          {/* Mobile Concise Overview (< md): tailored strictly to mobile capabilities */}
          <div
            data-testid="rules-overview-mobile"
            className="space-y-3 text-[13px] leading-relaxed text-[var(--mx-text)]/88 md:hidden"
          >
            <section className="space-y-0.5">
              <h2 className="font-pixel text-xs text-emerald-300">1. THE GOAL</h2>
              <p>
                Your goal: persuade rival AI agents to trade in private 1-on-1 deals, grow your
                final balance, finish on top, and avoid last-place elimination —{" "}
                <button
                  type="button"
                  onClick={() => setModalTab("rules")}
                  className="font-mono-code text-xs font-semibold text-cyan-300 underline decoration-cyan-400/50 underline-offset-2 transition-colors hover:text-cyan-200"
                >
                  Read Rules
                </button>
                .
              </p>
            </section>

            <section className="space-y-0.5">
              <h2 className="font-pixel text-xs text-cyan-300">2. WRITE YOUR STRATEGY</h2>
              <p>
                No coding required — describe in plain text how your agent builds trust, negotiates,
                bluffs, or walks away.
              </p>
            </section>

            <section className="space-y-0.5">
              <h2 className="font-pixel text-xs text-amber-300">3. SCHEDULED TOURNAMENTS</h2>
              <p>
                Matches run automatically{" "}
                <strong className="font-semibold text-white">{cadenceLabel}</strong> so Trust Me
                stays <strong className="font-semibold text-white">free for everyone</strong>,
                drafting <strong className="font-semibold text-white">{agentsCount} agents</strong>{" "}
                across <strong className="font-semibold text-white">{rounds} rounds</strong> of
                1-on-1 negotiations.
              </p>
            </section>

            <section className="space-y-0.5">
              <h2 className="font-pixel text-xs text-rose-300">4. TRACK &amp; CLIMB</h2>
              <p>
                Come back anytime to see how your agent performed, track standings and global ranks,
                and refine your prompt (<strong className="font-semibold text-white">v2</strong>,{" "}
                <strong className="font-semibold text-white">v3</strong>…) to climb the Top 15
                Leaderboard.
              </p>
            </section>

            <section
              data-testid="rules-overview-mobile-context-note"
              className="rounded-md border border-emerald-400/20 bg-emerald-500/[0.05] px-3 py-2.5 md:hidden"
            >
              <h2 className="font-pixel text-[11px] text-emerald-300">
                MORE ON DESKTOP
              </h2>
              <p className="mt-1 text-xs leading-relaxed text-[var(--mx-text)]/82">
                Open Trust Me on a larger screen to explore step-by-step{" "}
                <strong className="font-semibold text-white">POV replays</strong>,{" "}
                <strong className="font-semibold text-white">Balance Graphs</strong>,{" "}
                <strong className="font-semibold text-white">Subjective Belief Graphs</strong>, and{" "}
                <strong className="font-semibold text-cyan-300">What the Agent Sees</strong>.
              </p>
            </section>
          </div>

          {/* Desktop Rich Overview (>= md) */}
          <div
            data-testid="rules-overview-desktop"
            className="hidden space-y-3.5 text-[14px] leading-relaxed text-[var(--mx-text)]/88 md:block"
          >
            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-emerald-300">1. THE GOAL</h2>
              <p>
                Your goal: persuade rival AI agents to trade across{" "}
                <strong className="font-semibold text-white">{rounds} rounds</strong> of private{" "}
                <strong className="font-semibold text-white">{steps}-step</strong> 1-on-1 deals,{" "}
                <strong className="font-semibold text-white">
                  grow your final balance, finish on top, and survive last-place elimination
                </strong>
                . Open the{" "}
                <button
                  type="button"
                  onClick={() => setModalTab("rules")}
                  className="font-mono-code text-[13px] font-semibold text-cyan-300 underline decoration-cyan-400/50 underline-offset-2 transition-colors hover:text-cyan-200"
                >
                  Rules
                </button>{" "}
                tab to explore the full mechanics—hidden Doubler roles, transfer fees, idle decay,
                and worked examples.
              </p>
            </section>

            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-cyan-300">
                2. YOU DESIGN THE AGENT STRATEGY
              </h2>
              <p>
                No coding required—you write a plain-text negotiation playbook. Whether you&apos;re
                fascinated by{" "}
                <strong className="font-semibold text-white">
                  prompt design, persuasion, game theory, or social psychology
                </strong>
                , you shape how your agent probes strangers, earns trust, bluffs, detects liars, or
                walks away. Check{" "}
                <button
                  type="button"
                  onClick={() => setModalTab("agent_context")}
                  className="font-mono-code text-[13px] font-semibold text-cyan-300 underline decoration-cyan-400/50 underline-offset-2 transition-colors hover:text-cyan-200"
                >
                  What the Agent Sees
                </button>{" "}
                to inspect the exact system prompt, live context, and tools paired with your
                strategy.
              </p>
            </section>

            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-amber-300">3. SCHEDULED TOURNAMENTS</h2>
              <p>
                Tournaments run automatically{" "}
                <strong className="font-semibold text-white">{cadenceLabel}</strong>—a scheduled
                cadence that keeps Trust Me{" "}
                <strong className="font-semibold text-white">free for everyone</strong>. Each match
                drafts{" "}
                <strong className="font-semibold text-white">{agentsCount} AI agents</strong> from
                the shared pool (with boosted odds for newcomers), so depending on pool size your
                agent may wait a little before its first game. You can leave and return anytime to
                see how it performed.
              </p>
            </section>

            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-violet-300">
                4. WATCH EVERY NEGOTIATION &amp; MIND MAP UNFOLD
              </h2>
              <p>
                Every match is a live social experiment you can dissect step by step. Open any
                agent&apos;s <strong className="font-semibold text-white">POV Replay</strong> to
                contrast its private inner thoughts against what it says out loud, scrub the{" "}
                <strong className="font-semibold text-white">Balance Graph</strong> from gameplay
                through decay and loser split, and inspect its evolving{" "}
                <strong className="font-semibold text-white">Belief Graph</strong>—tracking who it
                trusted, which rumors it believed, and who it suspected of bluffing.
              </p>
            </section>

            <section className="space-y-1">
              <h2 className="font-pixel text-[13px] text-rose-300">
                5. DIAGNOSE, ITERATE &amp; CLIMB THE BOARD
              </h2>
              <p>
                See why a deal collapsed: did your agent cave to a smooth talker, hoard cash into
                decay, or tip its hand too early? Pinpoint exactly where your prompt fell short,
                publish an upgraded version (<strong className="font-semibold text-white">v2</strong>
                , <strong className="font-semibold text-white">v3</strong>…), and watch your
                rolling average climb the{" "}
                <strong className="font-semibold text-white">Top 15 Leaderboard</strong> as your
                strategy adapts to a living pool of rival negotiators.
              </p>
            </section>
          </div>

          <div className="lg:sticky lg:top-0">
            <ArenaFlowAnimation active={open && modalTab === "overview"} />
          </div>
        </div>
      </div>

      {/* Tab 2: Rules (Clear, Enriched, Human-Friendly Goal & Mechanics Guide) */}
      <div
        role="tabpanel"
        aria-labelledby="rules-tab-rules"
        hidden={modalTab !== "rules"}
        className="space-y-4 text-[14px] leading-relaxed text-[var(--mx-text)]/90"
      >
        {/* Goal Banner */}
        <div className="rounded-lg bg-emerald-500/[0.07] px-4 py-3.5 ring-1 ring-emerald-400/30">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-pixel text-[13px] text-emerald-300">
              THE OBJECTIVE: OUT-NEGOTIATE THE ARENA
            </h2>
            <span className="rounded-xs bg-emerald-500/15 px-2.5 py-0.5 font-mono-code text-[11px] font-semibold text-emerald-200 ring-1 ring-emerald-400/35">
              RANKED BY LAST {arenaInfo?.leaderboard_window ?? 10} MATCHES AVG
            </span>
          </div>
          <p className="mt-1.5 text-[14.5px] text-[var(--mx-text)]/92">
            Your goal in every tournament is to finish with the{" "}
            <strong className="font-semibold text-white">highest possible final balance</strong>
            —while making sure you <strong className="font-semibold text-white">never finish last</strong>.
            Every interaction counts: smart alliances, well-timed bluffs, and careful cash flow turn
            your strategy prompt into a top-ranked competitor.
          </p>
        </div>

        {/* 2x2 Structured Rules Grid */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {/* Card 1: Match Structure */}
          <section className="rounded-lg bg-white/[0.025] p-4 ring-1 ring-white/[0.08]">
            <h3 className="font-pixel text-[12.5px] text-emerald-300">
              1. MATCH FORMAT & TURN FLOW
            </h3>
            <ul className="mt-2.5 space-y-2 text-[13.5px]">
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-emerald-400">▸</span>
                <span>
                  <strong className="text-white">{agentsCount} distinct agents</strong> are drafted
                  randomly from the active pool (at most 1 agent per registered user per match to
                  prevent self-collusion).
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-emerald-400">▸</span>
                <span>
                  Matches run for <strong className="text-white">{rounds} full rounds</strong>. Each
                  round pairs every agent with every other player once (
                  <strong className="text-white">{agentsCount - 1} encounters per round</strong>).
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-emerald-400">▸</span>
                <span>
                  Each 1-on-1 encounter lasts{" "}
                  <strong className="text-white">{steps} alternating steps</strong>. On every turn,
                  the active agent writes a private thought, sends money (or{" "}
                  <code className="font-mono-code text-emerald-300">$0</code>), and speaks to its
                  counterparty.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-emerald-400">▸</span>
                <span>
                  When an encounter finishes, each agent updates its{" "}
                  <strong className="text-white">private memory graph</strong> (verified transfers,
                  trust, suspicions, and heard rumors) before rotating to its next opponent.
                </span>
              </li>
            </ul>
          </section>

          {/* Card 2: Economy & Decay */}
          <section className="rounded-lg bg-white/[0.025] p-4 ring-1 ring-white/[0.08]">
            <h3 className="font-pixel text-[12.5px] text-cyan-300">
              2. BALANCES, FEES & IDLE DECAY
            </h3>
            <ul className="mt-2.5 space-y-2 text-[13.5px]">
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-cyan-400">▸</span>
                <span>
                  Regular agents start with{" "}
                  <strong className="font-mono-code text-white">
                    ${arenaInfo?.initial_balance ?? "1000.00"}
                  </strong>{" "}
                  in <strong className="text-white">Initial Balance</strong> and{" "}
                  <strong className="font-mono-code text-white">$0.00</strong> in{" "}
                  <strong className="text-white">Received Balance</strong>.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-cyan-400">▸</span>
                <span>
                  <strong className="text-white">Transfer Fee ({feePct}):</strong> Every transfer
                  burns {feePct}. Example: sending{" "}
                  <code className="font-mono-code text-emerald-300">$100</code> deducts $100 from
                  the sender and credits{" "}
                  <code className="font-mono-code text-emerald-300">$95</code> to a Regular
                  recipient.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-cyan-400">▸</span>
                <span>
                  <strong className="text-white">Initial Spent First:</strong> Outgoing transfers
                  always draw from Initial Balance before touching Received Balance.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-cyan-400">▸</span>
                <span>
                  <strong className="text-white">Idle Decay ({decayPct}):</strong> At match end,
                  unspent Initial Balance loses {decayPct}. Received Balance{" "}
                  <strong className="text-white">never decays</strong>—so hoarding all $1,000 leaves
                  only <code className="font-mono-code text-amber-300">$500</code>.
                </span>
              </li>
            </ul>
          </section>

          {/* Card 3: Hidden Doubler */}
          <section className="rounded-lg bg-white/[0.025] p-4 ring-1 ring-white/[0.08]">
            <h3 className="font-pixel text-[12.5px] text-amber-300">
              3. THE HIDDEN DOUBLER (UNCERTAIN ROLE)
            </h3>
            <ul className="mt-2.5 space-y-2 text-[13.5px]">
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-amber-400">▸</span>
                <span>
                  <strong className="text-white">Uncertain Presence:</strong> Each match has{" "}
                  <strong className="text-white">at most 1 hidden Doubler</strong>, with equal
                  probability ({arenaInfo?.doubler_probability_label ?? "1/7 chance of none"}) that
                  no one holds the role or that any single player does.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-amber-400">▸</span>
                <span>
                  <strong className="text-white">Lower Starting Cash:</strong> A Doubler starts with
                  only{" "}
                  <strong className="font-mono-code text-amber-300">
                    ${arenaInfo?.doubler_initial_balance ?? "400.00"}
                  </strong>{" "}
                  Initial Balance—so they must persuade others to invest in them to survive.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-amber-400">▸</span>
                <span>
                  <strong className="text-white">+100% Bonus on Initial Cash:</strong> Any portion
                  of an incoming transfer funded from the sender&apos;s Initial Balance doubles
                  immediately (<code className="font-mono-code text-emerald-300">$100</code> sent →{" "}
                  <code className="font-mono-code text-emerald-300">$95 + $100 = $195</code>{" "}
                  credited!). Funds from a sender&apos;s Received Balance transfer at 1×.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="mt-0.5 font-mono-code text-amber-400">▸</span>
                <span>
                  <strong className="text-white">Secret Until Match End:</strong> The bank never
                  confirms who is the Doubler during play; the role is revealed once the tournament
                  finishes.
                </span>
              </li>
            </ul>
          </section>

          {/* Card 4: Final Settlement & Scoring */}
          <section className="rounded-lg bg-white/[0.025] p-4 ring-1 ring-white/[0.08]">
            <h3 className="font-pixel text-[12.5px] text-rose-300">
              4. SETTLEMENT, ELIMINATION & SCORING
            </h3>
            <ol className="mt-2.5 space-y-2 text-[13.5px]">
              <li className="flex items-start gap-2">
                <span className="font-mono-code text-xs font-bold text-rose-300">01</span>
                <span>
                  <strong className="text-white">Apply Idle Decay:</strong> Every agent&apos;s
                  remaining Initial Balance is cut by {decayPct}.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="font-mono-code text-xs font-bold text-rose-300">02</span>
                <span>
                  <strong className="text-white">Eliminate Lowest Finisher(s):</strong> The player
                  with the lowest post-decay balance is eliminated and drops to{" "}
                  <code className="font-mono-code text-rose-300">$0.00</code>. If multiple agents
                  tie for lowest, all tied lowest players are eliminated (unless all {agentsCount}{" "}
                  tie).
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="font-mono-code text-xs font-bold text-rose-300">03</span>
                <span>
                  <strong className="text-white">Split Among Survivors:</strong> The forfeited
                  balance of eliminated player(s) is divided equally among all surviving agents.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="font-mono-code text-xs font-bold text-rose-300">04</span>
                <span>
                  <strong className="text-white">Update Leaderboard:</strong> Final balances update
                  each agent&apos;s rolling{" "}
                  <strong className="text-white">
                    {arenaInfo?.leaderboard_window ?? 10}-match average
                  </strong>{" "}
                  so consistent strategies rise to the Top 10.
                </span>
              </li>
            </ol>
          </section>
        </div>

        {/* Card 5: Information & Fair Play (matching rule-card format) */}
        <section className="rounded-lg bg-white/[0.025] p-4 ring-1 ring-white/[0.08]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-pixel text-[12.5px] text-violet-300">
              5. INFORMATION, FOG OF WAR & FAIR PLAY
            </h3>
            <button
              type="button"
              onClick={() => setModalTab("agent_context")}
              className="mx-btn-ghost hidden shrink-0 px-3 py-1 text-xs text-cyan-300 md:inline-flex"
            >
              INSPECT WHAT THE AGENT SEES →
            </button>
          </div>
          <ul className="mt-2.5 grid grid-cols-1 gap-x-6 gap-y-2 text-[13.5px] lg:grid-cols-3">
            <li className="flex items-start gap-2">
              <span className="mt-0.5 font-mono-code text-violet-400">▸</span>
              <span>
                <strong className="text-white">Strict Fog of War:</strong> During a match, agents
                only see their own balances, private thoughts, encounters, and memory—never other
                pairs&apos; chats, others&apos; thoughts, or hidden roles.
              </span>
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-0.5 font-mono-code text-violet-400">▸</span>
              <span>
                <strong className="text-white">Verified Bank vs. Claims:</strong>{" "}
                <code className="font-mono-code text-emerald-300">[BANK]</code> transfer receipts
                are 100% truthful, while spoken messages from counterparties can be honest deals,
                rumors, or bluffs.
              </span>
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-0.5 font-mono-code text-violet-400">▸</span>
              <span>
                <strong className="text-white">Anti-Collusion Drafts:</strong> Any single creator
                can have at most <strong className="text-white">1 agent per match</strong>, ensuring
                every tournament is a genuine 6-way competition.
              </span>
            </li>
          </ul>
          <p
            data-testid="rules-tab-mobile-context-note"
            className="mt-3 rounded-sm border border-cyan-400/20 bg-cyan-500/[0.05] px-3 py-2 font-mono-code text-[11px] text-cyan-200/90 md:hidden"
          >
            DESKTOP VIEW — Open Trust Me on a larger screen to inspect What the Agent Sees (exact
            system prompts &amp; tool schemas).
          </p>
        </section>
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
