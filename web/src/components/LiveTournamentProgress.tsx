import type { TournamentProgress } from "../api/types";
import { computeTournamentProgress } from "../lib/tournamentProgress";

interface LiveTournamentProgressProps {
  progress: TournamentProgress | null | undefined;
  variant?: "banner" | "compact" | "detailed";
  onClick?: (() => void) | undefined;
  nowMs?: number | undefined;
}

export function LiveTournamentProgress({
  progress,
  variant = "banner",
  onClick,
  nowMs,
}: LiveTournamentProgressProps) {
  const computed = computeTournamentProgress({
    completedSteps: progress?.completed_steps ?? 0,
    totalSteps: progress?.total_steps ?? 0,
    completedEncounters: progress?.completed_encounters ?? 0,
    totalEncounters: progress?.total_encounters ?? 0,
    startedAt: progress?.started_at ?? null,
    status: "running",
    nowMs,
  });

  const barHeight =
    variant === "compact" ? "h-1.5" : variant === "detailed" ? "h-2.5" : "h-2";

  const progressElement = (
    <progress
      className={`mx-progress ${barHeight}`}
      max={100}
      value={computed.isIndeterminate ? undefined : (computed.percent ?? 0)}
      aria-label="Live tournament progress"
    />
  );

  if (variant === "compact") {
    return (
      <div className="mt-1 space-y-1">
        {progressElement}
        <div className="flex items-center justify-between gap-2 font-mono-code text-[10px] tabular-nums text-emerald-300/85">
          <span>
            {computed.percent !== null ? `${computed.percent}%` : "LIVE"}
            {computed.encounterLabel ? ` · ${computed.encounterLabel}` : ""}
          </span>
          {computed.etaLabel ? (
            <span className="text-[var(--mx-text-muted)]">{computed.etaLabel}</span>
          ) : null}
        </div>
      </div>
    );
  }

  if (variant === "detailed") {
    return (
      <div className="mx-auto mt-3 max-w-[460px] space-y-1.5 text-left">
        <div className="flex flex-wrap items-center justify-between gap-2 font-mono-code text-[11px] tabular-nums">
          <span className="inline-flex items-center gap-1.5 font-semibold text-emerald-300">
            <span
              aria-hidden="true"
              className="mx-anim-pulse inline-block h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_#4ade80]"
            />
            LIVE SIMULATION
            {computed.percent !== null ? ` · ${computed.percent}%` : ""}
          </span>
          <span className="text-[var(--mx-text-muted)]">
            {computed.stepLabel ? `STEPS ${computed.stepLabel}` : null}
            {computed.stepLabel && computed.etaLabel ? " · " : null}
            {computed.etaLabel}
          </span>
        </div>
        {progressElement}
      </div>
    );
  }

  const content = (
    <div className="w-full min-w-0 space-y-1.5 text-left">
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 font-mono-code text-[11px] tabular-nums">
        <span className="inline-flex items-center gap-1.5 font-semibold tracking-wide text-emerald-300 drop-shadow-[0_0_8px_rgba(74,222,128,0.35)]">
          <span
            aria-hidden="true"
            className="mx-anim-pulse inline-block h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#4ade80]"
          />
          LIVE MATCH{computed.percent !== null ? ` · ${computed.percent}%` : ""}
        </span>
        <span className="text-[10.5px] text-[var(--mx-text-muted)]">
          {computed.encounterLabel ? `${computed.encounterLabel}` : null}
          {computed.encounterLabel && computed.etaLabel ? " · " : null}
          {computed.etaLabel}
        </span>
      </div>
      {progressElement}
    </div>
  );

  if (onClick) {
    return (
      <button
        type="button"
        aria-label="Open live tournament"
        onClick={onClick}
        className="w-full rounded-sm px-2 py-1.5 transition-colors hover:bg-emerald-500/[0.06]"
      >
        {content}
      </button>
    );
  }

  return <div className="w-full px-1">{content}</div>;
}
