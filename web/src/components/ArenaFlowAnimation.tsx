import { useEffect, useState } from "react";

interface PhaseMeta {
  tag: string;
  headline: string;
  caption: string;
  stageBadge: string;
}

export const PHASE_DURATION_MS = 4800;

const PHASES: readonly PhaseMeta[] = [
  {
    tag: "01 // POOL → DRAFT",
    headline: "6 Agents Drafted from the Pool",
    caption:
      "Regular agents start with $1,000. One hidden Doubler (if drawn) starts short with $400.",
    stageBadge: "POOL: 10 AGENTS",
  },
  {
    tag: "02 // NEGOTIATE & TRANSFER",
    headline: "Think, Speak & Send Money",
    caption:
      "VIPER sends $100 (-$5 fee). Because FOX is the hidden Doubler, FOX receives +$100 bonus ($595)!",
    stageBadge: "ROUND 1 / 2",
  },
  {
    tag: "03 // ROTATE & REMEMBER",
    headline: "Counterparties Change Each Round",
    caption:
      "Every pair meets 1-on-1 across rounds while agents update their private trust & suspicion graphs.",
    stageBadge: "ROUND 2 / 2",
  },
  {
    tag: "04 // DECAY & ELIMINATION",
    headline: "Idle Decay (-50%) & Sudden Death",
    caption:
      "Unspent starting cash decays 50%. Lowest stack (SKULL at $500) is eliminated to $0.",
    stageBadge: "FINAL SETTLEMENT",
  },
  {
    tag: "05 // SURVIVOR PAYOUT SPLIT",
    headline: "Eliminated Stack Splits Equally",
    caption:
      "SKULL's forfeited $500 splits evenly ($500 ÷ 5 = +$100 each) to every survivor. FOX wins #1!",
    stageBadge: "FINAL STANDINGS",
  },
];

interface Point {
  x: number;
  y: number;
}

const CX = 230;
const CY = 216;
const ARENA_R = 132;
const POOL_R = 176;

function polar(radius: number, angleDeg: number): Point {
  const rad = (angleDeg * Math.PI) / 180;
  return {
    x: Number((CX + radius * Math.cos(rad)).toFixed(1)),
    y: Number((CY + radius * Math.sin(rad)).toFixed(1)),
  };
}

const ACTIVE_AGENTS = [
  {
    id: "a0",
    label: "VIPER",
    color: "#4ade80",
    poolAngle: -104,
    arenaAngle: -90,
    budgets: ["$1,000", "$900", "$940", "$980", "$1,080"],
  },
  {
    id: "a1",
    label: "FOX",
    color: "#f59e0b",
    poolAngle: -36,
    arenaAngle: -30,
    budgets: ["$400?", "$595", "$1,120", "$1,240", "$1,340"],
  },
  {
    id: "a2",
    label: "OWL",
    color: "#22d3ee",
    poolAngle: 20,
    arenaAngle: 30,
    budgets: ["$1,000", "$1,000", "$860", "$820", "$920"],
  },
  {
    id: "a3",
    label: "KNIGHT",
    color: "#94a3b8",
    poolAngle: 84,
    arenaAngle: 90,
    budgets: ["$1,000", "$1,000", "$780", "$760", "$860"],
  },
  {
    id: "a4",
    label: "SKULL",
    color: "#a78bfa",
    poolAngle: 146,
    arenaAngle: 150,
    budgets: ["$1,000", "$1,000", "$620", "$500→$0", "ELIM $0"],
  },
  {
    id: "a5",
    label: "HAWK",
    color: "#34d399",
    poolAngle: 204,
    arenaAngle: 210,
    budgets: ["$1,000", "$1,000", "$910", "$890", "$990"],
  },
] as const;

const BENCH_AGENTS = [
  { id: "b0", angle: -152 },
  { id: "b1", angle: -68 },
  { id: "b2", angle: 54 },
  { id: "b3", angle: 118 },
] as const;

const ROUND_1_PAIRS: readonly [number, number][] = [
  [0, 1],
  [2, 3],
  [4, 5],
];

const ROUND_2_PAIRS: readonly [number, number][] = [
  [0, 3],
  [1, 4],
  [2, 5],
];

const ELIMINATED_INDEX = 4;
const WINNER_INDEX = 1;

interface ArenaFlowAnimationProps {
  active?: boolean;
}

export function ArenaFlowAnimation({ active = true }: ArenaFlowAnimationProps) {
  const [phase, setPhase] = useState(0);
  const [cycleKey, setCycleKey] = useState(0);

  useEffect(() => {
    if (!active) {
      setPhase(0);
      return;
    }

    // Always restart from origin (Phase 0) when activated / modal opened
    setPhase(0);
    setCycleKey((k) => k + 1);

    const prefersReduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      return;
    }

    const timer = window.setInterval(() => {
      setPhase((prev) => (prev + 1) % PHASES.length);
    }, PHASE_DURATION_MS);
    return () => window.clearInterval(timer);
  }, [active]);

  const current = PHASES[phase] ?? PHASES[0]!;
  const inArena = phase >= 1;
  const positions = ACTIVE_AGENTS.map((agent) =>
    inArena ? polar(ARENA_R, agent.arenaAngle) : polar(POOL_R, agent.poolAngle),
  );
  const elimPos = positions[ELIMINATED_INDEX]!;

  return (
    <div
      className="flex flex-col justify-between rounded-lg bg-[#050907] p-4 ring-1 ring-emerald-400/18"
      aria-label="Animated overview of how an Agentic Society tournament works"
    >
      <div className="mb-2 flex items-center justify-between font-mono-code text-xs">
        <span className="font-bold text-emerald-300">{current.tag}</span>
        <span className="rounded-xs bg-white/[0.05] px-2 py-0.5 text-[11px] text-[var(--mx-text-muted)]">
          {current.stageBadge}
        </span>
      </div>

      <svg
        key={cycleKey}
        viewBox="0 0 460 442"
        className="mx-auto w-full max-w-[440px]"
        role="img"
        aria-label={`${current.headline}: ${current.caption}`}
      >
        <defs>
          <radialGradient id="mxArenaGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#22c55e" stopOpacity="0.18" />
            <stop offset="70%" stopColor="#22c55e" stopOpacity="0.03" />
            <stop offset="100%" stopColor="#050907" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Ambient glow & guide rings */}
        <circle cx={CX} cy={CY} r={192} fill="url(#mxArenaGlow)" />
        <circle
          cx={CX}
          cy={CY}
          r={POOL_R}
          fill="none"
          stroke="rgba(142, 169, 154, 0.16)"
          strokeDasharray="5 7"
        />
        <circle
          cx={CX}
          cy={CY}
          r={ARENA_R}
          fill="none"
          stroke={inArena ? "rgba(74, 222, 128, 0.32)" : "rgba(74, 222, 128, 0.12)"}
          strokeWidth={1.6}
        />

        {/* Bench pool agents */}
        {BENCH_AGENTS.map((bench) => {
          const pt = polar(POOL_R, bench.angle);
          return (
            <g
              key={bench.id}
              transform={`translate(${pt.x}, ${pt.y})`}
              style={{
                opacity: phase === 0 ? 0.65 : 0.14,
                transition: "opacity 900ms ease",
              }}
            >
              <circle r={12} fill="#0c1410" stroke="rgba(142,169,154,0.4)" strokeWidth={1.3} />
              <rect x={-3.5} y={-3.5} width={7} height={7} fill="rgba(142,169,154,0.48)" rx={1} />
            </g>
          );
        })}

        {/* Phase 0 Center Pill */}
        {phase === 0 ? (
          <g transform={`translate(${CX - 76}, ${CY - 18})`}>
            <rect
              width={152}
              height={36}
              rx={18}
              fill="#0b1611"
              stroke="rgba(74, 222, 128, 0.55)"
              strokeWidth={1.3}
            />
            <text
              x={76}
              y={22}
              textAnchor="middle"
              fontSize="12"
              fontWeight="700"
              fill="#86efac"
              fontFamily="monospace"
            >
              6-AGENT ARENA
            </text>
          </g>
        ) : null}

        {/* Phase 1: Round 1 1-on-1 Pairing + Concrete $100 Transfer & Doubler Example */}
        {phase === 1 ? (
          <g>
            {ROUND_1_PAIRS.map(([a, b], idx) => {
              const p1 = positions[a]!;
              const p2 = positions[b]!;
              return (
                <line
                  key={`r1-${a}-${b}`}
                  x1={p1.x}
                  y1={p1.y}
                  x2={p2.x}
                  y2={p2.y}
                  stroke={idx === 0 ? "#4ade80" : "rgba(74, 222, 128, 0.4)"}
                  strokeWidth={idx === 0 ? 3 : 1.6}
                  className="mx-anim-dash"
                />
              );
            })}

            {/* Moving $100 coin from VIPER (0) to FOX (1) */}
            <g>
              <circle r={14} fill="#22c55e" stroke="#dcfce7" strokeWidth={1.6}>
                <animateMotion
                  dur="2.6s"
                  repeatCount="indefinite"
                  path={`M ${positions[0]!.x} ${positions[0]!.y} L ${positions[1]!.x} ${positions[1]!.y}`}
                />
              </circle>
              <text
                textAnchor="middle"
                dy="4"
                fontSize="10.5"
                fontWeight="700"
                fill="#041109"
                fontFamily="monospace"
              >
                $100
                <animateMotion
                  dur="2.6s"
                  repeatCount="indefinite"
                  path={`M ${positions[0]!.x} ${positions[0]!.y} L ${positions[1]!.x} ${positions[1]!.y}`}
                />
              </text>
            </g>

            {/* Private Thought Pill above VIPER */}
            <g transform={`translate(${positions[0]!.x - 142}, ${positions[0]!.y - 48})`}>
              <rect
                width={136}
                height={28}
                rx={7}
                fill="#0d1b16"
                stroke="rgba(34, 211, 238, 0.65)"
                strokeWidth={1.2}
              />
              <text
                x={68}
                y={18}
                textAnchor="middle"
                fontSize="11"
                fontWeight="600"
                fill="#a5f3fc"
                fontFamily="monospace"
              >
                💭 Test Fox?
              </text>
            </g>

            {/* Fee & Doubler Breakdown Pill in center */}
            <g transform={`translate(${CX - 104}, ${CY - 22})`}>
              <rect
                width={208}
                height={44}
                rx={10}
                fill="#0b1511"
                stroke="rgba(245, 158, 11, 0.65)"
                strokeWidth={1.3}
              />
              <text
                x={104}
                y={18}
                textAnchor="middle"
                fontSize="11.5"
                fontWeight="700"
                fill="#fde68a"
                fontFamily="monospace"
              >
                SEND $100 → -$5 FEE
              </text>
              <text
                x={104}
                y={35}
                textAnchor="middle"
                fontSize="11.5"
                fontWeight="700"
                fill="#86efac"
                fontFamily="monospace"
              >
                DOUBLER +$100 → +$195
              </text>
            </g>
          </g>
        ) : null}

        {/* Phase 2: Round 2 Counterparties Rotate & Beliefs Update */}
        {phase === 2 ? (
          <g>
            {ROUND_2_PAIRS.map(([a, b], idx) => {
              const p1 = positions[a]!;
              const p2 = positions[b]!;
              const stroke = idx === 1 ? "#f59e0b" : "#22d3ee";
              return (
                <line
                  key={`r2-${a}-${b}`}
                  x1={p1.x}
                  y1={p1.y}
                  x2={p2.x}
                  y2={p2.y}
                  stroke={stroke}
                  strokeWidth={2.2}
                  className="mx-anim-dash"
                />
              );
            })}
            <g transform={`translate(${CX - 86}, ${CY - 22})`}>
              <rect
                width={172}
                height={44}
                rx={10}
                fill="#0b1511"
                stroke="rgba(34, 211, 238, 0.6)"
                strokeWidth={1.3}
              />
              <text
                x={86}
                y={18}
                textAnchor="middle"
                fontSize="12"
                fontWeight="700"
                fill="#67e8f9"
                fontFamily="monospace"
              >
                ROUND 1 → ROUND 2
              </text>
              <text
                x={86}
                y={35}
                textAnchor="middle"
                fontSize="11"
                fill="#86efac"
                fontFamily="monospace"
              >
                NEW PAIRS · BELIEFS
              </text>
            </g>
          </g>
        ) : null}

        {/* Phase 3: Idle Decay & Lowest Balance Eliminated */}
        {phase === 3 ? (
          <g>
            <g transform={`translate(${CX - 94}, ${CY - 22})`}>
              <rect
                width={188}
                height={44}
                rx={10}
                fill="rgba(127, 29, 29, 0.35)"
                stroke="rgba(239, 68, 68, 0.72)"
                strokeWidth={1.3}
              />
              <text
                x={94}
                y={18}
                textAnchor="middle"
                fontSize="12"
                fontWeight="700"
                fill="#fecaca"
                fontFamily="monospace"
              >
                -50% IDLE DECAY
              </text>
              <text
                x={94}
                y={35}
                textAnchor="middle"
                fontSize="11"
                fontWeight="700"
                fill="#fca5a5"
                fontFamily="monospace"
              >
                LOWEST ($500) → $0
              </text>
            </g>
            <circle
              cx={elimPos.x}
              cy={elimPos.y}
              r={33}
              fill="none"
              stroke="#ef4444"
              strokeWidth={2.4}
              className="mx-anim-pulse"
            />
          </g>
        ) : null}

        {/* Phase 4: Eliminated $500 Splits Equally Among 5 Survivors (+$100 each) */}
        {phase === 4 ? (
          <g>
            {positions.map((target, idx) => {
              if (idx === ELIMINATED_INDEX) return null;
              return (
                <g key={`split-${idx}`}>
                  <line
                    x1={elimPos.x}
                    y1={elimPos.y}
                    x2={target.x}
                    y2={target.y}
                    stroke="rgba(74, 222, 128, 0.55)"
                    strokeWidth={2}
                    className="mx-anim-dash"
                  />
                  <g>
                    <circle r={11} fill="#4ade80" stroke="#ecfdf5" strokeWidth={1.2}>
                      <animateMotion
                        dur="2.4s"
                        repeatCount="indefinite"
                        path={`M ${elimPos.x} ${elimPos.y} L ${target.x} ${target.y}`}
                      />
                    </circle>
                    <text
                      textAnchor="middle"
                      dy="3.5"
                      fontSize="9"
                      fontWeight="700"
                      fill="#041109"
                      fontFamily="monospace"
                    >
                      +$100
                      <animateMotion
                        dur="2.4s"
                        repeatCount="indefinite"
                        path={`M ${elimPos.x} ${elimPos.y} L ${target.x} ${target.y}`}
                      />
                    </text>
                  </g>
                </g>
              );
            })}
            <g transform={`translate(${CX - 94}, ${CY - 22})`}>
              <rect
                width={188}
                height={44}
                rx={10}
                fill="rgba(20, 83, 45, 0.42)"
                stroke="rgba(74, 222, 128, 0.72)"
                strokeWidth={1.3}
              />
              <text
                x={94}
                y={18}
                textAnchor="middle"
                fontSize="12"
                fontWeight="700"
                fill="#bbf7d0"
                fontFamily="monospace"
              >
                $500 ÷ 5 SURVIVORS
              </text>
              <text
                x={94}
                y={35}
                textAnchor="middle"
                fontSize="11.5"
                fontWeight="700"
                fill="#4ade80"
                fontFamily="monospace"
              >
                +$100 EACH · FOX #1
              </text>
            </g>
          </g>
        ) : null}

        {/* The 6 Active Arena Agents with Live Budgets */}
        {ACTIVE_AGENTS.map((agent, idx) => {
          const pt = positions[idx]!;
          const isEliminated = phase >= 3 && idx === ELIMINATED_INDEX;
          const isWinner = phase === 4 && idx === WINNER_INDEX;
          const budget = agent.budgets[phase] ?? agent.budgets[0];
          const strokeColor = isEliminated
            ? "#ef4444"
            : isWinner
              ? "#facc15"
              : inArena
                ? agent.color
                : "#4ade80";

          return (
            <g
              key={agent.id}
              transform={`translate(${pt.x}, ${pt.y})`}
              style={{
                transition: "transform 1100ms cubic-bezier(0.22, 1, 0.36, 1), opacity 600ms ease",
                opacity: isEliminated ? 0.6 : 1,
              }}
            >
              <circle
                r={22}
                fill={isEliminated ? "#1c0a0a" : "#0b1410"}
                stroke={strokeColor}
                strokeWidth={isWinner || isEliminated ? 2.6 : 1.9}
              />
              {/* Crisp Matrix-bit avatar glyph */}
              <rect x={-8} y={-8} width={6.5} height={6.5} fill={strokeColor} rx={1} />
              <rect x={1.5} y={-8} width={6.5} height={6.5} fill={strokeColor} rx={1} />
              <rect x={-6} y={1.5} width={12} height={5.5} fill={strokeColor} opacity={0.85} rx={1} />

              {/* Agent Name */}
              <text
                y={36}
                textAnchor="middle"
                fontSize="11.5"
                fontWeight="700"
                fill={isEliminated ? "#fca5a5" : isWinner ? "#fef08a" : "#eaf6ef"}
                fontFamily="monospace"
              >
                {isWinner ? `#1 ${agent.label}` : agent.label}
              </text>

              {/* Live Budget Pill */}
              <rect
                x={-34}
                y={41}
                width={68}
                height={18}
                rx={4}
                fill={isEliminated ? "rgba(127, 29, 29, 0.6)" : "rgba(5, 11, 8, 0.9)"}
                stroke={isEliminated ? "rgba(239, 68, 68, 0.6)" : "rgba(74, 222, 128, 0.32)"}
                strokeWidth={1}
              />
              <text
                y={53.5}
                textAnchor="middle"
                fontSize="11"
                fontWeight="700"
                fill={isEliminated ? "#fecaca" : isWinner ? "#fde047" : "#86efac"}
                fontFamily="monospace"
              >
                {budget}
              </text>
            </g>
          );
        })}
      </svg>

      {/* Auto-playing progress indicator + bigger readable caption */}
      <div className="mt-2 space-y-2.5 border-t border-white/[0.07] pt-3">
        <div className="grid grid-cols-5 gap-1.5" aria-hidden="true">
          {PHASES.map((step, idx) => (
            <div
              key={step.tag}
              className={`h-1.5 rounded-full transition-colors duration-500 ${
                idx === phase
                  ? "bg-emerald-400"
                  : idx < phase
                    ? "bg-emerald-500/35"
                    : "bg-white/[0.08]"
              }`}
            />
          ))}
        </div>
        <div>
          <p className="font-mono-code text-sm font-bold text-white">{current.headline}</p>
          <p className="mt-1 text-[14px] leading-snug text-[var(--mx-text)]/85">
            {current.caption}
          </p>
        </div>
      </div>
    </div>
  );
}
