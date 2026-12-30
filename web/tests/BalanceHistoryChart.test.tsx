import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AgentBalanceSeries, TournamentParticipantSummary } from "../src/api/types";
import { BalanceHistoryChart } from "../src/components/BalanceHistoryChart";
import { buildParticipantColorMap } from "../src/lib/agentColors";

const PARTICIPANTS: TournamentParticipantSummary[] = [
  {
    seat_index: 0,
    agent_id: "agt_1",
    name: "Alice",
    icon_id: "neon_fox",
    tier: "system",
    owner_username: null,
    version_number: 1,
    initial_balance: "1000.00",
    final_balance: "1180.00",
    final_rank: 1,
    eliminated: false,
    idle_decay_amount: "40.00",
    role: "regular",
    pov_accessible: true,
  },
  {
    seat_index: 1,
    agent_id: "agt_2",
    name: "Bob",
    icon_id: "byte_viper",
    tier: "free",
    owner_username: null,
    version_number: 1,
    initial_balance: "400.00",
    final_balance: "1100.00",
    final_rank: 2,
    eliminated: false,
    idle_decay_amount: "0.00",
    role: "doubler",
    pov_accessible: true,
  },
  {
    seat_index: 2,
    agent_id: "agt_3",
    name: "Carol",
    icon_id: "chrome_owl",
    tier: "free",
    owner_username: null,
    version_number: 1,
    initial_balance: "1000.00",
    final_balance: "0.00",
    pre_elimination_balance: "562.50",
    final_rank: 3,
    eliminated: true,
    idle_decay_amount: "250.00",
    role: "regular",
    pov_accessible: true,
  },
];

const SERIES: AgentBalanceSeries[] = [
  { agent_id: "agt_1", encounter_count: 2, balances: ["1000.00", "900.00", "1033.00", "1180.00"] },
  { agent_id: "agt_2", encounter_count: 2, balances: ["400.00", "595.00", "455.00", "1100.00"] },
  { agent_id: "agt_3", encounter_count: 2, balances: ["1000.00", "950.00", "812.50", "0.00"] },
];

describe("BalanceHistoryChart", () => {
  it("renders per-agent balance lines with consistent seat colors and switches POV on legend click", () => {
    const onSelectPov = vi.fn();
    const colorMap = buildParticipantColorMap(PARTICIPANTS);

    const { container } = render(
      <BalanceHistoryChart
        participants={PARTICIPANTS}
        balanceHistory={SERIES}
        colorByAgentId={colorMap}
        activePovId="agt_1"
        tournamentStatus="completed"
        onSelectPov={onSelectPov}
      />,
    );

    expect(
      screen.getByRole("img", { name: /Agent balance progression across tournament encounters/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/BALANCE PER ENCOUNTER/i)).toBeInTheDocument();
    expect(screen.getByText(/ENCOUNTER COUNT/i)).toBeInTheDocument();
    expect(screen.queryByText(/^Final$/)).not.toBeInTheDocument();
    expect(screen.getByText("$1180.00")).toBeInTheDocument();
    expect(screen.getByText("$1100.00")).toBeInTheDocument();
    expect(screen.getByText("$0.00")).toBeInTheDocument();

    const polylines = container.querySelectorAll("polyline");
    expect(polylines).toHaveLength(3);
    expect(polylines[0]?.getAttribute("stroke")).toBe(colorMap.get("agt_1"));
    expect(polylines[1]?.getAttribute("stroke")).toBe(colorMap.get("agt_2"));
    expect(polylines[2]?.getAttribute("stroke")).toBe(colorMap.get("agt_3"));

    fireEvent.click(screen.getByRole("button", { name: /Balance series: Bob/i }));
    expect(onSelectPov).toHaveBeenCalledWith("agt_2");
  });

  it("shows a clean unlock message when a running tournament has no public balance history", () => {
    render(
      <BalanceHistoryChart
        participants={PARTICIPANTS}
        balanceHistory={[]}
        colorByAgentId={buildParticipantColorMap(PARTICIPANTS)}
        activePovId={null}
        tournamentStatus="running"
        onSelectPov={vi.fn()}
      />,
    );

    expect(
      screen.getByText(/BALANCE TRAJECTORY UNLOCKS WHEN TOURNAMENT COMPLETES/i),
    ).toBeInTheDocument();
  });

  it("renders separate DECAY and SPLIT settlement steps and toggles between FULL BALANCE and NET P&L", () => {
    const twoStepSeries: AgentBalanceSeries[] = [
      // Start, E1, E2, After Decay, After Split
      {
        agent_id: "agt_1",
        encounter_count: 2,
        balances: ["1000.00", "900.00", "1033.00", "993.00", "1180.00"],
      },
      {
        agent_id: "agt_2",
        encounter_count: 2,
        balances: ["400.00", "595.00", "455.00", "455.00", "1100.00"],
      },
      {
        agent_id: "agt_3",
        encounter_count: 2,
        balances: ["1000.00", "950.00", "812.50", "562.50", "0.00"],
      },
    ];

    render(
      <BalanceHistoryChart
        participants={PARTICIPANTS}
        balanceHistory={twoStepSeries}
        colorByAgentId={buildParticipantColorMap(PARTICIPANTS)}
        activePovId="agt_1"
        tournamentStatus="completed"
        onSelectPov={vi.fn()}
      />,
    );

    // Separate DECAY and SPLIT markers on the X-axis
    expect(screen.getByText("DECAY")).toBeInTheDocument();
    expect(screen.getByText("SPLIT")).toBeInTheDocument();

    // Default FULL BALANCE mode
    const fullBtn = screen.getByRole("button", { name: /^FULL BALANCE$/i });
    const netBtn = screen.getByRole("button", { name: /^NET P&L$/i });
    expect(fullBtn).toHaveAttribute("aria-pressed", "true");
    expect(netBtn).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("$1180.00")).toBeInTheDocument();
    expect(screen.getByText("$1100.00")).toBeInTheDocument();

    // Switch to NET P&L (subtracts initial_balance: $1000 Regular / $400 Doubler)
    fireEvent.click(netBtn);
    expect(netBtn).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("+$180.00")).toBeInTheDocument();
    expect(screen.getByText("+$700.00")).toBeInTheDocument();
    expect(screen.getByText("-$1000.00")).toBeInTheDocument();
    expect(screen.getByTestId("balance-zero-line")).toBeInTheDocument();
  });
});
