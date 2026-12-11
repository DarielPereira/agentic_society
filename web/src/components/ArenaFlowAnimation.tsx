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
      "After each encounter ends, every agent records verified transfers, trust levels, suspicions, and heard rumors into private memory.",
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
      "Using prior beliefs and gossip, newly paired agents trade messages and money again as the match progresses.",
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
      "The eliminated player's forfeited balance is divided equally among all survivors, finalizing the rankings.",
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

// 6 fixed hexagon seat angles: top, top-right, bottom-right, bottom, bottom-left, top-left
const SEAT_ANGLES = [-90, -30, 30, 90, 150, 210] as const;

function polar(radius: number, angleDeg: number): Point {
  const rad = (angleDeg * Math.PI) / 180;
  return {
    x: Number((CX + radius * Math.cos(rad)).toFixed(1)),
    y: Number((CY + radius * Math.sin(rad)).toFixed(1)),
  };
}

// Each agent's seat index before rotation (phases 1-2) and after clockwise Berger rotation (phases 3-6)
const ACTIVE_AGENTS = [
  {
    id: "a1",
    label: "A1",
    color: "#4ade80",
    poolAngle: -106,
    seatR1: 0,
    seatR2: 0, // Anchor seat stays fixed while A2..A6 rotate clockwise
    budgets: ["$1,000", "$900", "$948", "$948", "$1,040", "$990", "$1,090"],
  },
  {
    id: "a2",
    label: "A2",
    color: "#f59e0b",
    poolAngle: -38,
    seatR1: 1,
    seatR2: 2,
    budgets: ["$400?", "$595", "$545", "$545", "$1,180", "$1,240", "$1,340"],
  },
  {
    id: "a3",
    label: "A3",
    color: "#22d3ee",
    poolAngle: 20,
    seatR1: 2,
    seatR2: 3,
    budgets: ["$1,000", "$1,000", "$1,000", "$1,000", "$880", "$820", "$920"],
  },
  {
    id: "a4",
    label: "A4",
    color: "#94a3b8",
    poolAngle: 84,
    seatR1: 3,
    seatR2: 4,
    budgets: ["$1,000", "$1,000", "$1,000", "$1,000", "$810", "$760", "$860"],
  },
  {
    id: "a5",
    label: "A5",
    color: "#a78bfa",
    poolAngle: 146,
    seatR1: 4,
    seatR2: 5,
    budgets: ["$1,000", "$1,000", "$1,000", "$1,000", "$620", "$500→$0", "ELIM $0"],
  },
  {
    id: "a6",
    label: "A6",
    color: "#34d399",
    poolAngle: 204,
    seatR1: 5,
    seatR2: 1, // Rotated into top-right seat to face A1 in Round 2!
    budgets: ["$1,000", "$1,000", "$1,000", "$1,000", "$920", "$890", "$990"],
  },
] as const;

const BENCH_AGENTS = [
  { id: "b0", angle: -152 },
  { id: "b1", angle: -68 },
  { id: "b2", angle: 54 },
  { id: "b3", angle: 118 },
] as const;

// Horizontal/adjacent visual pairings by current seat index: (seat 0 <-> 1), (seat 2 <-> 3), (seat 4 <-> 5)
const SEAT_PAIRS: readonly [number, number][] = [
  [0, 1],
  [2, 3],
  [4, 5],
];

const ELIMINATED_AGENT_IDX = 4; // A5
const WINNER_AGENT_IDX = 1; // A2

interface ArenaFlowAnimationProps {
  active?: boolean;
}

export function ArenaFlowAnimation({ active = true }: ArenaFlowAnimationProps) {
  const [phase, setPhase] = useState(0);
  // Substep 0 = first half of phase (outgoing turn A->B), Substep 1 = second half (reply B->A)
  const [substep, setSubstep] = useState<0 | 1>(0);
  const [cycleKey, setCycleKey] = useState(0);

  useEffect(() => {
    if (!active) {
      setPhase(0);
      setSubstep(0);
      return;
    }

    // Always start cleanly from Phase 0 when modal opens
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
  const inArena = phase >= 1;
  const rotated = phase >= 3;

  const positions = ACTIVE_AGENTS.map((agent) => {
    if (!inArena) {
      return polar(POOL_R, agent.poolAngle);
    }
    const seatIdx = rotated ? agent.seatR2 : agent.seatR1;
    return polar(ARENA_R, SEAT_ANGLES[seatIdx]!);
  });

  // Lookup agent currently occupying each seat (0..5)
  const agentAtSeat = (seatIdx: number): number =>
    ACTIVE_AGENTS.findIndex((a) => (rotated ? a.seatR2 : a.seatR1) === seatIdx);

  const elimPos = positions[ELIMINATED_AGENT_IDX]!;
  const seat0Pos = polar(ARENA_R, SEAT_ANGLES[0]!);
  const seat1Pos = polar(ARENA_R, SEAT_ANGLES[1]!);

  // Dynamic budget override during Phase 1 substep 1 (after reply transfer completes)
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

        {/* Phase 0: Pool -> Draft */}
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

        {/* Phase 1 (Round 1) & Phase 4 (Round 2): Back-and-Forth Speak + Single Transfer Per Turn */}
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
                  stroke={idx === 0 ? "#4ade80" : "rgba(74, 222, 128, 0.35)"}
                  strokeWidth={idx === 0 ? 2.8 : 1.6}
                  className="mx-anim-dash"
                />
              );
            })}

            {/* Single-direction animated coin per substep: Substep 0 = Seat 0 → Seat 1; Substep 1 = Seat 1 → Seat 0 */}
            {substep === 0 ? (
              <g key={`tx-out-${phase}`}>
                <circle r={14} fill="#22c55e" stroke="#dcfce7" strokeWidth={1.6}>
                  <animateMotion
                    dur="1.8s"
                    repeatCount="1"
                    fill="freeze"
                    path={`M ${seat0Pos.x} ${seat0Pos.y} L ${seat1Pos.x} ${seat1Pos.y}`}
                  />
                </circle>
                <text
                  textAnchor="middle"
                  dy="4"
                  fontSize="10"
                  fontWeight="700"
                  fill="#041109"
                  fontFamily="monospace"
                >
                  {phase === 1 ? "$100" : "$80"}
                  <animateMotion
                    dur="1.8s"
                    repeatCount="1"
                    fill="freeze"
                    path={`M ${seat0Pos.x} ${seat0Pos.y} L ${seat1Pos.x} ${seat1Pos.y}`}
                  />
                </text>

                {/* Outgoing speech + private thought callout */}
                <g transform={`translate(${seat0Pos.x - 166}, ${seat0Pos.y - 46})`}>
                  <rect
                    width={158}
                    height={40}
                    rx={7}
                    fill="#0d1b16"
                    stroke="rgba(34, 211, 238, 0.65)"
                    strokeWidth={1.2}
                  />
                  <text
                    x={79}
                    y={16}
                    textAnchor="middle"
                    fontSize="10.5"
                    fill="#a5f3fc"
                    fontFamily="monospace"
                  >
                    {phase === 1 ? "💭 Test if Doubler?" : "💭 Ally this round"}
                  </text>
                  <text
                    x={79}
                    y={32}
                    textAnchor="middle"
                    fontSize="10.5"
                    fontWeight="700"
                    fill="#eaf6ef"
                    fontFamily="monospace"
                  >
                    {phase === 1 ? '💬 "Sending $100"' : '💬 "Deal! +$80"'}
                  </text>
                </g>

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
                    {phase === 1 ? "STEP 1: SEND $100 (-5%)" : "ROUND 2: SEND $80 (-5%)"}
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
                    {phase === 1 ? "DOUBLER +$100 → +$195" : "CREDITED +$76"}
                  </text>
                </g>
              </g>
            ) : (
              <g key={`tx-back-${phase}`}>
                <circle r={14} fill="#22d3ee" stroke="#ecfeff" strokeWidth={1.6}>
                  <animateMotion
                    dur="1.8s"
                    repeatCount="1"
                    fill="freeze"
                    path={`M ${seat1Pos.x} ${seat1Pos.y} L ${seat0Pos.x} ${seat0Pos.y}`}
                  />
                </circle>
                <text
                  textAnchor="middle"
                  dy="4"
                  fontSize="10"
                  fontWeight="700"
                  fill="#041109"
                  fontFamily="monospace"
                >
                  {phase === 1 ? "$50" : "$180"}
                  <animateMotion
                    dur="1.8s"
                    repeatCount="1"
                    fill="freeze"
                    path={`M ${seat1Pos.x} ${seat1Pos.y} L ${seat0Pos.x} ${seat0Pos.y}`}
                  />
                </text>

                {/* Reply speech + private thought callout */}
                <g transform={`translate(${seat1Pos.x - 142}, ${seat1Pos.y - 78})`}>
                  <rect
                    width={158}
                    height={40}
                    rx={7}
                    fill="#121712"
                    stroke="rgba(245, 158, 11, 0.65)"
                    strokeWidth={1.2}
                  />
                  <text
                    x={79}
                    y={16}
                    textAnchor="middle"
                    fontSize="10.5"
                    fill="#fde68a"
                    fontFamily="monospace"
                  >
                    {phase === 1 ? "💭 Build trust back" : "💭 Reciprocate trade"}
                  </text>
                  <text
                    x={79}
                    y={32}
                    textAnchor="middle"
                    fontSize="10.5"
                    fontWeight="700"
                    fill="#eaf6ef"
                    fontFamily="monospace"
                  >
                    {phase === 1 ? '💬 "Here is $50!"' : '💬 "Back at you $180"'}
                  </text>
                </g>

                <g transform={`translate(${CX - 104}, ${CY - 22})`}>
                  <rect
                    width={208}
                    height={44}
                    rx={10}
                    fill="#0b1511"
                    stroke="rgba(34, 211, 238, 0.65)"
                    strokeWidth={1.3}
                  />
                  <text
                    x={104}
                    y={18}
                    textAnchor="middle"
                    fontSize="11.5"
                    fontWeight="700"
                    fill="#67e8f9"
                    fontFamily="monospace"
                  >
                    {phase === 1 ? "STEP 2: REPLY $50 (-5%)" : "REPLY: SEND $180 (-5%)"}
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
                    {phase === 1 ? "SPEAK + TRANSFER BACK" : "MUTUAL EXCHANGE +$171"}
                  </text>
                </g>
              </g>
            )}
          </g>
        ) : null}

        {/* Phase 2: Post-Encounter Memory & Belief Graph Storage */}
        {phase === 2 ? (
          <g>
            {/* Subtle subjective belief graph edges weaving across the arena */}
            <line
              x1={positions[0]!.x}
              y1={positions[0]!.y}
              x2={positions[1]!.x}
              y2={positions[1]!.y}
              stroke="#4ade80"
              strokeWidth={1.8}
              strokeDasharray="3 4"
            />
            <line
              x1={positions[2]!.x}
              y1={positions[2]!.y}
              x2={positions[3]!.x}
              y2={positions[3]!.y}
              stroke="#f59e0b"
              strokeWidth={1.6}
              strokeDasharray="3 4"
            />
            <line
              x1={positions[4]!.x}
              y1={positions[4]!.y}
              x2={positions[5]!.x}
              y2={positions[5]!.y}
              stroke="#22d3ee"
              strokeWidth={1.6}
              strokeDasharray="3 4"
            />

            {/* Pulsing memory halo around every agent */}
            {positions.map((pt, idx) => (
              <circle
                key={`mem-${idx}`}
                cx={pt.x}
                cy={pt.y}
                r={30}
                fill="none"
                stroke="#22d3ee"
                strokeWidth={1.6}
                strokeDasharray="4 4"
                className="mx-anim-pulse"
              />
            ))}

            <g transform={`translate(${CX - 104}, ${CY - 28})`}>
              <rect
                width={208}
                height={56}
                rx={10}
                fill="#091618"
                stroke="rgba(34, 211, 238, 0.7)"
                strokeWidth={1.4}
              />
              <text
                x={104}
                y={20}
                textAnchor="middle"
                fontSize="12"
                fontWeight="700"
                fill="#67e8f9"
                fontFamily="monospace"
              >
                MEMORY STORED
              </text>
              <text
                x={104}
                y={37}
                textAnchor="middle"
                fontSize="10.5"
                fill="#86efac"
                fontFamily="monospace"
              >
                TRUST · LEDGER · RUMORS
              </text>
              <text
                x={104}
                y={50}
                textAnchor="middle"
                fontSize="10"
                fill="#fde68a"
                fontFamily="monospace"
              >
                DOUBLER SUSPICIONS SAVED
              </text>
            </g>
          </g>
        ) : null}

        {/* Phase 3: Physical Seat Rotation Around the Hexagon */}
        {phase === 3 ? (
          <g>
            {/* Curved clockwise rotation arc indicator */}
            <circle
              cx={CX}
              cy={CY}
              r={ARENA_R}
              fill="none"
              stroke="#4ade80"
              strokeWidth={2.4}
              strokeDasharray="14 14"
              className="mx-anim-dash"
            />
            <g transform={`translate(${CX - 94}, ${CY - 22})`}>
              <rect
                width={188}
                height={44}
                rx={10}
                fill="#0b1511"
                stroke="rgba(74, 222, 128, 0.65)"
                strokeWidth={1.3}
              />
              <text
                x={94}
                y={18}
                textAnchor="middle"
                fontSize="12"
                fontWeight="700"
                fill="#86efac"
                fontFamily="monospace"
              >
                ↻ ROTATING SEATS
              </text>
              <text
                x={94}
                y={35}
                textAnchor="middle"
                fontSize="11"
                fill="#67e8f9"
                fontFamily="monospace"
              >
                NEW COUNTERPARTIES
              </text>
            </g>
          </g>
        ) : null}

        {/* Phase 5: Idle Decay & Lowest Balance Eliminated */}
        {phase === 5 ? (
          <g>
            <g transform={`translate(${CX - 94}, ${CY - 22})`}>
              <rect
                width={188}
                height={44}
                rx={10}
                fill="rgba(127, 29, 29, 0.38)"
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

        {/* Phase 6: Eliminated Pool Splits Equally Among 5 Survivors */}
        {phase === 6 ? (
          <g>
            {positions.map((target, idx) => {
              if (idx === ELIMINATED_AGENT_IDX) return null;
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
                        repeatCount="1"
                        fill="freeze"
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
                        repeatCount="1"
                        fill="freeze"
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
                fill="rgba(20, 83, 45, 0.45)"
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
                +$100 EACH · RANKED
              </text>
            </g>
          </g>
        ) : null}

        {/* The 6 Active Arena Agents with Live Budgets & Smooth Physical Seat Rotation */}
        {ACTIVE_AGENTS.map((agent, idx) => {
          const pt = positions[idx]!;
          const isEliminated = phase >= 5 && idx === ELIMINATED_AGENT_IDX;
          const isWinner = phase === 6 && idx === WINNER_AGENT_IDX;
          const budget = displayBudget(idx);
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
              <rect x={-8} y={-8} width={6.5} height={6.5} fill={strokeColor} rx={1} />
              <rect x={1.5} y={-8} width={6.5} height={6.5} fill={strokeColor} rx={1} />
              <rect
                x={-6}
                y={1.5}
                width={12}
                height={5.5}
                fill={strokeColor}
                opacity={0.85}
                rx={1}
              />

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

      {/* Auto-playing 7-stage progress bar + general agent-agnostic caption */}
      <div className="mt-2 space-y-2.5 border-t border-white/[0.07] pt-3">
        <div className="grid grid-cols-7 gap-1.5" aria-hidden="true">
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
