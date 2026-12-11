import { useEffect, useState } from "react";

interface PhaseMeta {
  tag: string;
  headline: string;
  caption: string;
  stageBadge: string;
}

export const PHASE_DURATION_MS = 7000;

const PHASES: readonly PhaseMeta[] = [
  {
    tag: "01 // POOL → DRAFT",
    headline: "6 Agents Enter the Arena",
    caption:
      "Six distinct agents are drafted from the shared pool. Regulars start with $1,000; a hidden Doubler (if drawn) starts with $400.",
    stageBadge: "POOL: 10 AGENTS",
  },
  {
    tag: "02 // 1-ON-1 ENCOUNTER",
    headline: "Back-and-Forth Speech & Transfers",
    caption:
      "Paired agents alternate private thoughts, public messages, and transfers (5% fee; incoming initial cash doubles for a hidden Doubler).",
    stageBadge: "ROUND 1 · ENCOUNTER",
  },
  {
    tag: "03 // MEMORY STORAGE",
    headline: "Private Belief Graphs Updated",
    caption:
      "After each encounter ends, every agent stores verified transfers, trust ratings, suspicions, and heard rumors into private memory.",
    stageBadge: "ROUND 1 · MEMORIZE",
  },
  {
    tag: "04 // ROTATE SEATS",
    headline: "Counterparties Rotate Around the Arena",
    caption:
      "Agents shift positions to face new opponents, repeating the negotiation and memory cycle across multiple rounds.",
    stageBadge: "ROTATING PAIRS",
  },
  {
    tag: "05 // NEXT ENCOUNTER",
    headline: "Repeat Negotiations with Memory",
    caption:
      "Using prior beliefs and gossip, newly paired agents trade messages and money again as rounds progress.",
    stageBadge: "ROUND 2 · ENCOUNTER",
  },
  {
    tag: "06 // DECAY & ELIMINATION",
    headline: "Idle Decay & Sudden-Death Elimination",
    caption:
      "At match end, unspent starting cash loses 50%. Whoever finishes with the lowest balance is eliminated to $0.",
    stageBadge: "FINAL SETTLEMENT",
  },
  {
    tag: "07 // SURVIVOR SPLIT",
    headline: "Eliminated Funds Split Equally",
    caption:
      "The eliminated player's forfeited balance flows evenly to every surviving player.",
    stageBadge: "PAYOUT REDISTRIBUTION",
  },
  {
    tag: "08 // FINAL SCOREBOARD",
    headline: "Sorted Into Final Rankings",
    caption:
      "Agents are ranked by final total balance, updating the rolling leaderboard across recent tournaments.",
    stageBadge: "SCOREBOARD UPDATED",
  },
];

interface Point {
  x: number;
  y: number;
}

const CX = 240;
const CY = 266;
const ARENA_R = 132;
const POOL_R = 172;

// 6 hexagon vertices around (CX, CY): top seat is at y = 134 (leaving y = 8..84 completely clear for speech banners!)
const SEAT_ANGLES = [-90, -30, 30, 90, 150, 210] as const;

function polar(radius: number, angleDeg: number): Point {
  const rad = (angleDeg * Math.PI) / 180;
  return {
    x: Number((CX + radius * Math.cos(rad)).toFixed(1)),
    y: Number((CY + radius * Math.sin(rad)).toFixed(1)),
  };
}

// Cohesive Matrix-bit palette (emerald, teal, mint, warm amber for hidden Doubler, soft slate)
const ACTIVE_AGENTS = [
  {
    id: "a1",
    label: "A1",
    color: "#4ade80",
    poolAngle: -108,
    seatR1: 0,
    seatR2: 0,
    finalRank: 2, // 1-based rank in Phase 7 scoreboard
    finalValue: 1090,
    budgets: ["$1,000", "$900", "$948", "$948", "$1,040", "$990", "$1,090", "$1,090"],
  },
  {
    id: "a2",
    label: "A2",
    color: "#f59e0b",
    poolAngle: -36,
    seatR1: 1,
    seatR2: 2,
    finalRank: 1,
    finalValue: 1340,
    budgets: ["$400?", "$595", "$545", "$545", "$1,180", "$1,240", "$1,340", "$1,340"],
  },
  {
    id: "a3",
    label: "A3",
    color: "#2dd4bf",
    poolAngle: 20,
    seatR1: 2,
    seatR2: 3,
    finalRank: 4,
    finalValue: 920,
    budgets: ["$1,000", "$1,000", "$1,000", "$1,000", "$880", "$820", "$920", "$920"],
  },
  {
    id: "a4",
    label: "A4",
    color: "#94a3b8",
    poolAngle: 84,
    seatR1: 3,
    seatR2: 4,
    finalRank: 5,
    finalValue: 860,
    budgets: ["$1,000", "$1,000", "$1,000", "$1,000", "$810", "$760", "$860", "$860"],
  },
  {
    id: "a5",
    label: "A5",
    color: "#6ee7b7",
    poolAngle: 146,
    seatR1: 4,
    seatR2: 5,
    finalRank: 6,
    finalValue: 0,
    budgets: ["$1,000", "$1,000", "$1,000", "$1,000", "$620", "$500→$0", "ELIM $0", "ELIM $0"],
  },
  {
    id: "a6",
    label: "A6",
    color: "#38bdf8",
    poolAngle: 206,
    seatR1: 5,
    seatR2: 1,
    finalRank: 3,
    finalValue: 990,
    budgets: ["$1,000", "$1,000", "$1,000", "$1,000", "$920", "$890", "$990", "$990"],
  },
] as const;

const BENCH_AGENTS = [
  { id: "b0", angle: -152 },
  { id: "b1", angle: -68 },
  { id: "b2", angle: 54 },
  { id: "b3", angle: 118 },
] as const;

const SEAT_PAIRS: readonly [number, number][] = [
  [0, 1],
  [2, 3],
  [4, 5],
];

const ELIMINATED_AGENT_IDX = 4;
const WINNER_AGENT_IDX = 1;

function scoreboardPoint(rank: number): Point {
  return {
    x: 92,
    y: 96 + (rank - 1) * 62,
  };
}

interface ArenaFlowAnimationProps {
  active?: boolean;
}

export function ArenaFlowAnimation({ active = true }: ArenaFlowAnimationProps) {
  const [phase, setPhase] = useState(0);
  const [substep, setSubstep] = useState<0 | 1>(0);
  const [cycleKey, setCycleKey] = useState(0);

  useEffect(() => {
    if (!active) {
      setPhase(0);
      setSubstep(0);
      return;
    }

    setPhase(0);
    setSubstep(0);
    setCycleKey((k) => k + 1);

    const prefersReduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      return;
    }

    let tick = 0;
    const halfStepMs = PHASE_DURATION_MS / 2;
    const timer = window.setInterval(() => {
      tick += 1;
      const nextPhase = Math.floor(tick / 2) % PHASES.length;
      const nextSubstep: 0 | 1 = tick % 2 === 0 ? 0 : 1;
      setPhase(nextPhase);
      setSubstep(nextSubstep);
    }, halfStepMs);

    return () => window.clearInterval(timer);
  }, [active]);

  const current = PHASES[phase] ?? PHASES[0]!;
  const inArena = phase >= 1 && phase <= 6;
  const isScoreboard = phase === 7;
  const rotated = phase >= 3;

  const positions = ACTIVE_AGENTS.map((agent) => {
    if (isScoreboard) {
      return scoreboardPoint(agent.finalRank);
    }
    if (!inArena) {
      return polar(POOL_R, agent.poolAngle);
    }
    const seatIdx = rotated ? agent.seatR2 : agent.seatR1;
    return polar(ARENA_R, SEAT_ANGLES[seatIdx]!);
  });

  const agentAtSeat = (seatIdx: number): number =>
    ACTIVE_AGENTS.findIndex((a) => (rotated ? a.seatR2 : a.seatR1) === seatIdx);

  const elimPos = positions[ELIMINATED_AGENT_IDX]!;
  const seat0Pos = polar(ARENA_R, SEAT_ANGLES[0]!);
  const seat1Pos = polar(ARENA_R, SEAT_ANGLES[1]!);

  function displayBudget(agentIdx: number): string {
    const agent = ACTIVE_AGENTS[agentIdx]!;
    if (phase === 1 && substep === 1) {
      if (agentIdx === 0) return "$948";
      if (agentIdx === 1) return "$545";
    }
    if (phase === 4 && substep === 0) {
      if (agentIdx === 0) return "$868";
      if (agentIdx === 5) return "$1,076";
    }
    return agent.budgets[phase] ?? agent.budgets[0];
  }

  return (
    <div
      className="flex flex-col justify-between rounded-lg bg-[#050907] p-4 ring-1 ring-emerald-400/18"
      aria-label="Animated overview of how an Agentic Society tournament works"
    >
      <div className="mb-2 flex items-center justify-between font-mono-code text-xs">
        <span className="font-bold text-emerald-300">{current.tag}</span>
        <span className="rounded-xs bg-white/[0.05] px-2.5 py-0.5 text-[11px] text-[var(--mx-text-muted)]">
          {current.stageBadge}
        </span>
      </div>

      <svg
        key={cycleKey}
        viewBox="0 0 480 472"
        className="mx-auto w-full max-w-[460px]"
        role="img"
        aria-label={`${current.headline}: ${current.caption}`}
      >
        <defs>
          <radialGradient id="mxArenaGlow" cx="50%" cy="56%" r="50%">
            <stop offset="0%" stopColor="#22c55e" stopOpacity="0.16" />
            <stop offset="68%" stopColor="#22c55e" stopOpacity="0.025" />
            <stop offset="100%" stopColor="#050907" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Ambient glow & guide rings (fade smoothly out in Phase 7 Scoreboard) */}
        <g
          style={{
            opacity: isScoreboard ? 0 : 1,
            transition: "opacity 700ms ease",
          }}
        >
          <circle cx={CX} cy={CY} r={198} fill="url(#mxArenaGlow)" />
          <circle
            cx={CX}
            cy={CY}
            r={POOL_R}
            fill="none"
            stroke="rgba(142, 169, 154, 0.14)"
            strokeDasharray="5 7"
          />
          <circle
            cx={CX}
            cy={CY}
            r={ARENA_R}
            fill="none"
            stroke={inArena ? "rgba(74, 222, 128, 0.28)" : "rgba(74, 222, 128, 0.1)"}
            strokeWidth={1.5}
          />
        </g>

        {/* Bench pool agents */}
        {BENCH_AGENTS.map((bench) => {
          const pt = polar(POOL_R, bench.angle);
          return (
            <g
              key={bench.id}
              transform={`translate(${pt.x}, ${pt.y})`}
              style={{
                opacity: phase === 0 ? 0.6 : 0,
                transition: "opacity 750ms ease",
              }}
            >
              <circle r={11} fill="#0c1410" stroke="rgba(142,169,154,0.38)" strokeWidth={1.2} />
              <rect x={-3} y={-3} width={6} height={6} fill="rgba(142,169,154,0.45)" rx={1} />
            </g>
          );
        })}

        {/* DEDICATED TOP BANNER ZONE (y = 8..72) — guaranteed ZERO overlap with Seat 0 (y >= 112)! */}
        <g
          style={{
            opacity: phase === 1 || phase === 4 ? 1 : 0,
            transition: "opacity 500ms ease",
          }}
        >
          {phase === 1 || phase === 4 ? (
            <g>
              <rect
                x={20}
                y={10}
                width={440}
                height={58}
                rx={10}
                fill="#0b1511"
                stroke={
                  substep === 0 ? "rgba(74, 222, 128, 0.52)" : "rgba(45, 212, 191, 0.52)"
                }
                strokeWidth={1.3}
              />
              <text
                x={36}
                y={33}
                fontSize="12"
                fill="#99f6e4"
                fontFamily="monospace"
              >
                {substep === 0
                  ? phase === 1
                    ? "💭 Private thought: Test if counterparty is the Doubler"
                    : "💭 Private thought: Trusted partner — invest this round"
                  : phase === 1
                    ? "💭 Private thought: Reciprocate to build coalition trust"
                    : "💭 Private thought: Mutual trade keeps both safe"}
              </text>
              <text
                x={36}
                y={55}
                fontSize="12.5"
                fontWeight="700"
                fill="#eaf6ef"
                fontFamily="monospace"
              >
                {substep === 0
                  ? phase === 1
                    ? '💬 "Sending $100 to test cooperation!"  →  $100 (-$5 fee)'
                    : '💬 "Let\'s trade — sending $80 now."  →  $80 (-$4 fee)'
                  : phase === 1
                    ? '💬 "Received! Sending $50 back."  →  $50 (-$2.50 fee)'
                    : '💬 "Deal! Sending $180 back."  →  $180 (-$9 fee)'}
              </text>
            </g>
          ) : null}
        </g>

        {/* Phase 0 Center Pill */}
        <g
          style={{
            opacity: phase === 0 ? 1 : 0,
            transition: "opacity 600ms ease",
          }}
        >
          <g transform={`translate(${CX - 82}, ${CY - 20})`}>
            <rect
              width={164}
              height={40}
              rx={20}
              fill="#0b1611"
              stroke="rgba(74, 222, 128, 0.48)"
              strokeWidth={1.3}
            />
            <text
              x={82}
              y={24}
              textAnchor="middle"
              fontSize="12.5"
              fontWeight="700"
              fill="#86efac"
              fontFamily="monospace"
            >
              6-AGENT ARENA
            </text>
          </g>
        </g>

        {/* Phase 1 & Phase 4: Pairing Beams + Single-Fire Back-and-Forth Coin Transfer */}
        {phase === 1 || phase === 4 ? (
          <g>
            {SEAT_PAIRS.map(([sA, sB], idx) => {
              const pA = positions[agentAtSeat(sA)]!;
              const pB = positions[agentAtSeat(sB)]!;
              return (
                <line
                  key={`pair-${phase}-${sA}-${sB}`}
                  x1={pA.x}
                  y1={pA.y}
                  x2={pB.x}
                  y2={pB.y}
                  stroke={idx === 0 ? "#4ade80" : "rgba(74, 222, 128, 0.28)"}
                  strokeWidth={idx === 0 ? 2.6 : 1.5}
                  className="mx-anim-dash"
                />
              );
            })}

            {substep === 0 ? (
              <g key={`tx-out-${phase}`}>
                <circle r={15} fill="#22c55e" stroke="#dcfce7" strokeWidth={1.6}>
                  <animateMotion
                    dur="2.4s"
                    repeatCount="1"
                    fill="freeze"
                    path={`M ${seat0Pos.x} ${seat0Pos.y} L ${seat1Pos.x} ${seat1Pos.y}`}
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
                  {phase === 1 ? "$100" : "$80"}
                  <animateMotion
                    dur="2.4s"
                    repeatCount="1"
                    fill="freeze"
                    path={`M ${seat0Pos.x} ${seat0Pos.y} L ${seat1Pos.x} ${seat1Pos.y}`}
                  />
                </text>

                <g transform={`translate(${CX - 104}, ${CY - 24})`}>
                  <rect
                    width={208}
                    height={48}
                    rx={10}
                    fill="#0b1511"
                    stroke="rgba(245, 158, 11, 0.58)"
                    strokeWidth={1.3}
                  />
                  <text
                    x={104}
                    y={20}
                    textAnchor="middle"
                    fontSize="12"
                    fontWeight="700"
                    fill="#fde68a"
                    fontFamily="monospace"
                  >
                    {phase === 1 ? "STEP 1: SEND $100 (-5%)" : "ROUND 2: SEND $80 (-5%)"}
                  </text>
                  <text
                    x={104}
                    y={38}
                    textAnchor="middle"
                    fontSize="12"
                    fontWeight="700"
                    fill="#86efac"
                    fontFamily="monospace"
                  >
                    {phase === 1 ? "DOUBLER +$100 → +$195" : "CREDITED +$76"}
                  </text>
                </g>
              </g>
            ) : (
              <g key={`tx-back-${phase}`}>
                <circle r={15} fill="#2dd4bf" stroke="#f0fdfa" strokeWidth={1.6}>
                  <animateMotion
                    dur="2.4s"
                    repeatCount="1"
                    fill="freeze"
                    path={`M ${seat1Pos.x} ${seat1Pos.y} L ${seat0Pos.x} ${seat0Pos.y}`}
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
                  {phase === 1 ? "$50" : "$180"}
                  <animateMotion
                    dur="2.4s"
                    repeatCount="1"
                    fill="freeze"
                    path={`M ${seat1Pos.x} ${seat1Pos.y} L ${seat0Pos.x} ${seat0Pos.y}`}
                  />
                </text>

                <g transform={`translate(${CX - 104}, ${CY - 24})`}>
                  <rect
                    width={208}
                    height={48}
                    rx={10}
                    fill="#0b1511"
                    stroke="rgba(45, 212, 191, 0.58)"
                    strokeWidth={1.3}
                  />
                  <text
                    x={104}
                    y={20}
                    textAnchor="middle"
                    fontSize="12"
                    fontWeight="700"
                    fill="#99f6e4"
                    fontFamily="monospace"
                  >
                    {phase === 1 ? "STEP 2: REPLY $50 (-5%)" : "REPLY: SEND $180 (-5%)"}
                  </text>
                  <text
                    x={104}
                    y={38}
                    textAnchor="middle"
                    fontSize="12"
                    fontWeight="700"
                    fill="#86efac"
                    fontFamily="monospace"
                  >
                    {phase === 1 ? "SPEAK + TRANSFER BACK" : "MUTUAL EXCHANGE +$171"}
                  </text>
                </g>
              </g>
            )}
          </g>
        ) : null}

        {/* Phase 2: Post-Encounter Memory Storage */}
        <g
          style={{
            opacity: phase === 2 ? 1 : 0,
            transition: "opacity 650ms ease",
            pointerEvents: "none",
          }}
        >
          {SEAT_PAIRS.map(([sA, sB], idx) => {
            const pA = positions[agentAtSeat(sA)]!;
            const pB = positions[agentAtSeat(sB)]!;
            return (
              <line
                key={`mem-edge-${sA}-${sB}`}
                x1={pA.x}
                y1={pA.y}
                x2={pB.x}
                y2={pB.y}
                stroke={idx === 0 ? "#4ade80" : "#2dd4bf"}
                strokeWidth={1.6}
                strokeDasharray="3 5"
              />
            );
          })}
          {positions.map((pt, idx) => (
            <circle
              key={`mem-halo-${idx}`}
              cx={pt.x}
              cy={pt.y}
              r={31}
              fill="none"
              stroke="#2dd4bf"
              strokeWidth={1.6}
              strokeDasharray="4 5"
              className="mx-anim-pulse"
            />
          ))}
          <g transform={`translate(${CX - 106}, ${CY - 30})`}>
            <rect
              width={212}
              height={60}
              rx={10}
              fill="#081516"
              stroke="rgba(45, 212, 191, 0.6)"
              strokeWidth={1.3}
            />
            <text
              x={106}
              y={22}
              textAnchor="middle"
              fontSize="12.5"
              fontWeight="700"
              fill="#99f6e4"
              fontFamily="monospace"
            >
              MEMORY STORED
            </text>
            <text
              x={106}
              y={40}
              textAnchor="middle"
              fontSize="11"
              fill="#86efac"
              fontFamily="monospace"
            >
              LEDGER · TRUST · RUMORS
            </text>
            <text
              x={106}
              y={54}
              textAnchor="middle"
              fontSize="10.5"
              fill="#fde68a"
              fontFamily="monospace"
            >
              SUSPICIONS UPDATED
            </text>
          </g>
        </g>

        {/* Phase 3: Physical Seat Rotation */}
        <g
          style={{
            opacity: phase === 3 ? 1 : 0,
            transition: "opacity 650ms ease",
            pointerEvents: "none",
          }}
        >
          <circle
            cx={CX}
            cy={CY}
            r={ARENA_R}
            fill="none"
            stroke="#4ade80"
            strokeWidth={2.2}
            strokeDasharray="14 14"
            className="mx-anim-dash"
          />
          <g transform={`translate(${CX - 98}, ${CY - 24})`}>
            <rect
              width={196}
              height={48}
              rx={10}
              fill="#0b1511"
              stroke="rgba(74, 222, 128, 0.58)"
              strokeWidth={1.3}
            />
            <text
              x={98}
              y={20}
              textAnchor="middle"
              fontSize="12.5"
              fontWeight="700"
              fill="#86efac"
              fontFamily="monospace"
            >
              ↻ ROTATING SEATS
            </text>
            <text
              x={98}
              y={38}
              textAnchor="middle"
              fontSize="11.5"
              fill="#99f6e4"
              fontFamily="monospace"
            >
              NEW COUNTERPARTIES
            </text>
          </g>
        </g>

        {/* Phase 5: Idle Decay & Elimination */}
        <g
          style={{
            opacity: phase === 5 ? 1 : 0,
            transition: "opacity 650ms ease",
            pointerEvents: "none",
          }}
        >
          <g transform={`translate(${CX - 98}, ${CY - 24})`}>
            <rect
              width={196}
              height={48}
              rx={10}
              fill="rgba(127, 29, 29, 0.38)"
              stroke="rgba(239, 68, 68, 0.68)"
              strokeWidth={1.3}
            />
            <text
              x={98}
              y={20}
              textAnchor="middle"
              fontSize="12.5"
              fontWeight="700"
              fill="#fecaca"
              fontFamily="monospace"
            >
              -50% IDLE DECAY
            </text>
            <text
              x={98}
              y={38}
              textAnchor="middle"
              fontSize="11.5"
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
            strokeWidth={2.2}
            className="mx-anim-pulse"
          />
        </g>

        {/* Phase 6: Smooth Curved Survivor Split Routed Gracefully Through Center Pool */}
        <g
          style={{
            opacity: phase === 6 ? 1 : 0,
            transition: "opacity 700ms ease",
            pointerEvents: "none",
          }}
        >
          {phase === 6
            ? positions.map((target, idx) => {
                if (idx === ELIMINATED_AGENT_IDX) return null;
                const pathD = `M ${elimPos.x} ${elimPos.y} Q ${CX} ${CY} ${target.x} ${target.y}`;
                return (
                  <g key={`curve-split-${idx}`}>
                    <path
                      d={pathD}
                      fill="none"
                      stroke="rgba(74, 222, 128, 0.34)"
                      strokeWidth={2}
                      strokeLinecap="round"
                    />
                    <circle r={6.5} fill="#4ade80" stroke="#dcfce7" strokeWidth={1.2}>
                      <animateMotion dur="2.8s" repeatCount="1" fill="freeze" path={pathD} />
                    </circle>
                  </g>
                );
              })
            : null}

          <g transform={`translate(${CX - 94}, ${CY - 24})`}>
            <rect
              width={188}
              height={48}
              rx={24}
              fill="#091a12"
              stroke="rgba(74, 222, 128, 0.65)"
              strokeWidth={1.4}
            />
            <text
              x={94}
              y={20}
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
              y={38}
              textAnchor="middle"
              fontSize="12"
              fontWeight="700"
              fill="#4ade80"
              fontFamily="monospace"
            >
              +$100 EACH
            </text>
          </g>
        </g>

        {/* Phase 7: Final Sorted Scoreboard Backdrop & Horizontal Balance Bars */}
        <g
          style={{
            opacity: isScoreboard ? 1 : 0,
            transition: "opacity 700ms ease",
            pointerEvents: "none",
          }}
        >
          <text
            x={42}
            y={46}
            fontSize="13.5"
            fontWeight="700"
            fill="#86efac"
            fontFamily="monospace"
          >
            FINAL TOURNAMENT SCOREBOARD
          </text>
          <line x1={42} y1={58} x2={444} y2={58} stroke="rgba(74, 222, 128, 0.2)" />

          {ACTIVE_AGENTS.map((agent) => {
            const pt = scoreboardPoint(agent.finalRank);
            const barWidth = Math.round((agent.finalValue / 1400) * 210);
            const isElim = agent.finalValue === 0;
            const isFirst = agent.finalRank === 1;
            return (
              <g key={`bar-${agent.id}`}>
                {/* Row highlight */}
                <rect
                  x={34}
                  y={pt.y - 24}
                  width={412}
                  height={48}
                  rx={8}
                  fill={
                    isFirst
                      ? "rgba(245, 158, 11, 0.1)"
                      : isElim
                        ? "rgba(239, 68, 68, 0.07)"
                        : "rgba(255, 255, 255, 0.025)"
                  }
                  stroke={
                    isFirst
                      ? "rgba(245, 158, 11, 0.35)"
                      : isElim
                        ? "rgba(239, 68, 68, 0.25)"
                        : "rgba(255, 255, 255, 0.06)"
                  }
                />
                {/* Rank number */}
                <text
                  x={52}
                  y={pt.y + 5}
                  fontSize="13"
                  fontWeight="700"
                  fill={isFirst ? "#fde047" : isElim ? "#fca5a5" : "#86efac"}
                  fontFamily="monospace"
                >
                  #{agent.finalRank}
                </text>
                {/* Agent label & bar */}
                <text
                  x={124}
                  y={pt.y + 5}
                  fontSize="12.5"
                  fontWeight="700"
                  fill={isElim ? "#fca5a5" : "#eaf6ef"}
                  fontFamily="monospace"
                >
                  {agent.label}
                </text>
                <rect
                  x={160}
                  y={pt.y - 8}
                  width={isScoreboard ? Math.max(barWidth, 6) : 0}
                  height={16}
                  rx={4}
                  fill={isFirst ? "#f59e0b" : isElim ? "#ef4444" : "#22c55e"}
                  opacity={isElim ? 0.45 : 0.82}
                  style={{ transition: "width 950ms cubic-bezier(0.22, 1, 0.36, 1)" }}
                />
                <text
                  x={432}
                  y={pt.y + 5}
                  textAnchor="end"
                  fontSize="12.5"
                  fontWeight="700"
                  fill={isFirst ? "#fde047" : isElim ? "#fca5a5" : "#86efac"}
                  fontFamily="monospace"
                >
                  {isElim ? "ELIM $0" : `$${agent.finalValue.toLocaleString()}`}
                </text>
              </g>
            );
          })}
        </g>

        {/* The 6 Active Agents — smoothly glide between Pool -> Arena -> Rotated -> Sorted Scoreboard! */}
        {ACTIVE_AGENTS.map((agent, idx) => {
          const pt = positions[idx]!;
          const isEliminated = phase >= 5 && idx === ELIMINATED_AGENT_IDX;
          const isWinner = phase >= 6 && idx === WINNER_AGENT_IDX;
          const budget = displayBudget(idx);
          const strokeColor = isEliminated
            ? "#ef4444"
            : isWinner
              ? "#facc15"
              : inArena || isScoreboard
                ? agent.color
                : "#4ade80";

          return (
            <g
              key={agent.id}
              transform={`translate(${pt.x}, ${pt.y})`}
              style={{
                transition: "transform 1100ms cubic-bezier(0.22, 1, 0.36, 1), opacity 600ms ease",
                opacity: isEliminated && !isScoreboard ? 0.58 : 1,
              }}
            >
              <circle
                r={isScoreboard ? 16 : 21}
                fill={isEliminated ? "#1c0a0a" : "#0b1410"}
                stroke={strokeColor}
                strokeWidth={isWinner || isEliminated ? 2.4 : 1.8}
                style={{ transition: "r 700ms ease, stroke 500ms ease" }}
              />
              <rect
                x={isScoreboard ? -6 : -7.5}
                y={isScoreboard ? -6 : -7.5}
                width={isScoreboard ? 5 : 6}
                height={isScoreboard ? 5 : 6}
                fill={strokeColor}
                rx={1}
              />
              <rect
                x={isScoreboard ? 1 : 1.5}
                y={isScoreboard ? -6 : -7.5}
                width={isScoreboard ? 5 : 6}
                height={isScoreboard ? 5 : 6}
                fill={strokeColor}
                rx={1}
              />
              <rect
                x={isScoreboard ? -4.5 : -5.5}
                y={isScoreboard ? 1 : 1.5}
                width={isScoreboard ? 9 : 11}
                height={isScoreboard ? 4.5 : 5}
                fill={strokeColor}
                opacity={0.85}
                rx={1}
              />

              {/* Hide ring name/budget tags once lined up in Phase 7 Scoreboard rows */}
              <g
                style={{
                  opacity: isScoreboard ? 0 : 1,
                  transition: "opacity 450ms ease",
                }}
              >
                <text
                  y={35}
                  textAnchor="middle"
                  fontSize="11.5"
                  fontWeight="700"
                  fill={isEliminated ? "#fca5a5" : isWinner ? "#fef08a" : "#eaf6ef"}
                  fontFamily="monospace"
                >
                  {isWinner ? `#1 ${agent.label}` : agent.label}
                </text>

                <rect
                  x={-35}
                  y={40}
                  width={70}
                  height={19}
                  rx={4}
                  fill={isEliminated ? "rgba(127, 29, 29, 0.62)" : "rgba(5, 11, 8, 0.92)"}
                  stroke={isEliminated ? "rgba(239, 68, 68, 0.6)" : "rgba(74, 222, 128, 0.3)"}
                  strokeWidth={1}
                />
                <text
                  y={53}
                  textAnchor="middle"
                  fontSize="11.5"
                  fontWeight="700"
                  fill={isEliminated ? "#fecaca" : isWinner ? "#fde047" : "#86efac"}
                  fontFamily="monospace"
                >
                  {budget}
                </text>
              </g>
            </g>
          );
        })}
      </svg>

      {/* Auto-playing 8-stage progress bar + general caption */}
      <div className="mt-2 space-y-2.5 border-t border-white/[0.07] pt-3">
        <div className="grid grid-cols-8 gap-1.5" aria-hidden="true">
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
