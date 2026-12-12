import { useEffect, useState } from "react";
import type { SchedulerStatus, ScoringMode } from "../api/types";
import { MatrixDialog } from "./MatrixDialog";

interface DevSchedulerModalProps {
  open: boolean;
  scoringMode: ScoringMode;
  scheduler: SchedulerStatus | null;
  onClose: () => void;
  onPause: (reason?: string) => Promise<void>;
  onResume: () => Promise<void>;
  onTrigger: (seed?: number) => Promise<string>;
}

export function DevSchedulerModal({
  open,
  scoringMode,
  scheduler,
  onClose,
  onPause,
  onResume,
  onTrigger,
}: DevSchedulerModalProps) {
  const [pauseReason, setPauseReason] = useState("");
  const [seedInput, setSeedInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setPauseReason("");
      setSeedInput("");
      setFeedback(null);
      setError(null);
    }
  }, [open]);

  async function runAction(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Developer action failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <MatrixDialog
      open={open}
      title="DEVELOPER // SCHEDULER CONTROL"
      subtitle={`SCORING MODE: ${scoringMode.toUpperCase()} — RESTRICTED TO DEVELOPER ACCOUNTS`}
      onClose={onClose}
    >
      <div className="space-y-4 font-mono-code text-xs">
        <div className="grid grid-cols-2 gap-2.5 rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/80 p-3">
          <div>
            <span className="text-[10px] text-[var(--mx-text-muted)]">STATE</span>
            <p className="mt-0.5 font-bold text-emerald-300">
              {scheduler?.running_tournament_id
                ? `RUNNING (${scheduler.running_tournament_id})`
                : scheduler?.paused
                  ? "PAUSED"
                  : scheduler?.enabled
                    ? "ACTIVE"
                    : "MANUAL ONLY"}
            </p>
          </div>
          <div>
            <span className="text-[10px] text-[var(--mx-text-muted)]">LIVE QUOTA (UTC DAY)</span>
            <p className="mt-0.5 font-bold text-[var(--mx-text)]">
              {scheduler?.live_matches_today ?? 0} / {scheduler?.max_live_matches_per_day ?? 12}
            </p>
          </div>
          {scheduler?.pause_reason ? (
            <div className="col-span-2 rounded-xs border border-amber-500/40 bg-amber-950/30 p-2 text-[11px] text-amber-200">
              PAUSE REASON: {scheduler.pause_reason}
            </div>
          ) : null}
        </div>

        <div className="space-y-2 rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/60 p-3">
          <p className="font-bold text-emerald-300">MANUAL MATCH TRIGGER</p>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="number"
              value={seedInput}
              onChange={(e) => setSeedInput(e.target.value)}
              placeholder="Optional seed (e.g. 42)"
              aria-label="Optional seed"
              className="w-48 rounded-xs border border-[var(--mx-border-strong)] bg-[var(--mx-bg)] px-2.5 py-1.5 text-xs text-[var(--mx-text)]"
            />
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                runAction(async () => {
                  const parsedSeed = seedInput.trim() ? Number(seedInput.trim()) : undefined;
                  const tid = await onTrigger(
                    parsedSeed !== undefined && Number.isInteger(parsedSeed)
                      ? parsedSeed
                      : undefined,
                  );
                  setFeedback(`Completed tournament ${tid}.`);
                })
              }
              className="mx-btn-primary rounded-xs px-3.5 py-1.5 text-xs"
            >
              {busy ? "RUNNING..." : "RUN MATCH NOW"}
            </button>
          </div>
        </div>

        <div className="space-y-2 rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/60 p-3">
          <p className="font-bold text-amber-300">SCHEDULER PAUSE / RESUME</p>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={pauseReason}
              onChange={(e) => setPauseReason(e.target.value)}
              placeholder="Pause reason (optional)"
              aria-label="Pause reason"
              className="flex-1 rounded-xs border border-[var(--mx-border-strong)] bg-[var(--mx-bg)] px-2.5 py-1.5 text-xs text-[var(--mx-text)]"
            />
            {scheduler?.paused ? (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  runAction(async () => {
                    await onResume();
                    setFeedback("Scheduler resumed.");
                  })
                }
                className="mx-btn-primary rounded-xs px-3 py-1.5 text-xs"
              >
                RESUME SCHEDULER
              </button>
            ) : (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  runAction(async () => {
                    await onPause(pauseReason.trim() || undefined);
                    setPauseReason("");
                    setFeedback("Scheduler paused.");
                  })
                }
                className="mx-btn-ghost rounded-xs border-amber-500/50 px-3 py-1.5 text-xs text-amber-300"
              >
                PAUSE SCHEDULER
              </button>
            )}
          </div>
        </div>

        {feedback ? (
          <p className="rounded-xs border border-emerald-500/40 bg-emerald-950/40 px-3 py-2 text-emerald-300">
            {feedback}
          </p>
        ) : null}
        {error ? (
          <p
            role="alert"
            className="rounded-xs border border-red-500/50 bg-red-950/50 px-3 py-2 text-red-300"
          >
            {error}
          </p>
        ) : null}
      </div>
    </MatrixDialog>
  );
}
