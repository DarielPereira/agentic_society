import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { arenaApi } from "../src/api/client";
import type {
  TournamentDetail,
  TournamentListItem,
  TournamentOmniscientReplay,
  TournamentPovReplay,
  UserPublic,
} from "../src/api/types";
import { TournamentsTab } from "../src/components/TournamentsTab";

const PARTICIPANTS = [
  {
    seat_index: 0,
    agent_id: "agt_1",
    name: "Alice",
    icon_id: "neon_fox",
    tier: "system" as const,
    owner_username: null,
    version_number: 1,
    initial_balance: "1000.00",
    final_balance: "1180.00",
    final_rank: 1,
    eliminated: false,
    idle_decay_amount: "40.00",
    role: "regular" as const,
    pov_accessible: true,
  },
  {
    seat_index: 1,
    agent_id: "agt_2",
    name: "Private Viper",
    icon_id: "byte_viper",
    tier: "registered" as const,
    owner_username: "rival",
    version_number: 2,
    initial_balance: "400.00",
    final_balance: "1100.00",
    final_rank: 2,
    eliminated: false,
    idle_decay_amount: "0.00",
    role: "doubler" as const,
    pov_accessible: false,
  },
  {
    seat_index: 2,
    agent_id: "agt_3",
    name: "Eliminated Bot",
    icon_id: "chrome_owl",
    tier: "free" as const,
    owner_username: null,
    version_number: 1,
    initial_balance: "1000.00",
    final_balance: "0.00",
    pre_elimination_balance: "562.50",
    final_rank: 3,
    eliminated: true,
    idle_decay_amount: "250.00",
    role: "regular" as const,
    pov_accessible: true,
  },
];

const TOURNAMENTS: TournamentListItem[] = [
  {
    id: "trn_done",
    mode: "mock",
    status: "completed",
    seed: 42,
    started_at: "2026-12-12T09:00:00Z",
    completed_at: "2026-12-12T09:04:00Z",
    doubler_agent_id: "agt_2",
    winner_agent_id: "agt_1",
    winner_name: "Alice",
    winner_balance: "1180.00",
    participants: PARTICIPANTS,
  },
  {
    id: "trn_live",
    mode: "mock",
    status: "running",
    seed: 43,
    started_at: "2026-12-12T10:00:00Z",
    completed_at: null,
    doubler_agent_id: null,
    winner_agent_id: null,
    winner_name: null,
    winner_balance: null,
    participants: PARTICIPANTS,
  },
];

const DETAIL: TournamentDetail = {
  id: "trn_done",
  mode: "mock",
  status: "completed",
  seed: 42,
  started_at: "2026-12-12T09:00:00Z",
  completed_at: "2026-12-12T09:04:00Z",
  num_rounds: 2,
  interactions_per_encounter: 2,
  total_encounters: 2,
  completed_encounters: 2,
  doubler_agent_id: "agt_2",
  error_message: null,
  participants: PARTICIPANTS,
  balance_history: [
    { agent_id: "agt_1", encounter_count: 2, balances: ["1000.00", "900.00", "1033.00", "1180.00"] },
    { agent_id: "agt_2", encounter_count: 2, balances: ["400.00", "595.00", "455.00", "1100.00"] },
    { agent_id: "agt_3", encounter_count: 2, balances: ["1000.00", "900.00", "812.50", "0.00"] },
  ],
};

const POV_REPLAY: TournamentPovReplay = {
  tournament_id: "trn_done",
  status: "completed",
  agent_id: "agt_1",
  agent_name: "Alice",
  agent_icon_id: "neon_fox",
  agent_tier: "system",
  version_number: 1,
  role: "regular",
  initial_balance: "1000.00",
  final_balance: "1180.00",
  final_rank: 1,
  eliminated: false,
  participants: PARTICIPANTS,
  encounters: [
    {
      round_num: 1,
      encounter_num: 1,
      opener_agent_id: "agt_1",
      opener_name: "Alice",
      responder_agent_id: "agt_2",
      responder_name: "Private Viper",
      started_at: "2026-12-12T09:00:10Z",
      completed_at: "2026-12-12T09:01:00Z",
      steps: [
        {
          step: 1,
          speaker_agent_id: "agt_1",
          speaker_name: "Alice",
          counterparty_agent_id: "agt_2",
          counterparty_name: "Private Viper",
          private_thought: "Probe Viper with $100 to test if they double.",
          public_message: "Sending $100 to open cooperation.",
          transfer_status: "succeeded",
          transfer_amount: "100.00",
          fee_amount: "5.00",
          minted_bonus: null,
          credited_amount: "95.00",
          rejection_reason: null,
          fallback_reason: null,
          created_at: "2026-12-12T09:00:15Z",
        },
        {
          step: 2,
          speaker_agent_id: "agt_2",
          speaker_name: "Private Viper",
          counterparty_agent_id: "agt_1",
          counterparty_name: "Alice",
          private_thought: null,
          public_message: "Thanks! Sending $140 back.",
          transfer_status: "succeeded",
          transfer_amount: "140.00",
          fee_amount: "7.00",
          minted_bonus: null,
          credited_amount: "133.00",
          rejection_reason: null,
          fallback_reason: null,
          created_at: "2026-12-12T09:00:30Z",
        },
      ],
      belief_snapshot: {
        round_num: 1,
        encounter_num: 1,
        agent_id: "agt_1",
        truncated: false,
        fallback_reason: null,
        created_at: "2026-12-12T09:01:00Z",
        belief_graph: {
          agent_id: "agt_1",
          verified: {
            agt_2: {
              encounters_met: 1,
              sent_count: 1,
              total_sent: "100.00",
              received_count: 1,
              total_received: "133.00",
              net_flow: "33.00",
              last_round_met: 1,
            },
          },
          beliefs: {
            agt_2: {
              trust: "high",
              suspected_role: "doubler",
              note: "Viper returned more than my probe!",
            },
          },
          claims: [],
          strategic_plan: "Partner with Viper in Round 2.",
          next_claim_id: 1,
        },
      },
    },
    {
      round_num: 2,
      encounter_num: 1,
      opener_agent_id: "agt_2",
      opener_name: "Private Viper",
      responder_agent_id: "agt_1",
      responder_name: "Alice",
      started_at: "2026-12-12T09:02:00Z",
      completed_at: "2026-12-12T09:03:00Z",
      steps: [
        {
          step: 1,
          speaker_agent_id: "agt_1",
          speaker_name: "Alice",
          counterparty_agent_id: "agt_2",
          counterparty_name: "Private Viper",
          private_thought: "Try an overdraft transfer to check edge handling.",
          public_message: "Holding funds this step.",
          transfer_status: "rejected",
          transfer_amount: "9999.00",
          fee_amount: null,
          minted_bonus: null,
          credited_amount: null,
          rejection_reason: "Insufficient funds",
          fallback_reason: null,
          created_at: "2026-12-12T09:02:20Z",
        },
      ],
      belief_snapshot: null,
    },
  ],
};

const OMNI_REPLAY: TournamentOmniscientReplay = {
  tournament: DETAIL,
  encounters: [
    {
      round_num: 1,
      encounter_num: 1,
      opener_agent_id: "agt_1",
      opener_name: "Alice",
      responder_agent_id: "agt_2",
      responder_name: "Private Viper",
      started_at: "2026-12-12T09:00:10Z",
      completed_at: "2026-12-12T09:01:00Z",
      steps: [
        {
          ...POV_REPLAY.encounters[0]!.steps[0]!,
          minted_bonus: "100.00",
          credited_amount: "195.00",
        },
        {
          ...POV_REPLAY.encounters[0]!.steps[1]!,
          private_thought: "Secret Doubler thought: hook Alice for Round 2.",
        },
      ],
      belief_snapshots: {
        agt_1: POV_REPLAY.encounters[0]!.belief_snapshot!,
        agt_2: {
          round_num: 1,
          encounter_num: 1,
          agent_id: "agt_2",
          truncated: false,
          fallback_reason: null,
          created_at: "2026-12-12T09:01:00Z",
          belief_graph: {
            agent_id: "agt_2",
            verified: {},
            beliefs: {
              agt_1: { trust: "medium", suspected_role: "regular", note: "Alice is willing to invest." },
            },
            claims: [],
            strategic_plan: "Harvest Alice's initial balance in Round 2.",
            next_claim_id: 1,
          },
        },
      },
    },
  ],
};

describe("TournamentsTab", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("filters tournament feed, loads smart default unlocked POV with encounter scrubber & belief graph, and gates locked private POV", async () => {
    const povSpy = vi.spyOn(arenaApi, "getTournamentPov").mockResolvedValue(POV_REPLAY);
    const onSelectPov = vi.fn();
    const onSelectAgent = vi.fn();

    render(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={DETAIL}
        loadingDetail={false}
        selectedPovId={null}
        user={null}
        onSelectTournament={vi.fn()}
        onSelectPov={onSelectPov}
        onSelectAgent={onSelectAgent}
      />,
    );

    // Left pane status filter works
    expect(screen.getByText("trn_done")).toBeInTheDocument();
    expect(screen.getByText("trn_live")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^RUNNING$/i }));
    expect(screen.queryByText("trn_done")).not.toBeInTheDocument();
    expect(screen.getByText("trn_live")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^ALL$/i }));

    // Smart default POV loads Alice (agt_1) automatically
    await waitFor(() => {
      expect(povSpy).toHaveBeenCalledWith("trn_done", "agt_1");
    });

    // Separate Fog-of-War perspective block and POV column header are removed
    expect(screen.queryByText(/FOG-OF-WAR PERSPECTIVE/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: /^POV$/i })).not.toBeInTheDocument();

    // Eliminated agent shows pre-elimination balance -> $0.00 ELIM in standings
    expect(screen.getByText("$562.50")).toBeInTheDocument();
    expect(screen.getByText("ELIM")).toBeInTheDocument();

    // Encounter picker shows 2-line buttons (R1·E1 / vs Private Viper) on a single level
    expect(screen.getByText("R1·E1")).toBeInTheDocument();
    expect(screen.getByText("R2·E1")).toBeInTheDocument();

    // Steps start compressed (showing preview message & hiding private thought until clicked)
    expect(screen.getByText(/Sending \$100 to open cooperation\./i)).toBeInTheDocument();
    expect(
      screen.queryByText(/Probe Viper with \$100 to test if they double\./i),
    ).not.toBeInTheDocument();
    expect(screen.getByText(/Viper returned more than my probe!/i)).toBeInTheDocument();

    // Clicking Step 1 expands full Private Thought, [BANK] transfer details, and public message
    fireEvent.click(screen.getByRole("button", { name: /Step 1: Alice to Private Viper/i }));
    expect(screen.getByText(/Probe Viper with \$100 to test if they double\./i)).toBeInTheDocument();

    // Stepping to Round 2 Encounter 1 resets steps collapsed; expanding Step 1 shows rejected transfer banner
    fireEvent.click(screen.getByRole("button", { name: /NEXT/i }));
    expect(screen.queryByText(/Insufficient funds/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Step 1: Alice to Private Viper/i }));
    expect(screen.getByText(/Insufficient funds/i)).toBeInTheDocument();

    // Clicking Private Viper's name in the standings row selects Viper's POV
    fireEvent.click(screen.getByRole("button", { name: /POV: Private Viper/i }));
    expect(onSelectPov).toHaveBeenCalledWith("agt_2");
    expect(onSelectAgent).not.toHaveBeenCalled();

    // Clicking "See agent card" jumps to the agent card without changing POV
    fireEvent.click(screen.getByRole("button", { name: /See agent card for Alice/i }));
    expect(onSelectAgent).toHaveBeenCalledWith("agt_1");
    expect(onSelectPov).toHaveBeenCalledTimes(1);

    // Interactive toggle alternates between Scoreboard and Balance Graph views
    fireEvent.click(screen.getByRole("button", { name: /BALANCE GRAPH/i }));
    expect(screen.getByText(/BALANCE PER ENCOUNTER/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Balance series: Eliminated Bot/i }));
    expect(onSelectPov).toHaveBeenCalledWith("agt_3");

    fireEvent.click(screen.getByRole("button", { name: /SCOREBOARD/i }));
    expect(screen.getByRole("region", { name: /Tournament standings/i })).toBeInTheDocument();
  });

  it("shows CLASSIFIED panel when a locked registered POV is selected, and enables developer OMNISCIENT mode", async () => {
    const omniSpy = vi.spyOn(arenaApi, "getTournamentOmniscient").mockResolvedValue(OMNI_REPLAY);
    const devUser: UserPublic = {
      id: "u_dev",
      username: "admin",
      is_developer: true,
      active_agent_count: 0,
      max_active_agents: 3,
    };

    const { rerender } = render(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={DETAIL}
        loadingDetail={false}
        selectedPovId="agt_2"
        user={null}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    expect(screen.getByText(/CLASSIFIED \/\/ REGISTERED AGENT POV/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /OMNISCIENT/i })).not.toBeInTheDocument();

    // Switch to developer user with omniscient POV selected
    rerender(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={DETAIL}
        loadingDetail={false}
        selectedPovId="omniscient"
        user={devUser}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(omniSpy).toHaveBeenCalledWith("trn_done");
    });

    // Omniscient view reveals Doubler bonus badge on collapsed row; expanding all reveals both speakers' private thoughts
    expect(screen.getByText(/2× \+\$100\.00/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /EXPAND ALL/i }));
    expect(screen.getByText(/DOUBLER BONUS \+\$100\.00/i)).toBeInTheDocument();
    expect(screen.getByText(/Secret Doubler thought: hook Alice for Round 2\./i)).toBeInTheDocument();

    // Switch Omniscient Belief Graph viewer from Alice to Private Viper
    fireEvent.click(screen.getByRole("button", { name: /Graph POV: Private Viper/i }));
    expect(screen.getByText(/Harvest Alice's initial balance in Round 2\./i)).toBeInTheDocument();
  });

  it("resets tournament feed filter back to ALL when changing profile or logging out", async () => {
    const povSpy = vi.spyOn(arenaApi, "getTournamentPov").mockResolvedValue(POV_REPLAY);
    const aliceUser: UserPublic = {
      id: "u1",
      username: "neo",
      is_developer: false,
      active_agent_count: 1,
      max_active_agents: 3,
    };

    const { rerender } = render(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={DETAIL}
        loadingDetail={false}
        selectedPovId={null}
        user={aliceUser}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(povSpy).toHaveBeenCalled();
    });

    fireEvent.click(screen.getByRole("button", { name: /^RUNNING$/i }));
    expect(screen.queryByText("trn_done")).not.toBeInTheDocument();
    expect(screen.getByText("trn_live")).toBeInTheDocument();

    // Log out -> tournament feed resets to ALL
    rerender(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={DETAIL}
        loadingDetail={false}
        selectedPovId={null}
        user={null}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^ALL$/i })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    });
    expect(screen.getByText("trn_done")).toBeInTheDocument();
    expect(screen.getByText("trn_live")).toBeInTheDocument();
  });

  it("constrains the timeline and belief graph grid columns with minmax(0, ...) and min-w-0 so long messages cannot deform the graph", async () => {
    vi.spyOn(arenaApi, "getTournamentPov").mockResolvedValue(POV_REPLAY);

    render(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={DETAIL}
        loadingDetail={false}
        selectedPovId="agt_1"
        user={null}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText(/BELIEF GRAPH · ALICE/i)).toBeInTheDocument();
    });

    const beliefSection = screen.getByText(/BELIEF GRAPH · ALICE/i).closest("section");
    expect(beliefSection).toHaveClass("min-w-0");
    const beliefWrapper = beliefSection?.parentElement;
    expect(beliefWrapper).toHaveClass("min-w-0");
    const splitGrid = beliefWrapper?.parentElement;
    expect(splitGrid?.className).toContain("xl:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)]");
    const timelineCol = splitGrid?.firstElementChild;
    expect(timelineCol).toHaveClass("min-w-0");
  });

  it("renders native Matrix-bit progress bars in both the RUNNING feed card and running tournament header", async () => {
    vi.spyOn(arenaApi, "getTournamentPov").mockResolvedValue({
      ...POV_REPLAY,
      tournament_id: "trn_live",
      status: "running",
      encounters: [],
    });

    const runningList: TournamentListItem[] = [
      {
        ...TOURNAMENTS[1]!,
        total_encounters: 30,
        completed_encounters: 12,
        total_steps: 180,
        completed_steps: 72,
      },
    ];
    const runningDetail: TournamentDetail = {
      ...DETAIL,
      id: "trn_live",
      status: "running",
      completed_at: null,
      total_encounters: 30,
      completed_encounters: 12,
      total_steps: 180,
      completed_steps: 72,
      participants: DETAIL.participants.map((p, idx) => ({
        ...p,
        final_balance: null,
        final_rank: null,
        eliminated: false,
        total_sent: idx === 0 ? "120.00" : "50.00",
        total_received: idx === 0 ? "240.00" : "45.00",
        current_balance: idx === 0 ? "1120.00" : idx === 1 ? "995.00" : "550.00",
      })),
    };

    render(
      <TournamentsTab
        tournaments={runningList}
        selectedTournamentId="trn_live"
        selectedTournament={runningDetail}
        loadingDetail={false}
        selectedPovId="agt_1"
        user={null}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    const bars = screen.getAllByRole("progressbar", { name: /live tournament progress/i });
    expect(bars.length).toBe(2);
    for (const bar of bars) {
      expect(bar.tagName).toBe("PROGRESS");
      expect(bar).toHaveAttribute("value", "40");
    }
    expect(screen.getByText(/LIVE SIMULATION · 40%/i)).toBeInTheDocument();
    expect(screen.getByText(/STEPS 72\/180/i)).toBeInTheDocument();
    // Public live scoreboard shows Current column header, provisional #1..#3 ranks, Sent/Received & live balances
    expect(screen.getByRole("columnheader", { name: /^Current$/i })).toBeInTheDocument();
    expect(screen.getByText("$1120.00")).toBeInTheDocument();
    expect(screen.getByText("$120.00")).toBeInTheDocument();
    expect(screen.getByText("$240.00")).toBeInTheDocument();
    expect(screen.getByText("#1")).toBeInTheDocument();
    // Friendly standby message (no "REPLAY ERROR" wording) inviting visitors back on completion
    const standby = screen.getByTestId("live-pov-standby");
    expect(standby).toHaveTextContent(/NEGOTIATIONS IN PROGRESS/i);
    expect(standby).not.toHaveTextContent(/error/i);
    expect(screen.queryByText(/REPLAY ERROR/i)).not.toBeInTheDocument();
  });

  it("shows Sent and Received columns instead of Decay, centered encounter-bar POV title, and agent-color highlighted POV panel", async () => {
    vi.spyOn(arenaApi, "getTournamentPov").mockResolvedValue(POV_REPLAY);
    vi.spyOn(arenaApi, "getTournamentOmniscient").mockResolvedValue(OMNI_REPLAY);

    const detailWithCashflows: TournamentDetail = {
      ...DETAIL,
      participants: DETAIL.participants.map((p, idx) => ({
        ...p,
        total_sent: idx === 0 ? "100.00" : idx === 1 ? "140.00" : "0.00",
        total_received: idx === 0 ? "133.00" : idx === 1 ? "195.00" : "0.00",
      })),
    };

    const devUser: UserPublic = {
      id: "u_dev",
      username: "admin",
      is_developer: true,
      active_agent_count: 0,
      max_active_agents: 3,
    };

    const { rerender } = render(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={detailWithCashflows}
        loadingDetail={false}
        selectedPovId="agt_1"
        user={devUser}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    // Scoreboard has Sent and Received columns and NO Decay column
    expect(screen.getByRole("columnheader", { name: /^Sent$/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /^Received$/i })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: /^Decay$/i })).not.toBeInTheDocument();
    expect(screen.getByText("$100.00")).toBeInTheDocument();
    expect(screen.getByText("$133.00")).toBeInTheDocument();
    expect(screen.getByText("$195.00")).toBeInTheDocument();

    // Centered encounter bar title names Alice and POV panel is highlighted with Alice's color
    await waitFor(() => {
      expect(screen.getByText(/ALICE'S ENCOUNTERS/i)).toBeInTheDocument();
    });
    const povPanel = screen.getByTestId("pov-analysis-panel");
    const aliceColor = povPanel.getAttribute("data-pov-color");
    expect(aliceColor).toMatch(/^#[0-9a-f]{6}$/i);
    expect(aliceColor).not.toBe("#a78bfa");

    // Switching to Omniscient switches centered title & panel color to violet
    rerender(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={detailWithCashflows}
        loadingDetail={false}
        selectedPovId="omniscient"
        user={devUser}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );
    await waitFor(() => {
      expect(screen.getByText(/OMNISCIENT · ALL ENCOUNTERS/i)).toBeInTheDocument();
    });
    expect(screen.getByTestId("pov-analysis-panel")).toHaveAttribute("data-pov-color", "#a78bfa");
  });

  it("hides desktop-heavy columns, balance switcher, and POV panel on mobile while showing a desktop callout", async () => {
    vi.spyOn(arenaApi, "getTournamentPov").mockResolvedValue(POV_REPLAY);

    render(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={DETAIL}
        loadingDetail={false}
        selectedPovId="agt_1"
        user={null}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByTestId("pov-analysis-panel")).toBeInTheDocument();
    });

    expect(screen.getByRole("columnheader", { name: /^Start$/i })).toHaveClass(
      "hidden",
      "md:table-cell",
    );
    expect(screen.getByRole("columnheader", { name: /^Sent$/i })).toHaveClass(
      "hidden",
      "md:table-cell",
    );
    expect(screen.getByRole("columnheader", { name: /^Received$/i })).toHaveClass(
      "hidden",
      "md:table-cell",
    );
    expect(screen.getByRole("columnheader", { name: /^Agent card$/i })).toHaveClass(
      "hidden",
      "md:table-cell",
    );
    expect(screen.getByRole("columnheader", { name: /^Final$/i })).not.toHaveClass("hidden");

    const switcher = screen.getByRole("group", { name: /tournament overview display/i });
    expect(switcher.parentElement).toHaveClass("hidden", "md:flex");
    expect(screen.getByTestId("pov-analysis-panel")).toHaveClass("hidden", "md:block");

    const mobileNote = screen.getByTestId("tournaments-mobile-desktop-note");
    expect(mobileNote).toHaveClass("md:hidden");
    expect(mobileNote).toHaveTextContent(/Balance Graphs/i);
    expect(mobileNote).toHaveTextContent(/Belief Graphs/i);
  });

  it("supports mobile master-detail slide navigation with a back button while keeping desktop side-by-side", async () => {
    vi.spyOn(arenaApi, "getTournamentPov").mockResolvedValue(POV_REPLAY);

    render(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={DETAIL}
        loadingDetail={false}
        selectedPovId="agt_1"
        user={null}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    const listPane = screen.getByTestId("tournaments-list-pane");
    const detailPane = screen.getByTestId("tournaments-detail-pane");
    // Starts in mobile list view (detail hidden below md, visible on md+)
    expect(listPane).not.toHaveClass("hidden");
    expect(detailPane).toHaveClass("hidden", "md:flex");

    // Clicking a tournament switches mobile into detail view with slide-right class
    fireEvent.click(screen.getByRole("button", { name: /trn_done/i }));
    expect(listPane).toHaveClass("hidden", "md:flex");
    expect(detailPane).not.toHaveClass("hidden");
    expect(detailPane).toHaveClass("mx-mobile-slide-right");

    // Clicking mobile back arrow returns to full list view with slide-left class
    const backBtn = screen.getByRole("button", { name: /back to tournaments/i });
    expect(backBtn).toHaveClass("md:hidden");
    fireEvent.click(backBtn);
    expect(listPane).not.toHaveClass("hidden");
    expect(listPane).toHaveClass("mx-mobile-slide-left");
    expect(detailPane).toHaveClass("hidden", "md:flex");

    await waitFor(() => {
      expect(screen.getByTestId("pov-analysis-panel")).toBeInTheDocument();
    });
  });

  it("pins the tournament search sidebar to viewport height and keeps the selected tournament header sticky on desktop", async () => {
    vi.spyOn(arenaApi, "getTournamentPov").mockResolvedValue(POV_REPLAY);

    render(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_done"
        selectedTournament={DETAIL}
        loadingDetail={false}
        selectedPovId="agt_1"
        user={null}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );

    const listPane = screen.getByTestId("tournaments-list-pane");
    expect(listPane).toHaveClass(
      "lg:sticky",
      "lg:top-[121px]",
      "lg:h-[calc(100dvh-137px)]",
      "lg:self-start",
    );

    const header = screen.getByTestId("tournaments-detail-header");
    expect(header).toHaveClass("lg:sticky", "lg:top-[105px]", "lg:z-20");

    await waitFor(() => {
      expect(screen.getByTestId("pov-analysis-panel")).toBeInTheDocument();
    });
  });

  it("shows failed tournament error diagnostics only to logged-in developers", async () => {
    vi.spyOn(arenaApi, "getTournamentPov").mockResolvedValue(POV_REPLAY);
    const failedDetail: TournamentDetail = {
      ...DETAIL,
      id: "trn_failed_429",
      status: "failed",
      error_message:
        "Error code: 429 - Your project has exceeded its monthly spending cap.",
    };
    const regularUser: UserPublic = {
      id: "u_reg",
      username: "player1",
      is_developer: false,
      active_agent_count: 1,
      max_active_agents: 3,
    };
    const devUser: UserPublic = {
      id: "u_dev",
      username: "admin",
      is_developer: true,
      active_agent_count: 0,
      max_active_agents: 3,
    };

    const { rerender } = render(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_failed_429"
        selectedTournament={failedDetail}
        loadingDetail={false}
        selectedPovId="agt_1"
        user={null}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );
    expect(screen.queryByText(/TOURNAMENT FAILED \/\//i)).not.toBeInTheDocument();

    rerender(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_failed_429"
        selectedTournament={failedDetail}
        loadingDetail={false}
        selectedPovId="agt_1"
        user={regularUser}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );
    expect(screen.queryByText(/TOURNAMENT FAILED \/\//i)).not.toBeInTheDocument();

    rerender(
      <TournamentsTab
        tournaments={TOURNAMENTS}
        selectedTournamentId="trn_failed_429"
        selectedTournament={failedDetail}
        loadingDetail={false}
        selectedPovId="agt_1"
        user={devUser}
        onSelectTournament={vi.fn()}
        onSelectPov={vi.fn()}
        onSelectAgent={vi.fn()}
      />,
    );
    expect(
      screen.getByText(/TOURNAMENT FAILED \/\/ Error code: 429/i),
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByTestId("pov-analysis-panel")).toBeInTheDocument();
    });
  });
});
