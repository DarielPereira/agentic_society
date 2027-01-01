import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ArenaInfoResponse } from "../src/api/types";
import {
  ArenaSchedulerCard,
  formatCountdown,
} from "../src/components/ArenaSchedulerCard";

const BASE_INFO: ArenaInfoResponse = {
  name: "Trust me, I'll make you rich",
  scoring_mode: "live",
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
    total_active: 14,
    system_active: 6,
    free_active: 5,
    registered_active: 3,
    completed_tournaments: 12,
  },
  scheduler: {
    enabled: true,
    paused: false,
    pause_reason: null,
    running_tournament_id: null,
    running_progress: null,
    next_run_at: null,
    last_run_at: null,
    interval_minutes: 1440,
    live_matches_today: 0,
    max_live_matches_per_day: 3,
  },
};

afterEach(() => {
  vi.useRealTimers();
});

describe("ArenaSchedulerCard", () => {
  it("formats HH:MM:SS, multi-day, and starting-soon countdowns accurately", () => {
    expect(formatCountdown(0)).toBe("STARTING SOON...");
    expect(formatCountdown(-5000)).toBe("STARTING SOON...");
    expect(formatCountdown(3_661_000)).toBe("01:01:01");
    expect(formatCountdown(90_061_000)).toBe("1D 01:01:01");
  });

  it("renders WAITING state with live 1s ticking countdown, waiting scene, and desktop-only help popover", () => {
    vi.useFakeTimers();
    const now = new Date("2027-01-01T12:00:00Z");
    vi.setSystemTime(now);

    const waitingInfo: ArenaInfoResponse = {
      ...BASE_INFO,
      scheduler: {
        ...BASE_INFO.scheduler!,
        next_run_at: new Date(now.getTime() + (2 * 3600 + 5 * 60 + 9) * 1000).toISOString(),
      },
    };

    render(<ArenaSchedulerCard arenaInfo={waitingInfo} />);

    expect(screen.getByText(/NEXT TOURNAMENT STARTING IN/i)).toBeInTheDocument();
    expect(screen.getByTestId("scheduler-countdown")).toHaveTextContent("02:05:09");
    expect(screen.getByTestId("scheduler-scene-waiting")).toBeInTheDocument();
    expect(screen.getByText(/6\/14 ACTIVE/i)).toBeInTheDocument();

    // Ticks down every second
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(screen.getByTestId("scheduler-countdown")).toHaveTextContent("02:05:07");

    // Desktop-only help icon button toggles structured WAITING guidance
    const helpBtn = screen.getByRole("button", { name: /scheduler status details/i });
    expect(helpBtn).toHaveClass("hidden", "md:inline-flex");
    expect(helpBtn).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByTestId("scheduler-help-popover")).not.toBeInTheDocument();

    fireEvent.click(helpBtn);
    expect(helpBtn).toHaveAttribute("aria-expanded", "true");
    const popover = screen.getByTestId("scheduler-help-popover");
    expect(popover).toHaveTextContent(/deploy/i);
    expect(popover).toHaveTextContent(/draft/i);

    // Pressing Escape dismisses popover cleanly
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByTestId("scheduler-help-popover")).not.toBeInTheDocument();
    expect(helpBtn).toHaveAttribute("aria-expanded", "false");

    // Clicking outside dismisses popover cleanly
    fireEvent.click(helpBtn);
    expect(screen.getByTestId("scheduler-help-popover")).toBeInTheDocument();
    fireEvent.pointerDown(document.body);
    expect(screen.queryByTestId("scheduler-help-popover")).not.toBeInTheDocument();
  });

  it("renders LIVE state with negotiating-agents scene, integrated progress bar, and live help guidance", () => {
    const onOpenRunning = vi.fn();
    const liveInfo: ArenaInfoResponse = {
      ...BASE_INFO,
      scheduler: {
        ...BASE_INFO.scheduler!,
        running_tournament_id: "trn_live_77",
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
      <ArenaSchedulerCard
        arenaInfo={liveInfo}
        onOpenRunningTournament={onOpenRunning}
      />,
    );

    expect(screen.getByTestId("scheduler-scene-live")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: /live tournament progress/i })).toHaveAttribute(
      "value",
      "50",
    );

    // Opening desktop help popover does NOT trigger live tournament navigation
    const helpBtn = screen.getByRole("button", { name: /scheduler status details/i });
    fireEvent.click(helpBtn);
    expect(onOpenRunning).not.toHaveBeenCalled();
    expect(screen.getByTestId("scheduler-help-popover")).toHaveTextContent(/underway/i);

    // Clicking the live tournament button opens the running match
    fireEvent.click(screen.getByRole("button", { name: /open live tournament/i }));
    expect(onOpenRunning).toHaveBeenCalledWith("trn_live_77");
  });

  it("renders PAUSED state with sleepy scene, neutral copy without leaking billing reasons, and paused help", () => {
    const pausedInfo: ArenaInfoResponse = {
      ...BASE_INFO,
      scheduler: {
        ...BASE_INFO.scheduler!,
        paused: true,
        pause_reason: "Auto-paused: LLM spending cap / billing 429 encountered",
      },
    };

    render(<ArenaSchedulerCard arenaInfo={pausedInfo} />);

    expect(screen.getByText(/SCHEDULER PAUSED/i)).toBeInTheDocument();
    expect(screen.getByTestId("scheduler-scene-paused")).toBeInTheDocument();
    expect(screen.queryByText(/billing 429/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /scheduler status details/i }));
    const popover = screen.getByTestId("scheduler-help-popover");
    expect(popover).toHaveTextContent(/temporarily paused/i);
    expect(popover).not.toHaveTextContent(/billing 429/i);
  });
});
