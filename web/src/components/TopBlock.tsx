import { useEffect, useState } from "react";
import type {
  AgentTier,
  ArenaInfoResponse,
  LeaderboardEntry,
  LeaderboardResponse,
  SchedulerStatus,
  UserPublic,
} from "../api/types";
import mascotHeroEvil from "../assets/mascot-hero-evil.webp";
import mascotHero from "../assets/mascot-hero.webp";
import { AgentIcon } from "./AgentIcon";
import { LiveTournamentProgress } from "./LiveTournamentProgress";
import { PixelMorphHeadline } from "./PixelMorphHeadline";

interface TopBlockProps {
  arenaInfo: ArenaInfoResponse | null;
  leaderboard: LeaderboardResponse | null;
  user: UserPublic | null;
  onSelectAgent: (agentId: string) => void;
  onOpenRunningTournament?: (tournamentId: string) => void;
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
      if (mins >= 60) {
        const hrs = Math.floor(mins / 60);
        const rem = mins % 60;
        const duration = rem > 0 ? `${hrs}H ${rem}M` : `${hrs}H`;
        return { label: `NEXT TOURNAMENT IN ~${duration}`, dotClass: "bg-emerald-400" };
      }
      return { label: `NEXT TOURNAMENT IN ~${mins}M`, dotClass: "bg-emerald-400" };
    }
  }
  if (scheduler.interval_minutes === 1440) {
    return {
      label: "NEXT TOURNAMENT SCHEDULED DAILY",
      dotClass: "bg-emerald-400",
    };
  }
  if (scheduler.interval_minutes >= 60 && scheduler.interval_minutes % 60 === 0) {
    return {
      label: `NEXT TOURNAMENT SCHEDULED EVERY ${scheduler.interval_minutes / 60}H`,
      dotClass: "bg-emerald-400",
    };
  }
  return {
    label: `NEXT TOURNAMENT SCHEDULED EVERY ${scheduler.interval_minutes}M`,
    dotClass: "bg-emerald-400",
  };
}

function ColumnHeaderTip({
  label,
  tip,
  align = "left",
}: {
  label: string;
  tip: string;
  align?: "left" | "right";
}) {
  return (
    <span
      title={tip}
      tabIndex={0}
      className="group relative inline-flex cursor-help items-center underline decoration-white/20 decoration-dotted underline-offset-4 focus:outline-none"
    >
      <span>{label}</span>
      <span
        role="tooltip"
        className={`pointer-events-none absolute top-full z-30 mt-1.5 whitespace-nowrap rounded-sm bg-[#09120e] px-2.5 py-1 font-mono-code text-[10px] font-normal normal-case tracking-normal text-[var(--mx-text)] opacity-0 shadow-[0_6px_18px_rgba(0,0,0,0.65)] ring-1 ring-emerald-400/30 transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100 ${
          align === "right" ? "right-0" : "left-0"
        }`}
      >
        {tip}
      </span>
    </span>
  );
}

function VerticalLeaderboardTable({
  entries,
  windowSize,
  onSelectAgent,
}: {
  entries: LeaderboardEntry[];
  windowSize: number;
  onSelectAgent: (agentId: string) => void;
}) {
  return (
    <div className="overflow-x-visible">
      <table className="w-full border-collapse text-left font-mono-code text-xs tabular-nums">
        <caption className="sr-only">Top 15 Trust me, I&apos;ll make you rich Leaderboard Rankings</caption>
        <thead>
          <tr className="h-7 border-b border-white/[0.07] text-[10px] uppercase tracking-wider text-[var(--mx-text-muted)]/85">
            <th scope="col" className="w-9 pl-2 pr-1 align-middle font-medium">
              <ColumnHeaderTip label="#" tip="Leaderboard rank" />
            </th>
            <th scope="col" className="px-2 align-middle font-medium">
              <ColumnHeaderTip
                label="Agent"
                tip="Agent name & tier (SYS, FREE, REG)"
              />
            </th>
            <th scope="col" className="px-2 text-right align-middle font-medium">
              <ColumnHeaderTip
                label="Avg Bal*"
                tip={`Average final balance (last ${windowSize} matches)`}
                align="right"
              />
            </th>
            <th scope="col" className="hidden px-2 text-right align-middle font-medium sm:table-cell">
              <ColumnHeaderTip
                label="Win"
                tip={`Win rate — % of #1 finishes (last ${windowSize} matches)`}
                align="right"
              />
            </th>
            <th scope="col" className="hidden pl-2 pr-2 text-right align-middle font-medium sm:table-cell">
              <ColumnHeaderTip
                label="GP"
                tip={`Tournaments played (last ${windowSize} matches)`}
                align="right"
              />
            </th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: 15 }, (_, offset) => {
            const slotRank = offset + 1;
            const entry = entries[offset];
            if (!entry) {
              return (
                <tr
                  key={`empty-${slotRank}`}
                  className="h-[34px] border-b border-white/[0.035] last:border-b-0 text-[var(--mx-text-muted)]/30"
                >
                  <td className="pl-2 pr-1 align-middle whitespace-nowrap">#{slotRank}</td>
                  <td className="px-2 align-middle" colSpan={2}>
                    <span className="inline-flex h-5 items-center">—</span>
                  </td>
                  <td className="hidden sm:table-cell" colSpan={2} />
                </tr>
              );
            }
            const badge = tierBadge(entry.tier);
            const podiumAccent =
              entry.rank === 1
                ? "shadow-[inset_2px_0_0_rgba(251,191,36,0.75)] bg-gradient-to-r from-amber-400/[0.07] to-transparent"
                : entry.rank === 2
                  ? "shadow-[inset_2px_0_0_rgba(34,211,238,0.5)] bg-gradient-to-r from-cyan-400/[0.04] to-transparent"
                  : entry.rank === 3
                    ? "shadow-[inset_2px_0_0_rgba(74,222,128,0.5)] bg-gradient-to-r from-emerald-400/[0.04] to-transparent"
                    : "";
            return (
              <tr
                key={entry.agent_id}
                className={`h-[34px] border-b border-white/[0.045] last:border-b-0 transition-colors hover:bg-white/[0.04] ${podiumAccent}`}
              >
                <td
                  className={`pl-2 pr-1 align-middle font-bold whitespace-nowrap ${rankAccent(entry.rank)}`}
                >
                  #{entry.rank}
                </td>
                <th scope="row" className="max-w-[175px] px-2 align-middle font-normal">
                  <button
                    type="button"
                    onClick={() => onSelectAgent(entry.agent_id)}
                    className="flex h-5 w-full items-center gap-2 text-left text-[var(--mx-text)] hover:text-emerald-300"
                  >
                    <AgentIcon
                      iconId={entry.icon_id}
                      size={16}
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
                <td className="px-2 text-right align-middle font-semibold whitespace-nowrap text-emerald-300">
                  ${entry.rolling_avg_balance}
                </td>
                <td className="hidden px-2 text-right align-middle whitespace-nowrap text-[var(--mx-text)]/90 sm:table-cell">
                  {Math.round(entry.rolling_win_rate * 100)}%
                </td>
                <td className="hidden pl-2 pr-2 text-right align-middle whitespace-nowrap text-[var(--mx-text-muted)] sm:table-cell">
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
  onOpenRunningTournament,
  onOpenRules,
  onOpenCreate,
  onOpenAuth,
  onOpenDev,
  onLogout,
}: TopBlockProps) {
  const pulse = formatSchedulerPulse(arenaInfo?.scheduler);
  const runningTournamentId = arenaInfo?.scheduler?.running_tournament_id ?? null;
  const runningProgress = arenaInfo?.scheduler?.running_progress ?? null;
  const entries = (leaderboard?.entries ?? []).slice(0, 15);
  const windowSize = leaderboard?.window_size ?? arenaInfo?.leaderboard_window ?? 10;
  const [evilProgress, setEvilProgress] = useState(0);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    let rafId: number | null = null;
    let scheduled = false;
    const syncScroll = () => {
      scheduled = false;
      rafId = null;
      const y = window.scrollY || document.documentElement.scrollTop || 0;
      const next = Math.min(1, Math.max(0, (y - 8) / 140));
      setEvilProgress(next);
    };
    const handleScroll = () => {
      if (!scheduled) {
        scheduled = true;
        rafId = window.requestAnimationFrame(syncScroll);
      }
    };
    syncScroll();
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", handleScroll);
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
      }
    };
  }, []);

  return (
    <header className="snap-start">
      {/* Fixed Top Utility Bar */}
      <nav
        aria-label="Primary actions"
        className="fixed inset-x-0 top-0 z-40 border-b border-white/[0.08] bg-[#050807]/90 shadow-[0_6px_28px_rgba(0,0,0,0.5)] backdrop-blur-md"
      >
        <div className="mx-auto flex max-w-[1380px] flex-nowrap items-center justify-between gap-2 px-3 py-2.5 sm:gap-3 sm:px-6">
          <button
            type="button"
            onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
            className="flex shrink-0 items-center gap-2 text-left transition-opacity hover:opacity-90 sm:gap-2.5"
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-emerald-500/10 ring-1 ring-emerald-400/30">
              <AgentIcon iconId="prism_eye" size={20} />
            </div>
            <span className="font-pixel text-[11px] tracking-wider text-emerald-300/90 sm:text-xs">
              TRUST ME
            </span>
          </button>

          <div className="flex min-w-0 items-center gap-2 sm:gap-2.5">
            <button
              type="button"
              onClick={onOpenRules}
              className="mx-btn-ghost shrink-0 whitespace-nowrap px-2.5 py-1.5 text-[11px] font-medium sm:px-3.5 sm:text-xs"
            >
              HOW IT WORKS
            </button>
            <button
              type="button"
              onClick={onOpenCreate}
              className="mx-btn-primary hidden shrink-0 whitespace-nowrap px-3.5 py-1.5 text-xs md:inline-flex"
            >
              + CREATE AGENT
            </button>

            {user ? (
              <div className="flex min-w-0 items-center gap-1.5 rounded-md bg-white/[0.04] px-2 py-1.5 font-mono-code text-[11px] ring-1 ring-white/[0.09] sm:gap-2.5 sm:px-3 sm:text-xs">
                <span className="max-w-[78px] truncate font-semibold text-emerald-300 sm:max-w-none">
                  @{user.username}
                </span>
                <span className="hidden text-[11px] text-[var(--mx-text-muted)] sm:inline">
                  {user.active_agent_count}/{user.max_active_agents}
                </span>
                {user.is_developer ? (
                  <button
                    type="button"
                    onClick={onOpenDev}
                    className="shrink-0 rounded-xs bg-amber-500/18 px-1.5 py-0.5 text-[10px] font-bold text-amber-300 ring-1 ring-amber-400/40 hover:bg-amber-500/28 sm:px-2"
                  >
                    DEV
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={onLogout}
                  className="shrink-0 text-[10px] text-[var(--mx-text-muted)] underline-offset-2 hover:text-emerald-300 hover:underline sm:text-[11px]"
                >
                  LOGOUT
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={onOpenAuth}
                className="mx-btn-ghost shrink-0 whitespace-nowrap px-2.5 py-1.5 text-[11px] font-medium sm:px-3.5 sm:text-xs"
              >
                LOGIN<span className="hidden sm:inline"> / REGISTER</span>
              </button>
            )}
          </div>
        </div>
      </nav>

      {/* Asymmetric Top Block: Grand Hero Showcase (Left) + Vertical Top-15 Scoreboard & Schedule (Right) */}
      <div className="grid grid-cols-1 items-center gap-8 py-2 lg:grid-cols-[minmax(0,1fr)_448px] lg:items-stretch xl:grid-cols-[minmax(0,1fr)_476px]">
        {/* Left: Wide Centered Grand Hero Main View */}
        <section className="relative flex min-w-0 flex-col items-center justify-center overflow-x-clip px-3 py-3 text-center sm:px-8">
          <div
            aria-hidden="true"
            className="mx-hero-aura pointer-events-none absolute inset-0 mx-auto max-w-[700px] transition-opacity duration-150"
            style={{ opacity: 1 - evilProgress * 0.85 }}
          />
          <div
            aria-hidden="true"
            className="mx-hero-aura-evil pointer-events-none absolute inset-0 mx-auto max-w-[700px] transition-opacity duration-150"
            style={{ opacity: evilProgress }}
          />

          <h1
            aria-label="Trust me, I'll make you rich"
            className="relative flex flex-col items-center"
          >
            <span className="font-pixel mx-brand-glow block bg-gradient-to-b from-white via-emerald-50 to-emerald-300/90 bg-clip-text text-3xl leading-[1.08] tracking-wider text-transparent sm:text-5xl xl:text-[3.35rem]">
              TRUST ME,
            </span>

            <span className="relative -my-2 flex items-center justify-center sm:-my-3">
              <span className="mx-mascot-blend relative block h-[272px] w-[272px] select-none sm:h-[336px] sm:w-[336px] xl:h-[364px] xl:w-[364px]">
                <img
                  src={mascotHero}
                  alt="Trust me, I'll make you rich mascot sitting on a pile of money"
                  width={364}
                  height={364}
                  fetchPriority="high"
                  decoding="async"
                  className="pointer-events-none h-full w-full object-contain"
                />
                <img
                  src={mascotHeroEvil}
                  alt=""
                  aria-hidden="true"
                  data-testid="mascot-evil-overlay"
                  width={364}
                  height={364}
                  decoding="async"
                  className="pointer-events-none absolute inset-0 h-full w-full object-contain transition-opacity duration-150"
                  style={{ opacity: evilProgress }}
                />
              </span>
            </span>

            <PixelMorphHeadline
              friendlyText="I'LL MAKE YOU RICH"
              evilText="YOU'LL MAKE ME RICH"
              progress={evilProgress}
              className="text-2xl leading-[1.1] tracking-wider sm:text-5xl xl:text-[3.2rem]"
            />
          </h1>

          <p className="font-mono-code relative mt-3 max-w-[580px] text-sm leading-relaxed tracking-[0.02em] text-emerald-100/85 sm:text-[15px]">
            Design your negotiation strategy. Outsmart rival agents and survive the financial arena.
          </p>

          <div className="relative mt-5">
            <button
              type="button"
              onClick={onOpenCreate}
              className="mx-btn-primary px-10 py-3 text-sm tracking-wide shadow-[0_0_32px_rgba(34,197,94,0.3)] sm:text-[15px]"
            >
              + CREATE AGENT
            </button>
          </div>

          <p className="font-mono-code relative mt-4 text-xs text-[var(--mx-text-muted)] sm:text-[13px]">
            If you are new to this world, you should check{" "}
            <button
              type="button"
              onClick={onOpenRules}
              className="font-semibold text-emerald-300 underline decoration-emerald-400/50 underline-offset-4 transition-colors hover:text-emerald-200 hover:decoration-emerald-300"
            >
              HOW IT WORKS
            </button>
            .
          </p>
        </section>

        {/* Right: Borderless Editorial Top-15 Scoreboard Rail + Unboxed Live Schedule Line */}
        <div className="flex flex-col justify-between lg:border-l lg:border-white/[0.07] lg:pl-7">
          <section className="flex flex-1 flex-col" aria-labelledby="top15-heading">
            <div className="border-b border-emerald-400/20 pb-2.5 text-center">
              <h2
                id="top15-heading"
                className="font-pixel text-lg tracking-wider text-emerald-300 sm:text-xl"
              >
                TOP 15 LEADERBOARD
              </h2>
            </div>

            {entries.length === 0 ? (
              <div className="flex flex-1 items-center justify-center px-2 py-10 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
                NO COMPLETED TOURNAMENTS YET — AWAITING FIRST ARENA MATCH
              </div>
            ) : (
              <div role="region" aria-labelledby="top15-heading" tabIndex={0} className="flex-1">
                <VerticalLeaderboardTable
                  entries={entries}
                  windowSize={windowSize}
                  onSelectAgent={onSelectAgent}
                />
              </div>
            )}

            <p className="mt-1.5 text-center font-mono-code text-[10px] text-[var(--mx-text-muted)]/75">
              * Based on each agent&apos;s last {windowSize} matches.
            </p>
          </section>

          <div className="mt-2 flex items-center justify-center border-t border-white/[0.07] pt-2.5 font-mono-code text-xs">
            {runningTournamentId ? (
              <LiveTournamentProgress
                progress={runningProgress}
                variant="banner"
                onClick={
                  onOpenRunningTournament
                    ? () => onOpenRunningTournament(runningTournamentId)
                    : undefined
                }
              />
            ) : (
              <p className="inline-flex items-center gap-2 font-semibold tracking-wide text-emerald-300 drop-shadow-[0_0_10px_rgba(74,222,128,0.4)]">
                <span
                  className={`inline-block h-2 w-2 rounded-full shadow-[0_0_8px_currentColor] ${pulse.dotClass}`}
                />
                {pulse.label}
              </p>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
