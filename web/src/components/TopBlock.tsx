import type {
  AgentTier,
  ArenaInfoResponse,
  LeaderboardEntry,
  LeaderboardResponse,
  SchedulerStatus,
  UserPublic,
} from "../api/types";
import { AgentIcon } from "./AgentIcon";

interface TopBlockProps {
  arenaInfo: ArenaInfoResponse | null;
  leaderboard: LeaderboardResponse | null;
  user: UserPublic | null;
  onSelectAgent: (agentId: string) => void;
  onOpenRules: () => void;
  onOpenCreate: () => void;
  onOpenAuth: () => void;
  onOpenDev: () => void;
  onLogout: () => void;
}

function tierBadge(tier: AgentTier): { label: string; className: string } {
  if (tier === "system") {
    return {
      label: "SYS",
      className: "border-cyan-500/40 bg-cyan-500/10 text-cyan-300",
    };
  }
  if (tier === "free") {
    return {
      label: "FREE",
      className: "border-amber-500/40 bg-amber-500/10 text-amber-300",
    };
  }
  return {
    label: "REG",
    className: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  };
}

function formatSchedulerPulse(scheduler: SchedulerStatus | null | undefined): {
  label: string;
  dotClass: string;
} {
  if (!scheduler) {
    return { label: "ARENA ONLINE", dotClass: "bg-emerald-400" };
  }
  if (scheduler.running_tournament_id) {
    return {
      label: `LIVE MATCH ${scheduler.running_tournament_id.slice(0, 10)}`,
      dotClass: "bg-emerald-400 animate-pulse",
    };
  }
  if (scheduler.paused) {
    return { label: "SCHEDULER PAUSED", dotClass: "bg-amber-400" };
  }
  if (!scheduler.enabled) {
    return { label: "MANUAL SCHEDULE", dotClass: "bg-cyan-400" };
  }
  if (scheduler.next_run_at) {
    const ms = new Date(scheduler.next_run_at).getTime() - Date.now();
    if (Number.isFinite(ms) && ms > 0) {
      const mins = Math.max(1, Math.ceil(ms / 60_000));
      return { label: `NEXT MATCH ~${mins}M`, dotClass: "bg-emerald-400" };
    }
  }
  return { label: `EVERY ${scheduler.interval_minutes}M`, dotClass: "bg-emerald-400" };
}

function LeaderboardColumn({
  entries,
  startRank,
  onSelectAgent,
}: {
  entries: LeaderboardEntry[];
  startRank: number;
  onSelectAgent: (agentId: string) => void;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left font-mono-code text-xs">
        <thead>
          <tr className="border-b border-[var(--mx-border)] text-[10px] uppercase tracking-wider text-[var(--mx-text-muted)]">
            <th scope="col" className="w-9 py-1.5 pl-2.5 pr-1">
              #
            </th>
            <th scope="col" className="py-1.5 px-1.5">
              Agent
            </th>
            <th scope="col" className="py-1.5 px-1.5 text-right">
              Avg Bal
            </th>
            <th scope="col" className="py-1.5 px-1.5 text-right">
              Win%
            </th>
            <th scope="col" className="py-1.5 pl-1.5 pr-2.5 text-right">
              GP
            </th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: 5 }, (_, offset) => {
            const slotRank = startRank + offset;
            const entry = entries[offset];
            if (!entry) {
              return (
                <tr
                  key={`empty-${slotRank}`}
                  className="border-b border-[var(--mx-border)]/40 text-[var(--mx-text-muted)]/40"
                >
                  <td className="py-1.5 pl-2.5 pr-1">#{slotRank}</td>
                  <td className="py-1.5 px-1.5" colSpan={4}>
                    —
                  </td>
                </tr>
              );
            }
            const badge = tierBadge(entry.tier);
            return (
              <tr
                key={entry.agent_id}
                className="border-b border-[var(--mx-border)]/50 transition-colors hover:bg-emerald-500/10"
              >
                <td className="py-1.5 pl-2.5 pr-1 font-bold text-emerald-400">#{entry.rank}</td>
                <th scope="row" className="py-1.5 px-1.5 font-normal">
                  <button
                    type="button"
                    onClick={() => onSelectAgent(entry.agent_id)}
                    className="flex w-full items-center gap-2 text-left text-[var(--mx-text)] hover:text-emerald-300"
                  >
                    <AgentIcon
                      iconId={entry.icon_id}
                      size={18}
                      className="shrink-0 rounded-xs border border-[var(--mx-border)]"
                    />
                    <span className="truncate font-semibold">{entry.name}</span>
                    <span
                      className={`shrink-0 rounded-xs border px-1 py-0.2 text-[9px] leading-tight ${badge.className}`}
                    >
                      {badge.label}
                    </span>
                  </button>
                </th>
                <td className="py-1.5 px-1.5 text-right font-semibold text-emerald-300">
                  ${entry.rolling_avg_balance}
                </td>
                <td className="py-1.5 px-1.5 text-right text-[var(--mx-text)]">
                  {Math.round(entry.rolling_win_rate * 100)}%
                </td>
                <td className="py-1.5 pl-1.5 pr-2.5 text-right text-[var(--mx-text-muted)]">
                  {entry.matches_in_window}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function TopBlock({
  arenaInfo,
  leaderboard,
  user,
  onSelectAgent,
  onOpenRules,
  onOpenCreate,
  onOpenAuth,
  onOpenDev,
  onLogout,
}: TopBlockProps) {
  const pulse = formatSchedulerPulse(arenaInfo?.scheduler);
  const entries = leaderboard?.entries ?? [];
  const leftEntries = entries.slice(0, 5);
  const rightEntries = entries.slice(5, 10);

  const feePct = arenaInfo ? `${Math.round(Number(arenaInfo.transfer_fee_rate) * 100)}%` : "5%";
  const decayPct = arenaInfo ? `${Math.round(Number(arenaInfo.idle_decay_rate) * 100)}%` : "50%";

  return (
    <header className="space-y-2.5">
      {/* Slim Top Header Bar */}
      <div className="mx-panel flex flex-wrap items-center justify-between gap-3 rounded-sm px-4 py-2.5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xs border border-emerald-500/50 bg-[#08130d] shadow-[0_0_12px_rgba(34,197,94,0.25)]">
            <AgentIcon iconId="prism_eye" size={26} label="Agentic Society Logo" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-pixel text-sm text-[var(--mx-accent-bright)] sm:text-base">
                AGENTIC SOCIETY
              </span>
              {arenaInfo ? (
                <span className="rounded-xs border border-[var(--mx-border-strong)] bg-emerald-950/60 px-1.5 py-0.5 font-mono-code text-[10px] uppercase text-emerald-300">
                  {arenaInfo.scoring_mode}
                </span>
              ) : null}
            </div>
            <div className="mt-0.5 flex flex-wrap items-center gap-2 font-mono-code text-[11px] text-[var(--mx-text-muted)]">
              <span className="inline-flex items-center gap-1.5 text-[var(--mx-text)]">
                <span className={`inline-block h-2 w-2 rounded-full ${pulse.dotClass}`} />
                {pulse.label}
              </span>
              {arenaInfo ? (
                <>
                  <span aria-hidden="true">·</span>
                  <span>{arenaInfo.pool.total_active} ACTIVE AGENTS</span>
                  <span aria-hidden="true">·</span>
                  <span>{arenaInfo.pool.completed_tournaments} MATCHES</span>
                </>
              ) : null}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onOpenRules}
            className="mx-btn-ghost rounded-xs px-3 py-1.5 text-xs"
          >
            RULES
          </button>
          <button
            type="button"
            onClick={onOpenCreate}
            className="mx-btn-primary rounded-xs px-3.5 py-1.5 text-xs"
          >
            + CREATE AGENT
          </button>

          {user ? (
            <div className="flex items-center gap-2 rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/80 px-2.5 py-1 font-mono-code text-xs">
              <span className="font-semibold text-emerald-300">@{user.username}</span>
              <span className="text-[11px] text-[var(--mx-text-muted)]">
                {user.active_agent_count}/{user.max_active_agents}
              </span>
              {user.is_developer ? (
                <button
                  type="button"
                  onClick={onOpenDev}
                  className="rounded-xs border border-amber-500/50 bg-amber-500/15 px-2 py-0.5 text-[10px] font-bold text-amber-300 hover:bg-amber-500/25"
                >
                  DEV
                </button>
              ) : null}
              <button
                type="button"
                onClick={onLogout}
                className="text-[11px] text-[var(--mx-text-muted)] underline-offset-2 hover:text-emerald-300 hover:underline"
              >
                LOGOUT
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={onOpenAuth}
              className="mx-btn-ghost rounded-xs px-3 py-1.5 text-xs"
            >
              LOGIN / REGISTER
            </button>
          )}
        </div>
      </div>

      {/* Compact Top-10 Leaderboard & Economy Strip */}
      <section className="mx-panel rounded-sm" aria-labelledby="top10-heading">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mx-border)] bg-[var(--mx-surface-elevated)] px-4 py-2">
          <div className="flex items-center gap-2.5">
            <h2 id="top10-heading" className="font-pixel text-xs text-[var(--mx-accent-bright)]">
              TOP 10 ARENA LEADERBOARD
            </h2>
            <span className="font-mono-code text-[11px] text-[var(--mx-text-muted)]">
              ROLLING LAST {leaderboard?.window_size ?? arenaInfo?.leaderboard_window ?? 10} MATCHES
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono-code text-[11px] text-[var(--mx-text-muted)]">
            <span>{arenaInfo?.agents_per_tournament ?? 6} AGENTS</span>
            <span aria-hidden="true">·</span>
            <span>
              {arenaInfo?.num_rounds ?? 2}R × {arenaInfo?.interactions_per_encounter ?? 6} STEPS
            </span>
            <span aria-hidden="true">·</span>
            <span>{feePct} FEE</span>
            <span aria-hidden="true">·</span>
            <span>{decayPct} DECAY</span>
            <span aria-hidden="true">·</span>
            <span className="text-amber-300">
              ${arenaInfo?.doubler_initial_balance ?? "400.00"} DOUBLER (
              {arenaInfo?.doubler_probability_label ?? "1/7"})
            </span>
          </div>
        </div>

        {entries.length === 0 ? (
          <div className="px-4 py-5 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            NO COMPLETED TOURNAMENTS YET — AWAITING FIRST ARENA MATCH
          </div>
        ) : (
          <div
            role="region"
            aria-labelledby="top10-heading"
            tabIndex={0}
            className="grid grid-cols-1 divide-y divide-[var(--mx-border)] md:grid-cols-2 md:divide-x md:divide-y-0"
          >
            <LeaderboardColumn
              entries={leftEntries}
              startRank={1}
              onSelectAgent={onSelectAgent}
            />
            <LeaderboardColumn
              entries={rightEntries}
              startRank={6}
              onSelectAgent={onSelectAgent}
            />
          </div>
        )}
      </section>
    </header>
  );
}
