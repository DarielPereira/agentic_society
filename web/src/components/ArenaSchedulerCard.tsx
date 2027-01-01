import { useEffect, useId, useRef, useState } from "react";
import type { ArenaInfoResponse, SchedulerStatus } from "../api/types";
import { LiveTournamentProgress } from "./LiveTournamentProgress";

export type SchedulerVisualMode = "waiting" | "live" | "paused";

interface ArenaSchedulerCardProps {
  arenaInfo: ArenaInfoResponse | null;
  onOpenRunningTournament?: ((tournamentId: string) => void) | undefined;
}

export function resolveSchedulerMode(
  scheduler: SchedulerStatus | null | undefined,
): SchedulerVisualMode {
  if (!scheduler) {
    return "waiting";
  }
  if (scheduler.running_tournament_id) {
    return "live";
  }
  if (scheduler.paused || !scheduler.enabled) {
    return "paused";
  }
  return "waiting";
}

export function formatCountdown(remainingMs: number): string {
  if (!Number.isFinite(remainingMs) || remainingMs <= 0) {
    return "STARTING SOON...";
  }
  const totalSeconds = Math.ceil(remainingMs / 1000);
  const days = Math.floor(totalSeconds / 86_400);
  const hours = Math.floor((totalSeconds % 86_400) / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  const clock = `${pad(hours)}:${pad(minutes)}:${pad(seconds)}`;
  return days > 0 ? `${days}D ${clock}` : clock;
}

export function formatCadenceTag(intervalMinutes: number): string {
  if (intervalMinutes === 1440) {
    return "DAILY";
  }
  if (intervalMinutes === 60) {
    return "HOURLY";
  }
  if (intervalMinutes > 60 && intervalMinutes % 60 === 0) {
    return `EVERY ${intervalMinutes / 60}H`;
  }
  return `EVERY ${intervalMinutes}M`;
}

export function formatLocalScheduleTime(iso: string | null | undefined): string | null {
  if (!iso) {
    return null;
  }
  const target = new Date(iso);
  if (Number.isNaN(target.getTime())) {
    return null;
  }
  const now = new Date();
  const sameDay =
    target.getFullYear() === now.getFullYear() &&
    target.getMonth() === now.getMonth() &&
    target.getDate() === now.getDate();
  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  const isTomorrow =
    target.getFullYear() === tomorrow.getFullYear() &&
    target.getMonth() === tomorrow.getMonth() &&
    target.getDate() === tomorrow.getDate();

  const timeStr = target.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
  });
  if (sameDay) {
    return `Today · ${timeStr}`;
  }
  if (isTomorrow) {
    return `Tomorrow · ${timeStr}`;
  }
  const dayStr = target.toLocaleDateString(undefined, { weekday: "short" });
  return `${dayStr} · ${timeStr}`;
}

/** Miniature friendly Hero robot gently bobbing beside a pulsing radar beacon. */
function SchedulerWaitingScene() {
  return (
    <svg
      data-testid="scheduler-scene-waiting"
      aria-hidden="true"
      viewBox="0 0 68 54"
      className="h-[38px] w-[48px] shrink-0 sm:h-[52px] sm:w-[66px]"
      fill="none"
    >
      {/* Subtle ground glow */}
      <ellipse cx="34" cy="48" rx="18" ry="3.5" fill="rgba(74,222,128,0.18)" />

      {/* Radar ping rings around antenna */}
      <circle
        cx="34"
        cy="9"
        r="5"
        stroke="#22d3ee"
        strokeWidth="1.2"
        className="mx-sched-ping"
      />

      <g className="mx-sched-bob">
        {/* Antenna stem & cyan bulb */}
        <line x1="34" y1="15" x2="34" y2="10" stroke="#94a3b8" strokeWidth="1.6" />
        <circle cx="34" cy="9" r="2.8" fill="#22d3ee" />
        <circle cx="33.2" cy="8.2" r="0.9" fill="#ecfeff" />

        {/* Side ear pods */}
        <rect x="16" y="23" width="3.5" height="8" rx="1.6" fill="#22d3ee" />
        <rect x="48.5" y="23" width="3.5" height="8" rx="1.6" fill="#22d3ee" />

        {/* White rounded helmet */}
        <rect
          x="19"
          y="15"
          width="30"
          height="22"
          rx="8"
          fill="#eef7f2"
          stroke="#cbd5e1"
          strokeWidth="1.2"
        />

        {/* Dark visor */}
        <rect x="22.5" y="18.5" width="23" height="15" rx="5" fill="#08110d" />

        {/* Glowing friendly emerald eyes + smile */}
        <rect x="26.5" y="23" width="4.2" height="5" rx="2" fill="#4ade80" />
        <rect x="37.3" y="23" width="4.2" height="5" rx="2" fill="#4ade80" />
        <path
          d="M31.2 29.8c1.4 1.3 4.2 1.3 5.6 0"
          stroke="#4ade80"
          strokeWidth="1.5"
          strokeLinecap="round"
        />

        {/* Signature green scarf */}
        <rect x="24" y="36.5" width="20" height="4.2" rx="2" fill="#22c55e" />
        <path d="M25 39.5 L19.5 43.2 L23 44.6 L27.5 40.6 Z" fill="#16a34a" />
      </g>
    </svg>
  );
}

/** Two miniature Hero-style agents facing off and exchanging gliding $ packets. */
function SchedulerLiveScene() {
  return (
    <svg
      data-testid="scheduler-scene-live"
      aria-hidden="true"
      viewBox="0 0 76 54"
      className="h-[38px] w-[54px] shrink-0 sm:h-[52px] sm:w-[74px]"
      fill="none"
    >
      {/* Subtle arena floor glow */}
      <ellipse cx="18" cy="48" rx="12" ry="2.8" fill="rgba(74,222,128,0.2)" />
      <ellipse cx="58" cy="48" rx="12" ry="2.8" fill="rgba(248,113,113,0.22)" />

      {/* Dashed negotiation channel */}
      <line
        x1="28"
        y1="28"
        x2="48"
        y2="28"
        stroke="rgba(74,222,128,0.25)"
        strokeWidth="1.2"
        strokeDasharray="2.5 2.5"
      />

      {/* Left agent (emerald friendly) */}
      <g className="mx-sched-bob">
        <line x1="17" y1="18" x2="17" y2="13.5" stroke="#94a3b8" strokeWidth="1.3" />
        <circle cx="17" cy="12.5" r="2.2" fill="#22d3ee" />
        <rect
          x="6.5"
          y="18"
          width="21"
          height="17"
          rx="6"
          fill="#eef7f2"
          stroke="#cbd5e1"
          strokeWidth="1.1"
        />
        <rect x="9" y="20.5" width="16" height="12" rx="3.8" fill="#08110d" />
        <rect x="12.5" y="24.2" width="3" height="3.8" rx="1.4" fill="#4ade80" />
        <rect x="19" y="24.2" width="3" height="3.8" rx="1.4" fill="#4ade80" />
        <rect x="10.5" y="34.8" width="13" height="3.4" rx="1.6" fill="#22c55e" />
      </g>

      {/* Right agent (crimson scheming rival) */}
      <g className="mx-sched-bob" style={{ animationDelay: "0.9s" }}>
        <line x1="59" y1="18" x2="59" y2="13.5" stroke="#94a3b8" strokeWidth="1.3" />
        <circle cx="59" cy="12.5" r="2.2" fill="#f87171" />
        <rect
          x="48.5"
          y="18"
          width="21"
          height="17"
          rx="6"
          fill="#eef7f2"
          stroke="#cbd5e1"
          strokeWidth="1.1"
        />
        <rect x="51" y="20.5" width="16" height="12" rx="3.8" fill="#12090a" />
        <path d="M53.5 24.4 L57.2 26.2 L54 27.6 Z" fill="#f87171" />
        <path d="M64.5 24.4 L60.8 26.2 L64 27.6 Z" fill="#f87171" />
        <rect x="52.5" y="34.8" width="13" height="3.4" rx="1.6" fill="#22c55e" />
      </g>

      {/* Gliding coin packets */}
      <g className="mx-sched-coin-lr">
        <circle cx="26" cy="24" r="3.4" fill="#fbbf24" stroke="#fef3c7" strokeWidth="0.8" />
        <text
          x="26"
          y="26.1"
          textAnchor="middle"
          fontSize="5.2"
          fontWeight="700"
          fill="#451a03"
          fontFamily="monospace"
        >
          $
        </text>
      </g>
      <g className="mx-sched-coin-rl">
        <circle cx="50" cy="31.5" r="3.4" fill="#4ade80" stroke="#dcfce7" strokeWidth="0.8" />
        <text
          x="50"
          y="33.6"
          textAnchor="middle"
          fontSize="5.2"
          fontWeight="700"
          fill="#052e16"
          fontFamily="monospace"
        >
          $
        </text>
      </g>
    </svg>
  );
}

/** Miniature Hero robot in calm amber standby / sleep mode with floating z Z pixels. */
function SchedulerPausedScene() {
  return (
    <svg
      data-testid="scheduler-scene-paused"
      aria-hidden="true"
      viewBox="0 0 68 54"
      className="h-[38px] w-[48px] shrink-0 sm:h-[52px] sm:w-[66px]"
      fill="none"
    >
      {/* Warm standby floor shadow */}
      <ellipse cx="32" cy="48" rx="17" ry="3.2" fill="rgba(251,191,36,0.14)" />

      {/* Floating sleep z Z */}
      <text
        x="48"
        y="20"
        fontSize="8.5"
        fontWeight="700"
        fill="#fbbf24"
        fontFamily="monospace"
        className="mx-sched-zzz-1"
      >
        z
      </text>
      <text
        x="54"
        y="14"
        fontSize="10"
        fontWeight="700"
        fill="#fde68a"
        fontFamily="monospace"
        className="mx-sched-zzz-2"
      >
        Z
      </text>

      {/* Antenna in amber standby */}
      <line x1="32" y1="16" x2="32" y2="11" stroke="#94a3b8" strokeWidth="1.6" />
      <circle cx="32" cy="10" r="2.8" fill="#f59e0b" className="mx-sched-standby" />

      {/* Side ear pods */}
      <rect x="14" y="24" width="3.5" height="8" rx="1.6" fill="#64748b" />
      <rect x="46.5" y="24" width="3.5" height="8" rx="1.6" fill="#64748b" />

      {/* White helmet */}
      <rect
        x="17"
        y="16"
        width="30"
        height="22"
        rx="8"
        fill="#dde7e2"
        stroke="#94a3b8"
        strokeWidth="1.2"
      />

      {/* Dimmed visor with closed sleepy eyes */}
      <rect x="20.5" y="19.5" width="23" height="15" rx="5" fill="#100e0a" />
      <path
        d="M24.8 26.8 Q27.2 29 29.6 26.8"
        stroke="#fbbf24"
        strokeWidth="1.7"
        strokeLinecap="round"
      />
      <path
        d="M34.4 26.8 Q36.8 29 39.2 26.8"
        stroke="#fbbf24"
        strokeWidth="1.7"
        strokeLinecap="round"
      />

      {/* Muted green scarf */}
      <rect x="22" y="37.5" width="20" height="4" rx="2" fill="#15803d" />
    </svg>
  );
}

export function ArenaSchedulerCard({
  arenaInfo,
  onOpenRunningTournament,
}: ArenaSchedulerCardProps) {
  const scheduler = arenaInfo?.scheduler ?? null;
  const mode = resolveSchedulerMode(scheduler);
  const nextRunAt = scheduler?.next_run_at ?? null;
  const runningId = scheduler?.running_tournament_id ?? null;
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [helpOpen, setHelpOpen] = useState(false);
  const helpContainerRef = useRef<HTMLDivElement | null>(null);
  const helpPanelId = useId();

  useEffect(() => {
    if (mode !== "waiting" || !nextRunAt) {
      return;
    }
    setNowMs(Date.now());
    const timer = window.setInterval(() => {
      setNowMs(Date.now());
    }, 1000);
    return () => window.clearInterval(timer);
  }, [mode, nextRunAt]);

  // Close desktop help popover whenever scheduler state transitions
  useEffect(() => {
    setHelpOpen(false);
  }, [mode]);

  useEffect(() => {
    if (!helpOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setHelpOpen(false);
      }
    };
    const handlePointerDown = (event: PointerEvent) => {
      if (
        helpContainerRef.current &&
        event.target instanceof Node &&
        !helpContainerRef.current.contains(event.target)
      ) {
        setHelpOpen(false);
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("pointerdown", handlePointerDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("pointerdown", handlePointerDown);
    };
  }, [helpOpen]);

  const draftSize = arenaInfo?.agents_per_tournament ?? 6;
  const activePool = arenaInfo?.pool.total_active ?? 0;
  const intervalMinutes = scheduler?.interval_minutes ?? 60;
  const cadenceTag = formatCadenceTag(intervalMinutes);
  const localScheduleTime = formatLocalScheduleTime(nextRunAt);
  const remainingMs = nextRunAt ? new Date(nextRunAt).getTime() - nowMs : null;
  const countdownText =
    remainingMs !== null ? formatCountdown(remainingMs) : `SCHEDULED ${cadenceTag}`;

  const isManualOnly = scheduler !== null && !scheduler.paused && !scheduler.enabled;

  const cardSurfaceClass =
    mode === "live"
      ? "border-emerald-400/35 bg-gradient-to-r from-emerald-500/[0.11] via-[#09140f]/90 to-cyan-500/[0.06] shadow-[0_0_24px_rgba(34,197,94,0.12)]"
      : mode === "paused"
        ? "border-amber-400/30 bg-gradient-to-r from-amber-500/[0.08] via-[#12100a]/90 to-white/[0.02]"
        : "border-emerald-400/22 bg-gradient-to-r from-emerald-500/[0.07] via-[#08120d]/90 to-cyan-500/[0.04]";

  const helpContent =
    mode === "live"
      ? {
          title: "LIVE TOURNAMENT",
          accentClass: "text-emerald-300",
          items: [
            {
              lead: "Negotiations underway:",
              body: `${draftSize} drafted agents are competing across ${arenaInfo?.num_rounds ?? 2} round-robin rounds right now.`,
            },
            {
              lead: "Watch progress live:",
              body: "Click the live bar to inspect standings and step progress. The leaderboard refreshes automatically at settlement.",
            },
          ],
        }
      : mode === "paused"
        ? {
            title: isManualOnly ? "MANUAL SCHEDULE" : "SCHEDULER PAUSED",
            accentClass: isManualOnly ? "text-cyan-300" : "text-amber-300",
            items: [
              {
                lead: isManualOnly ? "On-demand runs:" : "Temporarily paused:",
                body: isManualOnly
                  ? "Automatic interval scheduling is off; matches are triggered manually."
                  : "Scheduled tournaments are temporarily paused until the next active session.",
              },
              {
                lead: "Arena stays open:",
                body: "You can still deploy or upgrade agents and inspect past tournament replays and Belief Graphs anytime.",
              },
            ],
          }
        : {
            title: "UPCOMING DRAFT",
            accentClass: "text-emerald-300",
            items: [
              {
                lead: "Deploy before 00:00:00:",
                body: "Create or refine your agent before the countdown ends for a chance to be drafted into the next tournament.",
              },
              {
                lead: "Fair selection:",
                body: `${draftSize} distinct agents are drawn from the active pool (newcomers get boosted cold-start odds, max 1 per user).`,
              },
              {
                lead: `Cadence (${cadenceTag}):`,
                body: localScheduleTime
                  ? `Next scheduled run is ${localScheduleTime} (your local time).`
                  : "Matches start automatically on schedule to keep the arena free to use.",
              },
            ],
          };

  return (
    <div
      data-testid="arena-scheduler-card"
      data-scheduler-mode={mode}
      className={`relative mb-0 rounded-md border px-2.5 py-1.5 transition-colors sm:px-3 sm:py-2.5 lg:mb-3.5 ${cardSurfaceClass}`}
    >
      {/* Desktop-only clickable ? help icon & structured popover */}
      <div ref={helpContainerRef} className="absolute right-2.5 top-2 z-30 hidden md:block">
        <button
          type="button"
          aria-label="Scheduler status details"
          aria-expanded={helpOpen}
          aria-controls={helpPanelId}
          onClick={(event) => {
            event.stopPropagation();
            setHelpOpen((prev) => !prev);
          }}
          className={`hidden h-5 w-5 items-center justify-center rounded-full font-mono-code text-[11px] font-bold transition-colors md:inline-flex ${
            helpOpen
              ? "bg-emerald-400/25 text-emerald-100 ring-1 ring-emerald-300/65"
              : "bg-white/[0.06] text-[var(--mx-text-muted)] ring-1 ring-white/[0.14] hover:bg-emerald-500/18 hover:text-emerald-200 hover:ring-emerald-400/45"
          }`}
        >
          ?
        </button>

        {helpOpen ? (
          <div
            id={helpPanelId}
            role="region"
            aria-label="Tournament schedule information"
            data-testid="scheduler-help-popover"
            className="absolute right-0 top-full mt-2 w-[308px] rounded-md border border-emerald-400/30 bg-[#08110d]/98 p-3.5 text-left shadow-[0_16px_38px_rgba(0,0,0,0.8)] backdrop-blur-md"
          >
            <p
              className={`font-pixel text-[11px] tracking-wider ${helpContent.accentClass}`}
            >
              {helpContent.title}
            </p>
            <ul className="mt-2 space-y-2 text-xs leading-relaxed text-[var(--mx-text)]/88">
              {helpContent.items.map((item) => (
                <li key={item.lead} className="flex items-start gap-2">
                  <span
                    aria-hidden="true"
                    className={`mt-0.5 font-mono-code ${helpContent.accentClass}`}
                  >
                    ▸
                  </span>
                  <span>
                    <strong className="font-semibold text-white">{item.lead}</strong> {item.body}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>

      <div className="flex items-center gap-3 md:pr-6">
        {mode === "live" ? (
          <SchedulerLiveScene />
        ) : mode === "paused" ? (
          <SchedulerPausedScene />
        ) : (
          <SchedulerWaitingScene />
        )}

        <div className="min-w-0 flex-1">
          {mode === "live" && runningId ? (
            <div className="space-y-1">
              <div className="flex items-center gap-1.5 font-mono-code text-[10px] font-bold uppercase tracking-wider text-emerald-300">
                <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400 shadow-[0_0_8px_#4ade80]" />
                <span>LIVE TOURNAMENT IN PROGRESS</span>
              </div>
              <LiveTournamentProgress
                progress={scheduler?.running_progress ?? null}
                variant="banner"
                onClick={
                  onOpenRunningTournament
                    ? () => onOpenRunningTournament(runningId)
                    : undefined
                }
              />
            </div>
          ) : mode === "paused" ? (
            <div className="space-y-0.5">
              <div className="flex items-center gap-1.5 font-mono-code text-[10px] font-bold uppercase tracking-wider text-amber-300">
                <span
                  className={`inline-block h-1.5 w-1.5 rounded-full ${
                    isManualOnly ? "bg-cyan-400" : "bg-amber-400"
                  }`}
                />
                <span className={isManualOnly ? "text-cyan-300" : "text-amber-300"}>
                  {isManualOnly ? "MANUAL SCHEDULE" : "SCHEDULER PAUSED"}
                </span>
              </div>
              <p className="font-mono-code text-xs text-[var(--mx-text)]/85">
                {isManualOnly
                  ? "Matches triggered manually"
                  : "Automatic runs temporarily paused"}
              </p>
              {activePool > 0 ? (
                <p className="font-mono-code text-[10px] tabular-nums text-[var(--mx-text-muted)]">
                  {activePool} active agents in pool
                </p>
              ) : null}
            </div>
          ) : (
            <div className="space-y-0.5">
              <div className="flex flex-wrap items-center gap-1.5 font-mono-code text-[10px] font-semibold uppercase tracking-wider text-emerald-200/85">
                <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_#4ade80]" />
                <span>NEXT TOURNAMENT STARTING IN</span>
              </div>
              <p
                data-testid="scheduler-countdown"
                className="font-mono-code text-base font-bold leading-tight tracking-wider tabular-nums text-emerald-300 drop-shadow-[0_0_10px_rgba(74,222,128,0.35)] sm:text-xl"
              >
                {countdownText}
              </p>
              <p className="truncate font-mono-code text-[10px] tabular-nums text-[var(--mx-text-muted)]">
                {localScheduleTime ? `${localScheduleTime}` : cadenceTag}
                {activePool > 0 ? ` · ${draftSize}/${activePool} active` : ""}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
