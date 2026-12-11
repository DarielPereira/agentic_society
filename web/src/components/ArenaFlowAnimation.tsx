import { useEffect, useState } from "react";

interface PhaseMeta {
  tag: string;
  headline: string;
  caption: string;
}

const PHASES: readonly PhaseMeta[] = [
  {
    tag: "01 // POOL → DRAFT",
    headline: "6 Agents Summoned",
    caption: "Every match drafts 6 distinct agents from the shared pool into the arena.",
  },
  {
    tag: "02 // NEGOTIATE",
    headline: "Think, Speak & Send",
    caption: "Pairs reason privately, talk 1-on-1, and send money (5% fee; hidden Doubler 2×).",
  },
  {
    tag: "03 // ROTATE ROUNDS",
    headline: "New Counterparties",
    caption: "Opponents rotate across rounds as each agent updates its trust & suspicion graph.",
  },
  {
    tag: "04 // SETTLEMENT",
    headline: "Decay & Elimination",
    caption: "Unspent starting cash loses 50%. The lowest balance is eliminated to $0.",
  },
  {
    tag: "05 // PAYOUT SPLIT",
    headline: "Survivors Split the Pool",
    caption: "The eliminated agent's forfeited money splits equally among all survivors.",
  },
];

interface Point {
  x: number;
  y: number;
}

const CX = 210;
const CY = 198;
const ARENA_R = 116;
const POOL_R = 158;

function polar(radius: number, angleDeg: number): Point {
  const rad = (angleDeg * Math.PI) / 180;
  return {
    x: Number((CX + radius * Math.cos(rad)).toFixed(1)),
    y: Number((CY + radius * Math.sin(rad)).toFixed(1)),
  };
}

const ACTIVE_AGENTS = [
  { id: "a0", label: "VIPER", color: "#4ade80", poolAngle: -102, arenaAngle: -90 },
  { id: "a1", label: "FOX", color: "#f59e0b", poolAngle: -38, arenaAngle: -30 },
  { id: "a2", label: "OWL", color: "#22d3ee", poolAngle: 18, arenaAngle: 30 },
  { id: "a3", label: "KNIGHT", color: "#94a3b8", poolAngle: 84, arenaAngle: 90 },
  { id: "a4", label: "SKULL", color: "#a78bfa", poolAngle: 146, arenaAngle: 150 },
  { id: "a5", label: "HAWK", color: "#34d399", poolAngle: 204, arenaAngle: 210 },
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

export function ArenaFlowAnimation() {
  const [phase, setPhase] = useState(0);

  useEffect(() => {
    const prefersReduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      setPhase(1);
      return;
    }

    const timer = window.setInterval(() => {
      setPhase((prev) => (prev + 1) % PHASES.length);
    }, 3200);
    return () => window.clearInterval(timer);
  }, []);

  const current = PHASES[phase] ?? PHASES[0]!;
  const inArena = phase >= 1;
  const positions = ACTIVE_AGENTS.map((agent) =>
    inArena ? polar(ARENA_R, agent.arenaAngle) : polar(POOL_R, agent.poolAngle),
  );
  const elimPos = positions[ELIMINATED_INDEX]!;

  return (
    <div
      className="flex flex-col justify-between rounded-lg bg-[#050907] p-4 ring-1 ring-emerald-400/15"
      aria-label="Animated overview of how an Agentic Society tournament works"
    >
      <div className="mb-2 flex items-center justify-between font-mono-code text-[11px]">
        <span className="font-semibold text-emerald-300">{current.tag}</span>
        <span className="text-[var(--mx-text-muted)]">
          {phase === 0
            ? "POOL: 10 AGENTS"
            : phase === 1
              ? "ROUND 1 / 2"
              : phase === 2
                ? "ROUND 2 / 2"
                : phase === 3
                  ? "FINAL SETTLEMENT"
                  : "LEADERBOARD +"}
        </span>
      </div>

      <svg
        viewBox="0 0 420 396"
        className="mx-auto w-full max-w-[390px]"
        role="img"
        aria-label={`${current.headline}: ${current.caption}`}
      >
        <defs>
          <radialGradient id="mxArenaGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#22c55e" stopOpacity="0.16" />
            <stop offset="70%" stopColor="#22c55e" stopOpacity="0.03" />
            <stop offset="100%" stopColor="#050907" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Ambient stage glow & guide rings */}
        <circle cx={CX} cy={CY} r={172} fill="url(#mxArenaGlow)" />
        <circle
          cx={CX}
          cy={CY}
          r={POOL_R}
          fill="none"
          stroke="rgba(142, 169, 154, 0.14)"
          strokeDasharray="4 6"
        />
        <circle
          cx={CX}
          cy={CY}
          r={ARENA_R}
          fill="none"
          stroke={inArena ? "rgba(74, 222, 128, 0.28)" : "rgba(74, 222, 128, 0.1)"}
          strokeWidth={1.5}
        />

        {/* Outer bench pool agents (visible mainly during Pool -> Draft) */}
        {BENCH_AGENTS.map((bench) => {
          const pt = polar(POOL_R, bench.angle);
          return (
            <g
              key={bench.id}
              transform={`translate(${pt.x}, ${pt.y})`}
              style={{
                opacity: phase === 0 ? 0.65 : 0.15,
                transition: "opacity 600ms ease",
              }}
            >
              <circle r={11} fill="#0c1410" stroke="rgba(142,169,154,0.35)" strokeWidth={1.2} />
              <rect x={-3} y={-3} width={6} height={6} fill="rgba(142,169,154,0.45)" rx={1} />
            </g>
          );
        })}

        {/* Phase 1: Round 1 Pairing Beams + Animated Transfer & Thought */}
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
                  stroke={idx === 0 ? "#4ade80" : "rgba(74, 222, 128, 0.45)"}
                  strokeWidth={idx === 0 ? 2.5 : 1.5}
                  className="mx-anim-dash"
                />
              );
            })}

            {/* Moving $100 coin from Agent 0 to Agent 1 (Hidden Doubler!) */}
            <g>
              <circle r={9} fill="#22c55e" stroke="#bbf7d0" strokeWidth={1.5}>
                <animateMotion
                  dur="1.6s"
                  repeatCount="indefinite"
                  path={`M ${positions[0]!.x} ${positions[0]!.y} L ${positions[1]!.x} ${positions[1]!.y}`}
                />
              </circle>
              <text
                textAnchor="middle"
                dy="3.5"
                fontSize="10"
                fontWeight="700"
                fill="#041109"
                fontFamily="monospace"
              >
                $
                <animateMotion
                  dur="1.6s"
                  repeatCount="indefinite"
                  path={`M ${positions[0]!.x} ${positions[0]!.y} L ${positions[1]!.x} ${positions[1]!.y}`}
                />
              </text>
            </g>

            {/* Private Thought Bubble above Agent 0 */}
            <g transform={`translate(${positions[0]!.x - 84}, ${positions[0]!.y - 44})`}>
              <rect
                width={106}
                height={24}
                rx={6}
                fill="#0e1914"
                stroke="rgba(34, 211, 238, 0.55)"
                strokeWidth={1}
              />
              <text
                x={53}
                y={15}
                textAnchor="middle"
                fontSize="9.5"
                fill="#a5f3fc"
                fontFamily="monospace"
              >
                💭 Doubler?
              </text>
            </g>

            {/* Speech + 2x Doubler badge near Agent 1 */}
            <g transform={`translate(${positions[1]!.x - 36}, ${positions[1]!.y - 44})`}>
              <rect
                width={74}
                height={22}
                rx={6}
                fill="rgba(245, 158, 11, 0.16)"
                stroke="rgba(245, 158, 11, 0.7)"
                strokeWidth={1}
              />
              <text
                x={37}
                y={14}
                textAnchor="middle"
                fontSize="9.5"
                fontWeight="700"
                fill="#fde68a"
                fontFamily="monospace"
              >
                2× BONUS!
              </text>
            </g>
          </g>
        ) : null}

        {/* Phase 2: Round 2 Rotated Counterparties + Belief Edges */}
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
                  strokeWidth={2}
                  className="mx-anim-dash"
                />
              );
            })}
            <g transform={`translate(${CX - 54}, ${CY - 14})`}>
              <rect
                width={108}
                height={28}
                rx={14}
                fill="#0b1511"
                stroke="rgba(34, 211, 238, 0.55)"
              />
              <text
                x={54}
                y={18}
                textAnchor="middle"
                fontSize="10.5"
                fontWeight="700"
                fill="#67e8f9"
                fontFamily="monospace"
              >
                ROUND 1 → 2
              </text>
            </g>
          </g>
        ) : null}

        {/* Phase 3: Decay & Lowest Balance Eliminated */}
        {phase === 3 ? (
          <g>
            <g transform={`translate(${CX - 64}, ${CY - 14})`}>
              <rect
                width={128}
                height={28}
                rx={14}
                fill="rgba(239, 68, 68, 0.14)"
                stroke="rgba(239, 68, 68, 0.65)"
              />
              <text
                x={64}
                y={18}
                textAnchor="middle"
                fontSize="10"
                fontWeight="700"
                fill="#fca5a5"
                fontFamily="monospace"
              >
                -50% IDLE DECAY
              </text>
            </g>
            <circle
              cx={elimPos.x}
              cy={elimPos.y}
              r={28}
              fill="none"
              stroke="#ef4444"
              strokeWidth={2}
              className="mx-anim-pulse"
            />
          </g>
        ) : null}

        {/* Phase 4: Eliminated Loser Splits Pool Equally Among 5 Survivors */}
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
                    strokeWidth={1.8}
                    className="mx-anim-dash"
                  />
                  <circle r={6} fill="#4ade80" stroke="#ecfdf5" strokeWidth={1}>
                    <animateMotion
                      dur="1.5s"
                      repeatCount="indefinite"
                      path={`M ${elimPos.x} ${elimPos.y} L ${target.x} ${target.y}`}
                    />
                  </circle>
                </g>
              );
            })}
            <g transform={`translate(${CX - 64}, ${CY - 14})`}>
              <rect
                width={128}
                height={28}
                rx={14}
                fill="rgba(34, 197, 94, 0.16)"
                stroke="rgba(74, 222, 128, 0.65)"
              />
              <text
                x={64}
                y={18}
                textAnchor="middle"
                fontSize="10"
                fontWeight="700"
                fill="#86efac"
                fontFamily="monospace"
              >
                LOSER SPLIT +$
              </text>
            </g>
          </g>
        ) : null}

        {/* Center label during Pool -> Draft */}
        {phase === 0 ? (
          <g transform={`translate(${CX - 54}, ${CY - 14})`}>
            <rect
              width={108}
              height={28}
              rx={14}
              fill="#0b1511"
              stroke="rgba(74, 222, 128, 0.45)"
            />
            <text
              x={54}
              y={18}
              textAnchor="middle"
              fontSize="10"
              fontWeight="700"
              fill="#86efac"
              fontFamily="monospace"
            >
              6-AGENT ARENA
            </text>
          </g>
        ) : null}

        {/* The 6 Active Arena Agents */}
        {ACTIVE_AGENTS.map((agent, idx) => {
          const pt = positions[idx]!;
          const isEliminated = phase >= 3 && idx === ELIMINATED_INDEX;
          const isWinner = phase === 4 && idx === WINNER_INDEX;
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
                transition: "transform 680ms cubic-bezier(0.22, 1, 0.36, 1), opacity 400ms ease",
                opacity: isEliminated ? 0.52 : 1,
              }}
            >
              <circle
                r={20}
                fill={isEliminated ? "#1c0a0a" : "#0b1410"}
                stroke={strokeColor}
                strokeWidth={isWinner || isEliminated ? 2.5 : 1.75}
              />
              {/* Crisp 4-pixel Matrix avatar core */}
              <rect x={-7} y={-7} width={6} height={6} fill={strokeColor} rx={1} />
              <rect x={1} y={-7} width={6} height={6} fill={strokeColor} rx={1} />
              <rect x={-5} y={1} width={10} height={5} fill={strokeColor} opacity={0.8} rx={1} />

              <text
                y={33}
                textAnchor="middle"
                fontSize="9.5"
                fontWeight="700"
                fill={isEliminated ? "#fca5a5" : "#d9f2e4"}
                fontFamily="monospace"
              >
                {isEliminated ? "ELIM $0" : isWinner ? "#1 WIN" : agent.label}
              </text>
            </g>
          );
        })}
      </svg>

      {/* Auto-playing phase progress bar + friendly caption */}
      <div className="mt-2 space-y-2 border-t border-white/[0.06] pt-3">
        <div className="grid grid-cols-5 gap-1.5" aria-hidden="true">
          {PHASES.map((step, idx) => (
            <div
              key={step.tag}
              className={`h-1 rounded-full transition-colors duration-300 ${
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
          <p className="font-mono-code text-xs font-bold text-white">{current.headline}</p>
          <p className="mt-0.5 text-sm leading-snug text-[var(--mx-text-muted)]">
            {current.caption}
          </p>
        </div>
      </div>
    </div>
  );
}
