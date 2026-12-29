import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { LiveTournamentProgress } from "../src/components/LiveTournamentProgress";
import { computeTournamentProgress } from "../src/lib/tournamentProgress";

describe("computeTournamentProgress", () => {
  it("treats 0 completed steps while running as indeterminate initializing state", () => {
    const state = computeTournamentProgress({
      completedSteps: 0,
      totalSteps: 180,
      completedEncounters: 0,
      totalEncounters: 30,
      startedAt: "2026-12-30T00:00:00Z",
      status: "running",
      nowMs: Date.parse("2026-12-30T00:00:05Z"),
    });
    expect(state.isIndeterminate).toBe(true);
    expect(state.percent).toBe(0);
    expect(state.etaLabel).toBe("INITIALIZING...");
  });

  it("shows ESTIMATING on step 1 and computes honest dynamic ETA from step 2 onward", () => {
    const stepOne = computeTournamentProgress({
      completedSteps: 1,
      totalSteps: 180,
      completedEncounters: 0,
      totalEncounters: 30,
      startedAt: "2026-12-30T00:00:00Z",
      status: "running",
      nowMs: Date.parse("2026-12-30T00:00:03Z"),
    });
    expect(stepOne.isIndeterminate).toBe(false);
    expect(stepOne.percent).toBe(1);
    expect(stepOne.etaLabel).toBe("ESTIMATING...");

    // 60 of 180 steps in 120s -> 2s/step -> 120 remaining steps = 240s = ~4m left
    const midRun = computeTournamentProgress({
      completedSteps: 60,
      totalSteps: 180,
      completedEncounters: 10,
      totalEncounters: 30,
      startedAt: "2026-12-30T00:00:00Z",
      status: "running",
      nowMs: Date.parse("2026-12-30T00:02:00Z"),
    });
    expect(midRun.isIndeterminate).toBe(false);
    expect(midRun.percent).toBe(33);
    expect(midRun.etaLabel).toBe("~4m left");

    // 175 of 180 steps in 350s -> 2s/step -> 10s left -> <30s left
    const nearEnd = computeTournamentProgress({
      completedSteps: 175,
      totalSteps: 180,
      completedEncounters: 29,
      totalEncounters: 30,
      startedAt: "2026-12-30T00:00:00Z",
      status: "running",
      nowMs: Date.parse("2026-12-30T00:05:50Z"),
    });
    expect(nearEnd.percent).toBe(97);
    expect(nearEnd.etaLabel).toBe("<30s left");
  });

  it("caps percentage at 99% while running and falls back cleanly when totalSteps is missing", () => {
    const settling = computeTournamentProgress({
      completedSteps: 180,
      totalSteps: 180,
      completedEncounters: 30,
      totalEncounters: 30,
      startedAt: "2026-12-30T00:00:00Z",
      status: "running",
      nowMs: Date.parse("2026-12-30T00:06:00Z"),
    });
    expect(settling.percent).toBe(99);
    expect(settling.etaLabel).toBe("SETTLING...");

    const missing = computeTournamentProgress({
      completedSteps: 0,
      totalSteps: 0,
      completedEncounters: 0,
      totalEncounters: 0,
      startedAt: null,
      status: "running",
    });
    expect(missing.isIndeterminate).toBe(true);
    expect(missing.percent).toBeNull();
    expect(missing.etaLabel).toBe("IN PROGRESS");
  });
});

describe("LiveTournamentProgress", () => {
  it("renders a native determinate <progress> bar with Matrix telemetry and handles click", () => {
    const onClick = vi.fn();
    render(
      <LiveTournamentProgress
        progress={{
          completed_steps: 72,
          total_steps: 180,
          completed_encounters: 12,
          total_encounters: 30,
          started_at: "2026-12-30T00:00:00Z",
        }}
        nowMs={Date.parse("2026-12-30T00:02:24Z")}
        variant="banner"
        onClick={onClick}
      />,
    );

    const bar = screen.getByRole("progressbar", { name: /live tournament progress/i });
    expect(bar.tagName).toBe("PROGRESS");
    expect(bar).toHaveAttribute("max", "100");
    expect(bar).toHaveAttribute("value", "40");
    expect(screen.getByText(/40%/)).toBeInTheDocument();
    expect(screen.getByText(/E12\/30/)).toBeInTheDocument();
    expect(screen.getByText(/~4m left/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /open live tournament/i }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("omits value attribute on native <progress> when indeterminate/initializing", () => {
    render(
      <LiveTournamentProgress
        progress={null}
        variant="compact"
      />,
    );

    const bar = screen.getByRole("progressbar", { name: /live tournament progress/i });
    expect(bar.tagName).toBe("PROGRESS");
    expect(bar).not.toHaveAttribute("value");
    expect(screen.getByText(/IN PROGRESS/i)).toBeInTheDocument();
  });
});
