import { useMemo, useState } from "react";
import type { AgentBalanceSeries, TournamentParticipantSummary } from "../api/types";
import { AgentIcon } from "./AgentIcon";

interface BalanceHistoryChartProps {
  participants: TournamentParticipantSummary[];
  balanceHistory: AgentBalanceSeries[];
  colorByAgentId: Map<string, string>;
  activePovId: string | null;
  tournamentStatus: "running" | "completed" | "failed";
  onSelectPov: (agentId: string) => void;
}

const CHART_W = 860;
const CHART_H = 188;
const PAD_L = 54;
const PAD_R = 18;
const PAD_T = 10;
const PAD_B = 28;
const PLOT_W = CHART_W - PAD_L - PAD_R;
const PLOT_H = CHART_H - PAD_T - PAD_B;

function computeNiceMax(rawMax: number): number {
  const base = Math.max(rawMax, 1000);
  const step = base <= 1500 ? 250 : base <= 3000 ? 500 : 1000;
  return Math.ceil((base * 1.06) / step) * step;
}

function buildXAxisTicks(maxInteraction: number, hasSettlement: boolean): Array<{ idx: number; label: string }> {
  if (maxInteraction <= 0) {
    return [{ idx: 0, label: "Start" }];
  }
  const step =
    maxInteraction <= 6
      ? 1
      : maxInteraction <= 16
        ? 2
        : maxInteraction <= 35
          ? 5
          : 10;
  const ticks: Array<{ idx: number; label: string }> = [{ idx: 0, label: "0" }];
  for (let i = step; i <= maxInteraction; i += step) {
    ticks.push({ idx: i, label: String(i) });
  }
  if (ticks[ticks.length - 1]?.idx !== maxInteraction) {
    ticks.push({ idx: maxInteraction, label: String(maxInteraction) });
  }
  if (hasSettlement) {
    ticks.push({ idx: maxInteraction + 1, label: "Final" });
  }
  return ticks;
}

export function BalanceHistoryChart({
  participants,
  balanceHistory,
  colorByAgentId,
  activePovId,
  tournamentStatus,
  onSelectPov,
}: BalanceHistoryChartProps) {
  const [hoveredAgentId, setHoveredAgentId] = useState<string | null>(null);
  const [scrubIndex, setScrubIndex] = useState<number | null>(null);

  const seriesById = useMemo(() => {
    const map = new Map<string, AgentBalanceSeries>();
    for (const s of balanceHistory) {
      map.set(s.agent_id, s);
    }
    return map;
  }, [balanceHistory]);

  const { maxPoints, maxInteraction, hasSettlement, yMax } = useMemo(() => {
    let pts = 0;
    let maxInt = 0;
    let maxVal = 1000;
    let settled = false;
    for (const s of balanceHistory) {
      if (s.balances.length > pts) {
        pts = s.balances.length;
      }
      if (s.interaction_count > maxInt) {
        maxInt = s.interaction_count;
      }
      if (s.balances.length > s.interaction_count + 1) {
        settled = true;
      }
      for (const raw of s.balances) {
        const val = Number(raw);
        if (Number.isFinite(val) && val > maxVal) {
          maxVal = val;
        }
      }
    }
    return {
      maxPoints: pts,
      maxInteraction: maxInt,
      hasSettlement: settled,
      yMax: computeNiceMax(maxVal),
    };
  }, [balanceHistory]);

  if (balanceHistory.length === 0 || maxPoints <= 1) {
    return (
      <div className="flex h-full items-center justify-center text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
        {tournamentStatus === "running"
          ? "BALANCE TRAJECTORY UNLOCKS WHEN TOURNAMENT COMPLETES."
          : "NO BALANCE HISTORY AVAILABLE FOR THIS TOURNAMENT."}
      </div>
    );
  }

  const maxIdx = Math.max(maxPoints - 1, 1);
  const xFor = (idx: number): number => PAD_L + (idx / maxIdx) * PLOT_W;
  const yFor = (val: number): number => PAD_T + PLOT_H - (Math.max(0, val) / yMax) * PLOT_H;

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((frac) => Math.round(yMax * frac));
  const xTicks = buildXAxisTicks(maxInteraction, hasSettlement);
  const effectiveScrubIdx =
    scrubIndex !== null ? Math.min(Math.max(scrubIndex, 0), maxIdx) : null;

  const scrubLabel =
    effectiveScrubIdx === null
      ? "FINAL BALANCES"
      : effectiveScrubIdx === 0
        ? "START (INTERACTION 0)"
        : hasSettlement && effectiveScrubIdx === maxIdx
          ? "FINAL SETTLEMENT (AFTER DECAY & REDISTRIBUTION)"
          : `AFTER INTERACTION #${effectiveScrubIdx}`;

  function handlePointerMove(event: React.MouseEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) {
      return;
    }
    const relX = ((event.clientX - rect.left) / rect.width) * CHART_W;
    const clamped = Math.min(Math.max(relX, PAD_L), PAD_L + PLOT_W);
    const ratio = (clamped - PAD_L) / PLOT_W;
    setScrubIndex(Math.round(ratio * maxIdx));
  }

  return (
    <div className="flex h-full flex-col justify-between gap-1.5">
      {/* Header Telemetry Bar */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 font-mono-code text-[11px]">
        <span className="font-semibold tracking-wider text-emerald-200/90">
          BALANCE OVER INTERACTIONS
        </span>
        <span className="tabular-nums text-[var(--mx-text-muted)]">{scrubLabel}</span>
      </div>

      {/* Responsive Matrix SVG Line Chart (Sized to match Scoreboard height) */}
      <figure className="m-0 min-h-0 flex-1">
        <svg
          viewBox={`0 0 ${CHART_W} ${CHART_H}`}
          preserveAspectRatio="xMidYMid meet"
          className="h-full w-full select-none"
          role="img"
          aria-label="Agent balance progression across tournament interactions"
          onMouseMove={handlePointerMove}
          onMouseLeave={() => setScrubIndex(null)}
        >
          {/* Horizontal Gridlines & Y-Axis Labels */}
          {yTicks.map((tickVal) => {
            const y = yFor(tickVal);
            return (
              <g key={`y-${tickVal}`}>
                <line
                  x1={PAD_L}
                  y1={y}
                  x2={CHART_W - PAD_R}
                  y2={y}
                  stroke={tickVal === 0 ? "rgba(255,255,255,0.14)" : "rgba(255,255,255,0.06)"}
                  strokeDasharray={tickVal === 0 ? undefined : "3 5"}
                />
                <text
                  x={PAD_L - 8}
                  y={y + 3.5}
                  textAnchor="end"
                  fontSize="10"
                  fill="#8ea99a"
                  fontFamily="monospace"
                >
                  ${tickVal}
                </text>
              </g>
            );
          })}

          {/* Settlement Divider Line (separates gameplay interactions from Final decay/redistribution) */}
          {hasSettlement && maxInteraction > 0 ? (
            <line
              x1={xFor(maxInteraction)}
              y1={PAD_T}
              x2={xFor(maxInteraction)}
              y2={PAD_T + PLOT_H}
              stroke="rgba(251, 191, 36, 0.25)"
              strokeDasharray="4 4"
            />
          ) : null}

          {/* X-Axis Ticks & Labels */}
          {xTicks.map((tick) => {
            const x = xFor(tick.idx);
            const isFinalTick = tick.label === "Final";
            return (
              <g key={`x-${tick.idx}-${tick.label}`}>
                <line
                  x1={x}
                  y1={PAD_T + PLOT_H}
                  x2={x}
                  y2={PAD_T + PLOT_H + 4}
                  stroke="rgba(255,255,255,0.18)"
                />
                <text
                  x={x}
                  y={CHART_H - 10}
                  textAnchor="middle"
                  fontSize="9.5"
                  fontWeight={isFinalTick ? "700" : "400"}
                  fill={isFinalTick ? "#fde68a" : "#8ea99a"}
                  fontFamily="monospace"
                >
                  {tick.label}
                </text>
              </g>
            );
          })}

          {/* X-Axis Caption */}
          <text
            x={PAD_L + PLOT_W / 2}
            y={CHART_H - 1}
            textAnchor="middle"
            fontSize="8.5"
            fill="rgba(142, 169, 154, 0.65)"
            fontFamily="monospace"
          >
            INTERACTION COUNT
          </text>

          {/* Scrub Vertical Crosshair */}
          {effectiveScrubIdx !== null ? (
            <line
              x1={xFor(effectiveScrubIdx)}
              y1={PAD_T}
              x2={xFor(effectiveScrubIdx)}
              y2={PAD_T + PLOT_H}
              stroke="rgba(74, 222, 128, 0.45)"
              strokeWidth={1.2}
              strokeDasharray="3 3"
            />
          ) : null}

          {/* Agent Trajectory Polylines */}
          {participants.map((p) => {
            const series = seriesById.get(p.agent_id);
            if (!series || series.balances.length === 0) {
              return null;
            }
            const color = colorByAgentId.get(p.agent_id) ?? "#4ade80";
            const isHovered = hoveredAgentId === p.agent_id;
            const isActivePov = activePovId === p.agent_id;
            const dimmed = hoveredAgentId !== null && !isHovered;

            const coords = series.balances.map((raw, idx) => {
              const x = xFor(Math.min(idx, maxIdx));
              const y = yFor(Number(raw));
              return { x, y, val: Number(raw) };
            });

            const pointsAttr = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
            const lastPt = coords[coords.length - 1]!;
            const scrubPt =
              effectiveScrubIdx !== null
                ? coords[Math.min(effectiveScrubIdx, coords.length - 1)]!
                : null;

            return (
              <g key={`line-${p.agent_id}`} opacity={dimmed ? 0.22 : 1}>
                <polyline
                  fill="none"
                  stroke={color}
                  strokeWidth={isHovered || isActivePov ? 2.6 : 1.75}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  points={pointsAttr}
                  style={
                    isHovered || isActivePov
                      ? { filter: `drop-shadow(0 0 6px ${color}88)` }
                      : undefined
                  }
                />
                {/* Terminal Dot */}
                <circle
                  cx={lastPt.x}
                  cy={lastPt.y}
                  r={isHovered || isActivePov ? 4 : 3}
                  fill={p.eliminated ? "#ef4444" : color}
                  stroke="#050807"
                  strokeWidth={1.2}
                />
                {/* Active Scrub Dot */}
                {scrubPt ? (
                  <circle
                    cx={scrubPt.x}
                    cy={scrubPt.y}
                    r={4.2}
                    fill={color}
                    stroke="#ffffff"
                    strokeWidth={1.4}
                  />
                ) : null}
              </g>
            );
          })}
        </svg>
      </figure>

      {/* Interactive Consistent-Color Agent Legend (Single Compact Row on Desktop) */}
      <div className="grid shrink-0 grid-cols-2 gap-1 sm:grid-cols-3 lg:grid-cols-6">
        {participants.map((p) => {
          const color = colorByAgentId.get(p.agent_id) ?? "#4ade80";
          const series = seriesById.get(p.agent_id);
          const isActivePov = activePovId === p.agent_id;
          const isHovered = hoveredAgentId === p.agent_id;
          const displayedRaw =
            series && series.balances.length > 0
              ? effectiveScrubIdx !== null
                ? series.balances[Math.min(effectiveScrubIdx, series.balances.length - 1)]
                : series.balances[series.balances.length - 1]
              : p.final_balance;

          return (
            <button
              key={`legend-${p.agent_id}`}
              type="button"
              aria-label={`Balance series: ${p.name}`}
              aria-pressed={isActivePov}
              onMouseEnter={() => setHoveredAgentId(p.agent_id)}
              onMouseLeave={() => setHoveredAgentId(null)}
              onFocus={() => setHoveredAgentId(p.agent_id)}
              onBlur={() => setHoveredAgentId(null)}
              onClick={() => onSelectPov(p.agent_id)}
              title={`${p.name}: ${displayedRaw ? `$${displayedRaw}` : "—"}`}
              className={`flex min-w-0 items-center justify-between gap-1.5 rounded-xs px-2 py-1 text-left font-mono-code text-[10.5px] tabular-nums transition-colors ${
                isActivePov
                  ? "bg-white/[0.08] text-white"
                  : isHovered
                    ? "bg-white/[0.055] text-white"
                    : "bg-white/[0.02] text-[var(--mx-text)] hover:bg-white/[0.05]"
              }`}
              style={{
                boxShadow: isActivePov
                  ? `inset 3px 0 0 ${color}`
                  : `inset 2px 0 0 ${color}99`,
              }}
            >
              <span className="flex min-w-0 items-center gap-1">
                <span
                  aria-hidden="true"
                  className="h-2 w-2 shrink-0 rounded-full"
                  style={{ backgroundColor: color }}
                />
                <AgentIcon iconId={p.icon_id} size={13} className="shrink-0" />
                <span className="truncate font-semibold">{p.name}</span>
                {p.role === "doubler" ? (
                  <span className="shrink-0 text-[8.5px] font-bold text-amber-300">2×</span>
                ) : null}
              </span>
              <span
                className={`shrink-0 font-semibold ${
                  p.eliminated && effectiveScrubIdx === null
                    ? "text-red-300"
                    : "text-emerald-300"
                }`}
              >
                {displayedRaw ? `$${displayedRaw}` : "—"}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
