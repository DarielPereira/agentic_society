import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AgentDetail, AgentSummary, UserPublic } from "../src/api/types";
import { AgentsTab } from "../src/components/AgentsTab";

const SUMMARY_FREE: AgentSummary = {
  id: "agt_free_1",
  name: "Open Bot",
  icon_id: "pulse_bot",
  tier: "free",
  owner_username: null,
  status: "active",
  current_version_number: 1,
  created_at: "2026-12-11T00:00:00Z",
  updated_at: "2026-12-11T00:00:00Z",
  stats: {
    window_size: 10,
    matches_in_window: 2,
    all_time_matches: 2,
    rolling_avg_balance: "750.00",
    all_time_avg_balance: "750.00",
    rolling_win_rate: 0.5,
    rolling_survival_rate: 1.0,
    all_time_wins: 1,
  },
};

const SUMMARY_REG: AgentSummary = {
  id: "agt_reg_1",
  name: "Cipher Blade",
  icon_id: "byte_viper",
  tier: "registered",
  owner_username: "neo",
  status: "active",
  current_version_number: 2,
  created_at: "2026-12-11T00:00:00Z",
  updated_at: "2026-12-11T01:00:00Z",
  stats: {
    window_size: 10,
    matches_in_window: 3,
    all_time_matches: 3,
    rolling_avg_balance: "920.00",
    all_time_avg_balance: "850.00",
    rolling_win_rate: 0.6667,
    rolling_survival_rate: 1.0,
    all_time_wins: 2,
  },
};

const DETAIL_LOCKED: AgentDetail = {
  ...SUMMARY_REG,
  prompt_visible: false,
  can_edit: false,
  can_toggle_status: false,
  strategy_prompt: null,
  versions: [],
  tournaments: [
    {
      tournament_id: "trn_001",
      mode: "mock",
      completed_at: "2026-12-11T02:00:00Z",
      final_rank: 1,
      final_balance: "1100.00",
      eliminated: false,
      role: "regular",
      version_number: 2,
    },
  ],
};

const DETAIL_OWNER: AgentDetail = {
  ...SUMMARY_REG,
  prompt_visible: true,
  can_edit: true,
  can_toggle_status: true,
  strategy_prompt: "Current secret v2 strategy.",
  versions: [
    {
      id: "agt_reg_1_v1",
      version_number: 1,
      strategy_prompt: "Initial v1 strategy.",
      created_at: "2026-12-11T00:00:00Z",
      matches_played: 1,
      avg_balance: "710.00",
      win_rate: 0.0,
    },
    {
      id: "agt_reg_1_v2",
      version_number: 2,
      strategy_prompt: "Current secret v2 strategy.",
      created_at: "2026-12-11T01:00:00Z",
      matches_played: 2,
      avg_balance: "920.00",
      win_rate: 1.0,
    },
  ],
  tournaments: DETAIL_LOCKED.tournaments,
};

describe("AgentsTab", () => {
  it("renders classified state for unauthorized registered agent and jumps on history click", () => {
    const onOpenMatch = vi.fn();
    render(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={DETAIL_LOCKED}
        loadingDetail={false}
        user={null}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={onOpenMatch}
      />,
    );

    expect(screen.getByText(/CLASSIFIED/i)).toBeInTheDocument();
    expect(screen.queryByText("Current secret v2 strategy.")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /trn_001/i }));
    expect(onOpenMatch).toHaveBeenCalledWith("trn_001", "agt_reg_1");
  });

  it("lets owner edit prompt into new immutable version, inspect version history, and retire", async () => {
    const onSaveVersion = vi.fn().mockResolvedValue(undefined);
    const onToggleStatus = vi.fn().mockResolvedValue(undefined);
    const owner: UserPublic = {
      id: "u1",
      username: "neo",
      is_developer: false,
      active_agent_count: 1,
      max_active_agents: 3,
    };

    render(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={DETAIL_OWNER}
        loadingDetail={false}
        user={owner}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={onSaveVersion}
        onToggleStatus={onToggleStatus}
        onOpenTournament={vi.fn()}
      />,
    );

    expect(screen.getByText("Current secret v2 strategy.")).toBeInTheDocument();
    expect(screen.getByText(/VERSION HISTORY \(2\)/i)).toBeInTheDocument();
    expect(screen.getByText("$710.00")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /EDIT PROMPT/i }));
    fireEvent.change(screen.getByLabelText(/new strategy prompt/i), {
      target: { value: "Upgraded v3 coalition strategy." },
    });
    fireEvent.click(screen.getByRole("button", { name: /SAVE AS v3/i }));

    await waitFor(() => {
      expect(onSaveVersion).toHaveBeenCalledWith("agt_reg_1", "Upgraded v3 coalition strategy.");
    });

    fireEvent.click(screen.getByRole("button", { name: /RETIRE AGENT/i }));
    await waitFor(() => {
      expect(onToggleStatus).toHaveBeenCalledWith("agt_reg_1", "retired");
    });
  });

  it("filters the left scrollable directory by tier and search query", () => {
    render(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_free_1"
        selectedDetail={null}
        loadingDetail={false}
        user={null}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /^UNREG$/i }));
    expect(screen.getByText("Open Bot")).toBeInTheDocument();
    expect(screen.queryByText("Cipher Blade")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^ALL$/i }));
    fireEvent.change(screen.getByPlaceholderText(/search agents/i), {
      target: { value: "cipher" },
    });
    expect(screen.getByText("Cipher Blade")).toBeInTheDocument();
    expect(screen.queryByText("Open Bot")).not.toBeInTheDocument();
  });

  it("resets tier, status, and search filters back to ALL when logging out or switching profiles", () => {
    const owner: UserPublic = {
      id: "u1",
      username: "neo",
      is_developer: false,
      active_agent_count: 1,
      max_active_agents: 3,
    };
    const otherUser: UserPublic = {
      id: "u2",
      username: "trinity",
      is_developer: false,
      active_agent_count: 0,
      max_active_agents: 3,
    };

    const { rerender } = render(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={null}
        loadingDetail={false}
        user={owner}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={vi.fn()}
      />,
    );

    // Filter to MINE + ACTIVE ONLY + search query
    fireEvent.click(screen.getByRole("button", { name: /^MINE$/i }));
    fireEvent.click(screen.getByRole("button", { name: /ALL STATUS/i }));
    fireEvent.change(screen.getByPlaceholderText(/search agents/i), {
      target: { value: "cipher" },
    });
    expect(screen.getByText("Cipher Blade")).toBeInTheDocument();
    expect(screen.queryByText("Open Bot")).not.toBeInTheDocument();

    // Log out -> filters must reset to Show All
    rerender(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={null}
        loadingDetail={false}
        user={null}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: /^ALL$/i })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /ALL STATUS/i })).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/search agents/i)).toHaveValue("");
    expect(screen.getByText("Open Bot")).toBeInTheDocument();
    expect(screen.getByText("Cipher Blade")).toBeInTheDocument();

    // Filter while anonymous, then log in as another profile -> resets to Show All
    fireEvent.click(screen.getByRole("button", { name: /^UNREG$/i }));
    expect(screen.queryByText("Cipher Blade")).not.toBeInTheDocument();

    rerender(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={null}
        loadingDetail={false}
        user={otherUser}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: /^ALL$/i })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Open Bot")).toBeInTheDocument();
    expect(screen.getByText("Cipher Blade")).toBeInTheDocument();
  });

  it("shows inline-confirmed DELETE AGENT only to developers on non-system agents", async () => {
    const onDeleteAgent = vi.fn().mockResolvedValue(undefined);
    const nonDev: UserPublic = {
      id: "u1",
      username: "neo",
      is_developer: false,
      active_agent_count: 1,
      max_active_agents: 3,
    };
    const dev: UserPublic = {
      id: "u_dev",
      username: "arena_dev",
      is_developer: true,
      active_agent_count: 0,
      max_active_agents: 3,
    };
    const systemDetail: AgentDetail = {
      ...DETAIL_OWNER,
      id: "agent_1",
      name: "Alice",
      tier: "system",
      owner_username: null,
      can_edit: false,
      can_toggle_status: true,
    };

    // Non-dev owner never sees DELETE AGENT
    const { rerender } = render(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={DETAIL_OWNER}
        loadingDetail={false}
        user={nonDev}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onDeleteAgent={onDeleteAgent}
        onOpenTournament={vi.fn()}
      />,
    );
    expect(screen.queryByRole("button", { name: /DELETE AGENT/i })).not.toBeInTheDocument();

    // Developer viewing system house agent never sees DELETE AGENT
    rerender(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agent_1"
        selectedDetail={systemDetail}
        loadingDetail={false}
        user={dev}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onDeleteAgent={onDeleteAgent}
        onOpenTournament={vi.fn()}
      />,
    );
    expect(screen.queryByRole("button", { name: /DELETE AGENT/i })).not.toBeInTheDocument();

    // Developer viewing non-system agent sees DELETE AGENT + inline 2-step confirmation
    rerender(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={DETAIL_OWNER}
        loadingDetail={false}
        user={dev}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onDeleteAgent={onDeleteAgent}
        onOpenTournament={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /^DELETE AGENT$/i }));
    expect(onDeleteAgent).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: /CONFIRM DELETE/i })).toBeInTheDocument();

    // Cancel closes confirmation cleanly
    fireEvent.click(screen.getByRole("button", { name: /^CANCEL$/i }));
    expect(screen.queryByRole("button", { name: /CONFIRM DELETE/i })).not.toBeInTheDocument();

    // Confirm invokes callback
    fireEvent.click(screen.getByRole("button", { name: /^DELETE AGENT$/i }));
    fireEvent.click(screen.getByRole("button", { name: /CONFIRM DELETE/i }));
    await waitFor(() => {
      expect(onDeleteAgent).toHaveBeenCalledWith("agt_reg_1");
    });
  });

  it("hides dense version and tournament history tables on mobile and displays a desktop callout", () => {
    render(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={DETAIL_OWNER}
        loadingDetail={false}
        user={{
          id: "u1",
          username: "neo",
          is_developer: false,
          active_agent_count: 1,
          max_active_agents: 3,
        }}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={vi.fn()}
      />,
    );

    const versionSection = screen.getByText(/VERSION HISTORY \(2\)/i).closest("div");
    expect(versionSection).toHaveClass("hidden", "md:block");

    const historySection = screen.getByText(/TOURNAMENT HISTORY \(1\)/i).parentElement?.parentElement;
    expect(historySection).toHaveClass("hidden", "md:block");

    const mobileNote = screen.getByTestId("agents-mobile-desktop-note");
    expect(mobileNote).toHaveClass("md:hidden");
    expect(mobileNote).toHaveTextContent(/desktop/i);
  });

  it("supports mobile master-detail slide navigation, back arrow, and refined mobile card typography", () => {
    render(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={DETAIL_OWNER}
        loadingDetail={false}
        user={null}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={vi.fn()}
      />,
    );

    const listPane = screen.getByTestId("agents-list-pane");
    const detailPane = screen.getByTestId("agents-detail-pane");
    expect(listPane).not.toHaveClass("hidden");
    expect(detailPane).toHaveClass("hidden", "md:flex");

    // Clicking an agent switches mobile to detail view
    fireEvent.click(screen.getByRole("button", { name: /Cipher Blade/i }));
    expect(listPane).toHaveClass("hidden", "md:flex");
    expect(detailPane).not.toHaveClass("hidden");
    expect(detailPane).toHaveClass("mx-mobile-slide-right");

    // Title uses refined mobile size (text-base sm:text-2xl)
    const cardHeading = screen.getByRole("heading", { level: 3, name: /Cipher Blade/i });
    expect(cardHeading).toHaveClass("text-base", "sm:text-2xl");

    // Clicking back arrow returns to full agent list
    const backBtn = screen.getByRole("button", { name: /back to agents/i });
    expect(backBtn).toHaveClass("md:hidden");
    fireEvent.click(backBtn);
    expect(listPane).not.toHaveClass("hidden");
    expect(listPane).toHaveClass("mx-mobile-slide-left");
    expect(detailPane).toHaveClass("hidden", "md:flex");
  });

  it("pins the agent search sidebar to viewport height and keeps the selected agent header sticky on desktop", () => {
    render(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={DETAIL_OWNER}
        loadingDetail={false}
        user={null}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={vi.fn()}
      />,
    );

    const listPane = screen.getByTestId("agents-list-pane");
    expect(listPane).toHaveClass(
      "lg:sticky",
      "lg:top-[121px]",
      "lg:h-[calc(100dvh-137px)]",
      "lg:self-start",
    );

    const header = screen.getByTestId("agents-detail-header");
    expect(header).toHaveClass("lg:sticky", "lg:top-[105px]", "lg:z-20");
  });

  it("displays Global Rank badge (or UNRANKED) in the selected Agent Card and TP in directory cards", () => {
    const rankedDetail: AgentDetail = {
      ...DETAIL_OWNER,
      global_rank: 18,
      total_ranked_agents: 24,
    };
    const unrankedDetail: AgentDetail = {
      ...DETAIL_OWNER,
      global_rank: null,
      total_ranked_agents: 24,
    };

    const { rerender } = render(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={rankedDetail}
        loadingDetail={false}
        user={null}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={vi.fn()}
      />,
    );

    expect(screen.getByText(/RANK #18 \/ 24/i)).toBeInTheDocument();
    expect(screen.getByText(/v2 · 3 TP/i)).toBeInTheDocument();

    rerender(
      <AgentsTab
        agents={[SUMMARY_FREE, SUMMARY_REG]}
        selectedAgentId="agt_reg_1"
        selectedDetail={unrankedDetail}
        loadingDetail={false}
        user={null}
        maxPromptChars={2000}
        onSelectAgent={vi.fn()}
        onSaveVersion={vi.fn()}
        onToggleStatus={vi.fn()}
        onOpenTournament={vi.fn()}
      />,
    );

    expect(screen.getByText(/^UNRANKED$/i)).toBeInTheDocument();
  });
});
