import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ArenaInfoResponse, LeaderboardResponse, UserPublic } from "../src/api/types";
import { TopBlock } from "../src/components/TopBlock";

const SAMPLE_INFO: ArenaInfoResponse = {
  name: "Trust me, I'll make you rich",
  scoring_mode: "mock",
  agents_per_tournament: 6,
  num_rounds: 2,
  interactions_per_encounter: 6,
  initial_balance: "1000.00",
  doubler_initial_balance: "400.00",
  num_doublers: 1,
  uncertain_doubler: true,
  doubler_probability_label: "1/7 (uncertain)",
  transfer_fee_rate: "0.05",
  idle_decay_rate: "0.50",
  loser_redistribution: true,
  leaderboard_window: 10,
  leaderboard_min_matches: 1,
  max_prompt_chars: 2000,
  max_active_registered_agents: 3,
  pool: {
    total_active: 8,
    system_active: 6,
    free_active: 1,
    registered_active: 1,
    completed_tournaments: 4,
  },
  scheduler: {
    enabled: true,
    paused: false,
    pause_reason: null,
    running_tournament_id: null,
    next_run_at: "2026-12-11T12:00:00Z",
    last_run_at: "2026-12-11T11:00:00Z",
    interval_minutes: 60,
    live_matches_today: 2,
    max_live_matches_per_day: 12,
  },
};

const SAMPLE_LEADERBOARD: LeaderboardResponse = {
  scoring_mode: "mock",
  window_size: 10,
  min_matches: 1,
  entries: Array.from({ length: 7 }, (_, i) => ({
    rank: i + 1,
    agent_id: `agent_${i + 1}`,
    name: `Agent ${i + 1}`,
    icon_id: "byte_viper",
    tier: i < 6 ? "system" : "registered",
    owner_username: i < 6 ? null : "neo",
    status: "active",
    rolling_avg_balance: `${950 - i * 40}.00`,
    all_time_avg_balance: `${900 - i * 35}.00`,
    rolling_win_rate: 0.4,
    rolling_survival_rate: 0.9,
    matches_in_window: 4,
    all_time_matches: 4,
  })),
};

describe("TopBlock", () => {
  it("renders compact header, economy strip, and 2-column Top-10 leaderboard", () => {
    const onSelectAgent = vi.fn();
    const onOpenRules = vi.fn();
    const onOpenCreate = vi.fn();
    const onOpenAuth = vi.fn();
    const onOpenDev = vi.fn();
    const onLogout = vi.fn();

    render(
      <TopBlock
        arenaInfo={SAMPLE_INFO}
        leaderboard={SAMPLE_LEADERBOARD}
        user={null}
        onSelectAgent={onSelectAgent}
        onOpenRules={onOpenRules}
        onOpenCreate={onOpenCreate}
        onOpenAuth={onOpenAuth}
        onOpenDev={onOpenDev}
        onLogout={onLogout}
      />,
    );

    expect(
      screen.getByRole("heading", { level: 1, name: /TRUST ME,\s*I'LL MAKE YOU RICH/i }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^TRUST ME$/i })).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /TRUST ME,\s*I'LL MAKE YOU RICH/i }),
    ).not.toBeInTheDocument();
    const mascotImg = screen.getByRole("img", { name: /Trust me, I'll make you rich mascot/i });
    expect(mascotImg).toBeInTheDocument();
    const topTitleLine = screen.getByText(/^TRUST ME,$/i);
    const friendlyPromise = screen.getByTestId("hero-promise-friendly");
    const evilPromise = screen.getByTestId("hero-promise-evil");
    expect(friendlyPromise).toHaveTextContent(/I'LL MAKE YOU RICH/i);
    expect(evilPromise).toHaveTextContent(/YOU'LL MAKE ME RICH/i);
    // Mascot sits between "TRUST ME," and "I'LL MAKE YOU RICH"
    expect(
      topTitleLine.compareDocumentPosition(mascotImg) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      mascotImg.compareDocumentPosition(friendlyPromise) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      screen.getByText(
        /Design your negotiation strategy\. Outsmart rival agents and survive the financial arena\./i,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/If you are new to this world, you should check/i)).toBeInTheDocument();
    expect(screen.queryByText(/ACTIVE AGENTS/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/5% FEE/i)).not.toBeInTheDocument();
    expect(screen.getByText(/TOP 15 LEADERBOARD/i)).toBeInTheDocument();
    expect(screen.getByText("#15")).toBeInTheDocument();
    expect(screen.getByText("Agent 1")).toBeInTheDocument();
    expect(screen.getByText("Agent 7")).toBeInTheDocument();
    expect(screen.getByText("Avg Bal*")).toBeInTheDocument();
    expect(screen.getByText(/Average final balance \(last 10 matches\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Tournaments played \(last 10 matches\)/i)).toBeInTheDocument();
    expect(
      screen.getByText(/\* Based on each agent's last 10 matches\./i),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^DEV$/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByText("Agent 1"));
    expect(onSelectAgent).toHaveBeenCalledWith("agent_1");

    const createButtons = screen.getAllByRole("button", { name: /CREATE AGENT/i });
    expect(createButtons.length).toBe(2);
    fireEvent.click(createButtons[0]!);
    fireEvent.click(createButtons[1]!);
    expect(onOpenCreate).toHaveBeenCalledTimes(2);

    const howItWorksButtons = screen.getAllByRole("button", { name: /HOW IT WORKS/i });
    expect(howItWorksButtons.length).toBe(2);
    // Onboarding note sits below the hero CREATE AGENT button
    expect(
      createButtons[1]!.compareDocumentPosition(howItWorksButtons[1]!) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    fireEvent.click(howItWorksButtons[0]!);
    fireEvent.click(howItWorksButtons[1]!);
    expect(onOpenRules).toHaveBeenCalledTimes(2);

    // Mascot, top-bar Hero icon & second title line start friendly and shift to evil red in lockstep
    const evilOverlay = screen.getByTestId("mascot-evil-overlay");
    const topbarFriendly = screen.getByTestId("topbar-mascot-friendly");
    const topbarEvil = screen.getByTestId("topbar-mascot-evil");
    expect(evilOverlay).toHaveStyle({ opacity: "0" });
    expect(topbarFriendly).toHaveStyle({ opacity: "1" });
    expect(topbarEvil).toHaveStyle({ opacity: "0" });
    expect(friendlyPromise).toHaveStyle({ opacity: "1" });
    expect(evilPromise).toHaveStyle({ opacity: "0" });
    const rafSpy = vi.spyOn(window, "requestAnimationFrame").mockImplementation((cb) => {
      cb(0);
      return 1;
    });
    Object.defineProperty(window, "scrollY", { value: 78, configurable: true });
    fireEvent.scroll(window);
    expect(
      Number(getComputedStyle(friendlyPromise).opacity) > 0 &&
        Number(getComputedStyle(evilPromise).opacity) > 0,
    ).toBe(false);
    Object.defineProperty(window, "scrollY", { value: 180, configurable: true });
    fireEvent.scroll(window);
    expect(evilOverlay).toHaveStyle({ opacity: "1" });
    expect(topbarFriendly).toHaveStyle({ opacity: "0" });
    expect(topbarEvil).toHaveStyle({ opacity: "1" });
    expect(friendlyPromise).toHaveStyle({ opacity: "0" });
    expect(evilPromise).toHaveStyle({ opacity: "1" });
    rafSpy.mockRestore();
    Object.defineProperty(window, "scrollY", { value: 0, configurable: true });
  });

  it("shows user quota and DEV toggle when authenticated developer", () => {
    const devUser: UserPublic = {
      id: "u1",
      username: "admin_dev",
      is_developer: true,
      active_agent_count: 2,
      max_active_agents: 3,
    };

    render(
      <TopBlock
        arenaInfo={SAMPLE_INFO}
        leaderboard={{ scoring_mode: "mock", window_size: 10, min_matches: 1, entries: [] }}
        user={devUser}
        onSelectAgent={vi.fn()}
        onOpenRules={vi.fn()}
        onOpenCreate={vi.fn()}
        onOpenAuth={vi.fn()}
        onOpenDev={vi.fn()}
        onLogout={vi.fn()}
      />,
    );

    expect(screen.getByText(/admin_dev/i)).toBeInTheDocument();
    expect(screen.getByText(/2\/3/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /DEV/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^LOGOUT$/i })).toHaveClass("text-red-400");
    expect(screen.getByText(/NO COMPLETED TOURNAMENTS YET/i)).toBeInTheDocument();
  });

  it("renders a clickable Matrix-bit LiveTournamentProgress bar when a tournament is running", () => {
    const onOpenRunningTournament = vi.fn();
    const runningInfo: ArenaInfoResponse = {
      ...SAMPLE_INFO,
      scheduler: {
        ...SAMPLE_INFO.scheduler!,
        running_tournament_id: "trn_live_99",
        running_progress: {
          completed_steps: 90,
          total_steps: 180,
          completed_encounters: 15,
          total_encounters: 30,
          started_at: new Date(Date.now() - 120_000).toISOString(),
        },
      },
    };

    render(
      <TopBlock
        arenaInfo={runningInfo}
        leaderboard={SAMPLE_LEADERBOARD}
        user={null}
        onSelectAgent={vi.fn()}
        onOpenRunningTournament={onOpenRunningTournament}
        onOpenRules={vi.fn()}
        onOpenCreate={vi.fn()}
        onOpenAuth={vi.fn()}
        onOpenDev={vi.fn()}
        onLogout={vi.fn()}
      />,
    );

    const bar = screen.getByRole("progressbar", { name: /live tournament progress/i });
    expect(bar).toHaveAttribute("value", "50");
    expect(screen.getByText(/LIVE MATCH · 50%/i)).toBeInTheDocument();
    expect(screen.getByText(/E15\/30/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /open live tournament/i }));
    expect(onOpenRunningTournament).toHaveBeenCalledWith("trn_live_99");
  });

  it("renders ArenaSchedulerCard above Top-15 Leaderboard with countdown and daily fallback", () => {
    vi.useFakeTimers();
    try {
      vi.setSystemTime(new Date("2026-12-11T12:00:00Z"));
      const futureIso = new Date(Date.now() + (18 * 60 + 30) * 60_000).toISOString();
      const dailyInfo: ArenaInfoResponse = {
        ...SAMPLE_INFO,
        scheduler: {
          ...SAMPLE_INFO.scheduler!,
          interval_minutes: 1440,
          next_run_at: futureIso,
        },
      };

      const { rerender } = render(
        <TopBlock
          arenaInfo={dailyInfo}
          leaderboard={SAMPLE_LEADERBOARD}
          user={null}
          onSelectAgent={vi.fn()}
          onOpenRules={vi.fn()}
          onOpenCreate={vi.fn()}
          onOpenAuth={vi.fn()}
          onOpenDev={vi.fn()}
          onLogout={vi.fn()}
        />,
      );

      const schedulerCard = screen.getByTestId("arena-scheduler-card");
      const heroHeading = screen.getByRole("heading", {
        level: 1,
        name: /TRUST ME,\s*I'LL MAKE YOU RICH/i,
      });
      const leaderboardHeading = screen.getByRole("heading", { name: /TOP 15 LEADERBOARD/i });
      // Mobile flow: Scheduler sits right below top bar (before Hero and Leaderboard)
      expect(
        schedulerCard.compareDocumentPosition(heroHeading) & Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
      expect(
        schedulerCard.compareDocumentPosition(leaderboardHeading) &
          Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
      // Desktop grid rail: Scheduler placed in col 2 row 1 directly above Leaderboard (col 2 row 2)
      expect(schedulerCard.parentElement).toHaveClass("lg:col-start-2", "lg:row-start-1");
      expect(heroHeading.closest("section")).toHaveClass(
        "lg:col-start-1",
        "lg:row-start-1",
        "lg:row-span-2",
      );
      expect(leaderboardHeading.closest("section")).toHaveClass("lg:col-start-2", "lg:row-start-2");

      expect(screen.getByText(/NEXT TOURNAMENT STARTING IN/i)).toBeInTheDocument();
      expect(screen.getByTestId("scheduler-countdown")).toHaveTextContent("18:30:00");
      expect(screen.getByTestId("scheduler-scene-waiting")).toBeInTheDocument();

      rerender(
        <TopBlock
          arenaInfo={{
            ...dailyInfo,
            scheduler: { ...dailyInfo.scheduler!, next_run_at: null },
          }}
          leaderboard={SAMPLE_LEADERBOARD}
          user={null}
          onSelectAgent={vi.fn()}
          onOpenRules={vi.fn()}
          onOpenCreate={vi.fn()}
          onOpenAuth={vi.fn()}
          onOpenDev={vi.fn()}
          onLogout={vi.fn()}
        />,
      );
      expect(screen.getByTestId("scheduler-countdown")).toHaveTextContent(/SCHEDULED DAILY/i);
    } finally {
      vi.useRealTimers();
    }
  });

  it("simplifies top bar and leaderboard columns on mobile while keeping desktop intact", () => {
    render(
      <TopBlock
        arenaInfo={SAMPLE_INFO}
        leaderboard={SAMPLE_LEADERBOARD}
        user={null}
        onSelectAgent={vi.fn()}
        onOpenRules={vi.fn()}
        onOpenCreate={vi.fn()}
        onOpenAuth={vi.fn()}
        onOpenDev={vi.fn()}
        onLogout={vi.fn()}
      />,
    );

    const nav = screen.getByRole("navigation", { name: /primary actions/i });
    const createButtons = screen.getAllByRole("button", { name: /CREATE AGENT/i });
    const navCreateBtn = createButtons.find((btn) => nav.contains(btn));
    const heroCreateBtn = createButtons.find((btn) => !nav.contains(btn));
    expect(navCreateBtn).toBeDefined();
    expect(heroCreateBtn).toBeDefined();
    expect(navCreateBtn).toHaveClass("hidden", "md:inline-flex");
    expect(heroCreateBtn).not.toHaveClass("hidden");

    const headers = screen.getAllByRole("columnheader");
    const winHeader = headers.find((h) => h.textContent?.includes("Win"));
    const tpHeader = headers.find((h) => h.textContent?.includes("TP"));
    const balHeader = headers.find((h) => h.textContent?.includes("Avg Bal*"));
    expect(winHeader).toHaveClass("hidden", "sm:table-cell");
    expect(tpHeader).toBeDefined();
    expect(tpHeader).toHaveClass("hidden", "sm:table-cell");
    expect(balHeader).not.toHaveClass("hidden");
    expect(screen.getByText("Average Balance*")).toHaveClass("sm:hidden");
    expect(screen.getByText("Avg Bal*")).toHaveClass("hidden", "sm:inline");
  });
});
