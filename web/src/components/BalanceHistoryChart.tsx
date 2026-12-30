import { useMemo, useState } from "react";
import type { AgentBalanceSeries, TournamentParticipantSummary } from "../api/types";
import { AgentIcon } from "./AgentIcon";

type BalanceChartMode = "full" | "net";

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
const PAD_L = 62;
const PAD_R = 24;
const PAD_T = 10;
const PAD_B = 28;
const PLOT_W = CHART_W - PAD_L - PAD_R;
const PLOT_H = CHART_H - PAD_T - PAD_B;

function computeNiceBound(absVal: number, minBound = 100): number {
  const base = Math.max(absVal, minBound);
  const step = base <= 300 ? 100 : base <= 1500 ? 250 : base <= 3000 ? 500 : 1000;
  return Math.ceil((base * 1.06) / step) * step;
}

function buildXAxisTicks(
  maxEncounter: number,
  postCount: number,
): Array<{ idx: number; label: string; accent?: "decay" | "split" }> {
  const ticks: Array<{ idx: number; label: string; accent?: "decay" | "split" }> = [
    { idx: 0, label: "0" },
  ];
  if (maxEncounter > 0) {
    const step = maxEncounter <= 12 ? 1 : maxEncounter <= 24 ? 2 : 5;
    for (let i = step; i <= maxEncounter; i += step) {
      ticks.push({ idx: i, label: String(i) });
    }
    if (ticks[ticks.length - 1]?.idx !== maxEncounter) {
      ticks.push({ idx: maxEncounter, label: String(maxEncounter) });
    }
  }
  if (postCount >= 2) {
    ticks.push({ idx: maxEncounter + 1, label: "DECAY", accent: "decay" });
    ticks.push({ idx: maxEncounter + 2, label: "SPLIT", accent: "split" });
  }
  return ticks;
}

function formatAxisTick(val: number, mode: BalanceChartMode): string {
  const rounded = Math.round(val);
  if (mode === "net") {
    if (rounded > 0) return `+$${rounded}`;
    if (rounded < 0) return `-$${Math.abs(rounded)}`;
    return "$0";
  }
  return `$${rounded}`;
}

function formatMoneyValue(val: number, mode: BalanceChartMode): string {
  if (mode === "net") {
    if (val > 0.004) return `+$${val.toFixed(2)}`;
    if (val < -0.004) return `-$${Math.abs(val).toFixed(2)}`;
    return "$0.00";
  }
  return `$${val.toFixed(2)}`;
}

export function BalanceHistoryChart({
  participants,
  balanceHistory,
  colorByAgentId,
  activePovId,
  tournamentStatus,
  onSelectPov,
}: BalanceHistoryChartProps) {
  const [chartMode, setChartMode] = useState<BalanceChartMode>("full");
  const [hoveredAgentId, setHoveredAgentId] = useState<string | null>(null);
  const [scrubIndex, setScrubIndex] = useState<number | null>(null);

  const participantById = useMemo(() => {
    const map = new Map<string, TournamentParticipantSummary>();
    for (const p of participants) {
      map.set(p.agent_id, p);
    }
    return map;
  }, [participants]);

  const numericSeriesById = useMemo(() => {
    const map = new Map<string, number[]>();
    for (const s of balanceHistory) {
      const initial = Number(participantById.get(s.agent_id)?.initial_balance ?? 0);
      const offset = chartMode === "net" && Number.isFinite(initial) ? initial : 0;
      map.set(
        s.agent_id,
        s.balances.map((raw) => {
          const val = Number(raw);
          return Number.isFinite(val) ? val - offset : 0;
        }),
      );
    }
    return map;
  }, [balanceHistory, participantById, chartMode]);

  const { maxPoints, maxEncounter, postCount, yMin, yMax } = useMemo(() => {
    let pts = 0;
    let maxEnc = 0;
    let rawMin = 0;
    let rawMax = chartMode === "full" ? 1000 : 0;

    for (const s of balanceHistory) {
      if (s.balances.length > pts) {
        pts = s.balances.length;
      }
      if (s.encounter_count > maxEnc) {
        maxEnc = s.encounter_count;
      }
      const vals = numericSeriesById.get(s.agent_id) ?? [];
      for (const val of vals) {
        if (val > rawMax) rawMax = val;
        if (val < rawMin) rawMin = val;
      }
    }

    const post = Math.max(0, pts - (maxEnc + 1));

    if (chartMode === "full") {
      return {
        maxPoints: pts,
        maxEncounter: maxEnc,
        postCount: post,
        yMin: 0,
        yMax: computeNiceBound(rawMax, 1000),
      };
    }

    const nicePos = rawMax > 0 ? computeNiceBound(rawMax, 100) : 100;
    const niceNeg = rawMin < 0 ? -computeNiceBound(Math.abs(rawMin), 100) : 0;
    return {
      maxPoints: pts,
      maxEncounter: maxEnc,
      postCount: post,
      yMin: niceNeg,
      yMax: nicePos,
    };
  }, [balanceHistory, numericSeriesById, chartMode]);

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
  const ySpan = Math.max(yMax - yMin, 1);
  const xFor = (idx: number): number => PAD_L + (idx / maxIdx) * PLOT_W;
  const yFor = (val: number): number => PAD_T + PLOT_H - ((val - yMin) / ySpan) * PLOT_H;

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((frac) => Math.round(yMin + ySpan * frac));
  const xTicks = buildXAxisTicks(maxEncounter, postCount);
  const effectiveScrubIdx =
    scrubIndex !== null ? Math.min(Math.max(scrubIndex, 0), maxIdx) : null;

  const decayIdx = postCount >= 2 ? maxEncounter + 1 : null;
  const splitIdx = postCount >= 2 ? maxEncounter + 2 : null;
  const legacySettlementIdx = postCount === 1 ? maxEncounter + 1 : null;

  const scrubLabel =
    effectiveScrubIdx === null
      ? chartMode === "net"
        ? "FINAL NET P&L"
        : "FINAL BALANCES"
      : effectiveScrubIdx === 0
        ? "START (ENCOUNTER 0)"
        : decayIdx !== null && effectiveScrubIdx === decayIdx
          ? "AFTER IDLE DECAY"
          : splitIdx !== null && effectiveScrubIdx === splitIdx
            ? "AFTER LOSER SPLIT (FINAL)"
            : legacySettlementIdx !== null && effectiveScrubIdx === legacySettlementIdx
              ? "FINAL SETTLEMENT (AFTER DECAY & SPLIT)"
              : `AFTER ENCOUNTER #${effectiveScrubIdx}`;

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
      {/* Header Telemetry Bar + Full Balance / Net P&L Mode Switch */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 font-mono-code text-[11px]">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="font-semibold tracking-wider text-emerald-200/90">
            BALANCE PER ENCOUNTER
          </span>
          <div
            role="group"
            aria-label="Balance display mode"
            className="inline-flex items-center rounded-xs bg-white/[0.035] p-0.5 text-[9.5px] ring-1 ring-white/[0.09]"
          >
            <button
              type="button"
              aria-pressed={chartMode === "full"}
              onClick={() => setChartMode("full")}
              className={`rounded-xs px-2 py-0.5 font-semibold tracking-wide transition-colors ${
                chartMode === "full"
                  ? "bg-emerald-500/22 text-emerald-200"
                  : "text-[var(--mx-text-muted)] hover:text-white"
              }`}
            >
              FULL BALANCE
            </button>
            <button
              type="button"
              aria-pressed={chartMode === "net"}
              onClick={() => setChartMode("net")}
              className={`rounded-xs px-2 py-0.5 font-semibold tracking-wide transition-colors ${
                chartMode === "net"
                  ? "bg-cyan-500/22 text-cyan-200"
                  : "text-[var(--mx-text-muted)] hover:text-white"
              }`}
            >
              NET P&amp;L
            </button>
          </div>
        </div>
        <span className="tabular-nums text-[var(--mx-text-muted)]">{scrubLabel}</span>
      </div>

      {/* Responsive Matrix SVG Line Chart (Sized to match Scoreboard height) */}
      <figure className="m-0 min-h-0 flex-1">
        <svg
          viewBox={`0 0 ${CHART_W} ${CHART_H}`}
          preserveAspectRatio="xMidYMid meet"
          className="h-full w-full select-none"
          role="img"
          aria-label="Agent balance progression across tournament encounters"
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
                  stroke={tickVal === 0 ? "rgba(255,255,255,0.16)" : "rgba(255,255,255,0.06)"}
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
                  {formatAxisTick(tickVal, chartMode)}
                </text>
              </g>
            );
          })}

          {/* Highlighted $0 Baseline in Net P&L Mode */}
          {chartMode === "net" ? (
            <line
              data-testid="balance-zero-line"
              x1={PAD_L}
              y1={yFor(0)}
              x2={CHART_W - PAD_R}
              y2={yFor(0)}
              stroke="rgba(34, 211, 238, 0.35)"
              strokeWidth={1.1}
              strokeDasharray="4 4"
            />
          ) : null}

          {/* Settlement Phase Divider Lines (DECAY and SPLIT) */}
          {decayIdx !== null && maxEncounter > 0 ? (
            <>
              <line
                x1={xFor(decayIdx)}
                y1={PAD_T}
                x2={xFor(decayIdx)}
                y2={PAD_T + PLOT_H}
                stroke="rgba(251, 191, 36, 0.28)"
                strokeDasharray="4 4"
              />
              {splitIdx !== null ? (
                <line
                  x1={xFor(splitIdx)}
                  y1={PAD_T}
                  x2={xFor(splitIdx)}
                  y2={PAD_T + PLOT_H}
                  stroke="rgba(74, 222, 128, 0.28)"
                  strokeDasharray="4 4"
                />
              ) : null}
            </>
          ) : legacySettlementIdx !== null && maxEncounter > 0 ? (
            <line
              x1={xFor(maxEncounter)}
              y1={PAD_T}
              x2={xFor(maxEncounter)}
              y2={PAD_T + PLOT_H}
              stroke="rgba(251, 191, 36, 0.25)"
              strokeDasharray="4 4"
            />
          ) : null}

          {/* X-Axis Ticks & Labels */}
          {xTicks.map((tick) => {
            const x = xFor(tick.idx);
            const labelColor =
              tick.accent === "decay"
                ? "#fcd34d"
                : tick.accent === "split"
                  ? "#86efac"
                  : "#8ea99a";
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
                  fontSize={tick.accent ? "8.5" : "9.5"}
                  fontWeight={tick.accent ? "700" : undefined}
                  fill={labelColor}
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
            ENCOUNTER COUNT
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
            const vals = numericSeriesById.get(p.agent_id);
            if (!vals || vals.length === 0) {
              return null;
            }
            const color = colorByAgentId.get(p.agent_id) ?? "#4ade80";
            const isHovered = hoveredAgentId === p.agent_id;
            const isActivePov = activePovId === p.agent_id;
            const dimmed = hoveredAgentId !== null && !isHovered;

            const coords = vals.map((val, idx) => {
              const x = xFor(Math.min(idx, maxIdx));
              const y = yFor(val);
              return { x, y, val };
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
          const vals = numericSeriesById.get(p.agent_id);
          const isActivePov = activePovId === p.agent_id;
          const isHovered = hoveredAgentId === p.agent_id;
          const displayedNum =
            vals && vals.length > 0
              ? effectiveScrubIdx !== null
                ? vals[Math.min(effectiveScrubIdx, vals.length - 1)]
                : vals[vals.length - 1]
              : p.final_balance !== null
                ? Number(p.final_balance) - (chartMode === "net" ? Number(p.initial_balance) : 0)
                : null;
          const formatted =
            displayedNum !== null && displayedNum !== undefined && Number.isFinite(displayedNum)
              ? formatMoneyValue(displayedNum, chartMode)
              : null;

          const valueColorClass =
            p.eliminated && effectiveScrubIdx === null
              ? "text-red-300"
              : chartMode === "net" && displayedNum !== null && displayedNum !== undefined
                ? displayedNum > 0.004
                  ? "text-emerald-300"
                  : displayedNum < -0.004
                    ? "text-rose-300"
                    : "text-[var(--mx-text-muted)]"
                : "text-emerald-300";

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
              title={`${p.name}: ${formatted ?? "—"}`}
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
              <span className={`shrink-0 font-semibold ${valueColorClass}`}>
                {formatted ?? "—"}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
