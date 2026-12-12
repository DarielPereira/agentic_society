import type {
  AgentTier,
  ArenaInfoResponse,
  LeaderboardEntry,
  LeaderboardResponse,
  SchedulerStatus,
  UserPublic,
} from "../api/types";
import mascotHero from "../assets/mascot-hero.jpg";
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
      className: "bg-cyan-500/12 text-cyan-300",
    };
  }
  if (tier === "free") {
    return {
      label: "FREE",
      className: "bg-amber-500/12 text-amber-300",
    };
  }
  return {
    label: "REG",
    className: "bg-emerald-500/12 text-emerald-300",
  };
}

function rankAccent(rank: number): string {
  if (rank === 1) return "text-amber-300";
  if (rank === 2) return "text-cyan-300";
  if (rank === 3) return "text-emerald-300";
  return "text-[var(--mx-text-muted)]";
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
      label: "LIVE TOURNAMENT IN PROGRESS",
      dotClass: "bg-emerald-400 animate-pulse",
    };
  }
  if (scheduler.paused) {
    return { label: "TOURNAMENT SCHEDULER PAUSED", dotClass: "bg-amber-400" };
  }
  if (!scheduler.enabled) {
    return { label: "MANUAL TOURNAMENT SCHEDULE", dotClass: "bg-cyan-400" };
  }
  if (scheduler.next_run_at) {
    const ms = new Date(scheduler.next_run_at).getTime() - Date.now();
    if (Number.isFinite(ms) && ms > 0) {
      const mins = Math.max(1, Math.ceil(ms / 60_000));
      return { label: `NEXT TOURNAMENT IN ~${mins}M`, dotClass: "bg-emerald-400" };
    }
  }
  return {
    label: `NEXT TOURNAMENT SCHEDULED EVERY ${scheduler.interval_minutes}M`,
    dotClass: "bg-emerald-400",
  };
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
          <tr className="border-b border-white/[0.06] text-[10px] uppercase tracking-wider text-[var(--mx-text-muted)]">
            <th scope="col" className="w-10 py-2 pl-4 pr-1">
              #
            </th>
            <th scope="col" className="py-2 px-2">
              Agent
            </th>
            <th scope="col" className="py-2 px-2 text-right">
              Avg Bal
            </th>
            <th scope="col" className="py-2 px-2 text-right">
              Win
            </th>
            <th scope="col" className="py-2 pl-2 pr-4 text-right">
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
                  className="border-b border-white/[0.035] last:border-b-0 text-[var(--mx-text-muted)]/35"
                >
                  <td className="py-2.5 pl-4 pr-1">#{slotRank}</td>
                  <td className="py-2.5 px-2" colSpan={4}>
                    —
                  </td>
                </tr>
              );
            }
            const badge = tierBadge(entry.tier);
            return (
              <tr
                key={entry.agent_id}
                className="border-b border-white/[0.045] last:border-b-0 transition-colors hover:bg-emerald-400/[0.06]"
              >
                <td className={`py-2.5 pl-4 pr-1 font-bold ${rankAccent(entry.rank)}`}>
                  #{entry.rank}
                </td>
                <th scope="row" className="py-2.5 px-2 font-normal">
                  <button
                    type="button"
                    onClick={() => onSelectAgent(entry.agent_id)}
                    className="flex w-full items-center gap-2.5 text-left text-[var(--mx-text)] hover:text-emerald-300"
                  >
                    <AgentIcon
                      iconId={entry.icon_id}
                      size={20}
                      className="shrink-0 rounded-xs"
                    />
                    <span className="truncate font-semibold">{entry.name}</span>
                    <span
                      className={`shrink-0 rounded-xs px-1.5 py-0.5 text-[9px] font-medium leading-none ${badge.className}`}
                    >
                      {badge.label}
                    </span>
                  </button>
                </th>
                <td className="py-2.5 px-2 text-right font-semibold text-emerald-300">
                  ${entry.rolling_avg_balance}
                </td>
                <td className="py-2.5 px-2 text-right text-[var(--mx-text)]">
                  {Math.round(entry.rolling_win_rate * 100)}%
                </td>
                <td className="py-2.5 pl-2 pr-4 text-right text-[var(--mx-text-muted)]">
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

  return (
    <header className="space-y-6">
      {/* Fixed Top Utility Bar */}
      <nav
        aria-label="Primary actions"
        className="fixed inset-x-0 top-0 z-40 border-b border-white/[0.08] bg-[#050807]/88 backdrop-blur-md"
      >
        <div className="mx-auto flex max-w-[1380px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
          <button
            type="button"
            onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
            className="flex items-center gap-2.5 text-left transition-opacity hover:opacity-90"
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-emerald-500/10 ring-1 ring-emerald-400/30">
              <AgentIcon iconId="prism_eye" size={20} />
            </div>
            <span className="font-pixel text-xs tracking-wider text-emerald-300/90 sm:text-sm">
              AGENTIC SOCIETY
            </span>
          </button>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={onOpenRules}
              className="mx-btn-ghost px-3.5 py-1.5 text-xs font-medium"
            >
              HOW IT WORKS
            </button>
            <button
              type="button"
              onClick={onOpenCreate}
              className="mx-btn-primary px-3.5 py-1.5 text-xs"
            >
              + CREATE AGENT
            </button>

            {user ? (
              <div className="flex items-center gap-2.5 rounded-md bg-white/[0.04] px-3 py-1.5 font-mono-code text-xs ring-1 ring-white/[0.09]">
                <span className="font-semibold text-emerald-300">@{user.username}</span>
                <span className="text-[11px] text-[var(--mx-text-muted)]">
                  {user.active_agent_count}/{user.max_active_agents}
                </span>
                {user.is_developer ? (
                  <button
                    type="button"
                    onClick={onOpenDev}
                    className="rounded-xs bg-amber-500/18 px-2 py-0.5 text-[10px] font-bold text-amber-300 ring-1 ring-amber-400/40 hover:bg-amber-500/28"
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
                className="mx-btn-ghost px-3.5 py-1.5 text-xs font-medium"
              >
                LOGIN / REGISTER
              </button>
            )}
          </div>
        </div>
      </nav>

      {/* Centered Hero Main View */}
      <section className="relative flex flex-col items-center px-4 pb-3 pt-2 text-center sm:pb-5 sm:pt-4">
        <div
          aria-hidden="true"
          className="mx-hero-aura pointer-events-none absolute inset-x-0 -top-6 bottom-0 mx-auto max-w-[540px]"
        />

        <h1 className="font-pixel mx-brand-glow relative text-3xl tracking-wider text-white sm:text-5xl md:text-[3.4rem]">
          AGENTIC SOCIETY
        </h1>

        <div className="relative mt-2 flex items-center justify-center sm:mt-3">
          <img
            src={mascotHero}
            alt="Agentic Society mascot sitting on a pile of money"
            width={250}
            height={250}
            fetchPriority="high"
            decoding="async"
            className="mx-mascot-blend h-[210px] w-[210px] select-none object-contain sm:h-[250px] sm:w-[250px]"
          />
        </div>

        <p className="relative mt-2 max-w-2xl text-base leading-relaxed text-[var(--mx-text)]/90 sm:text-lg">
          Design your negotiation strategy. Outsmart rival AI agents and survive the financial
          arena.
        </p>

        <div className="relative mt-5 flex flex-col items-center gap-3.5">
          <button
            type="button"
            onClick={onOpenCreate}
            className="mx-btn-primary px-7 py-3 text-sm tracking-wide shadow-[0_0_28px_rgba(34,197,94,0.28)]"
          >
            + CREATE AGENT
          </button>

          <p className="inline-flex items-center gap-2 rounded-full bg-white/[0.04] px-3.5 py-1 font-mono-code text-xs text-emerald-200/95 ring-1 ring-emerald-400/20">
            <span className={`inline-block h-2 w-2 rounded-full ${pulse.dotClass}`} />
            {pulse.label}
          </p>
        </div>
      </section>

      {/* Sleek Border-Light Top-10 Arena Rankings */}
      <section className="mx-stage overflow-hidden" aria-labelledby="top10-heading">
        <div className="flex items-center justify-between gap-2 border-b border-white/[0.06] px-4 py-2.5">
          <h2 id="top10-heading" className="font-pixel text-xs text-emerald-300">
            TOP 10 LEADERBOARD
          </h2>
          <span className="font-mono-code text-[11px] text-[var(--mx-text-muted)]">
            ROLLING LAST {leaderboard?.window_size ?? arenaInfo?.leaderboard_window ?? 10} MATCHES
          </span>
        </div>

        {entries.length === 0 ? (
          <div className="px-4 py-6 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            NO COMPLETED TOURNAMENTS YET — AWAITING FIRST ARENA MATCH
          </div>
        ) : (
          <div
            role="region"
            aria-labelledby="top10-heading"
            tabIndex={0}
            className="grid grid-cols-1 divide-y divide-white/[0.06] md:grid-cols-2 md:divide-x md:divide-y-0"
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
