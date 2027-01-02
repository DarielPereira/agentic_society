import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import indexHtml from "../index.html?raw";
import { App } from "../src/App";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const MOCK_INFO = {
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
    total_active: 6,
    system_active: 6,
    free_active: 0,
    registered_active: 0,
    completed_tournaments: 1,
  },
  scheduler: {
    enabled: true,
    paused: false,
    pause_reason: null,
    running_tournament_id: null,
    next_run_at: null,
    last_run_at: null,
    interval_minutes: 60,
    live_matches_today: 0,
    max_live_matches_per_day: 12,
  },
};

const MOCK_AGENT_SUMMARY = {
  id: "agent_1",
  name: "Alice",
  icon_id: "byte_viper",
  tier: "system",
  owner_username: null,
  status: "active",
  current_version_number: 1,
  created_at: "2026-12-11T00:00:00Z",
  updated_at: "2026-12-11T00:00:00Z",
  stats: {
    window_size: 10,
    matches_in_window: 1,
    all_time_matches: 1,
    rolling_avg_balance: "950.00",
    all_time_avg_balance: "950.00",
    rolling_win_rate: 1.0,
    rolling_survival_rate: 1.0,
    all_time_wins: 1,
  },
};

const MOCK_AGENT_DETAIL = {
  ...MOCK_AGENT_SUMMARY,
  prompt_visible: true,
  can_edit: false,
  can_toggle_status: false,
  strategy_prompt: "Alice ruthless predator strategy.",
  versions: [
    {
      id: "agent_1_v1",
      version_number: 1,
      strategy_prompt: "Alice ruthless predator strategy.",
      created_at: "2026-12-11T00:00:00Z",
      matches_played: 1,
      avg_balance: "950.00",
      win_rate: 1.0,
    },
  ],
  tournaments: [
    {
      tournament_id: "trn_demo_1",
      mode: "mock",
      completed_at: "2026-12-11T01:00:00Z",
      final_rank: 1,
      final_balance: "950.00",
      eliminated: false,
      role: "regular",
      version_number: 1,
    },
  ],
};

const MOCK_TOURNAMENT_LIST = [
  {
    id: "trn_demo_1",
    mode: "mock",
    status: "completed",
    seed: 42,
    started_at: "2026-12-11T00:55:00Z",
    completed_at: "2026-12-11T01:00:00Z",
    doubler_agent_id: null,
    winner_agent_id: "agent_1",
    winner_name: "Alice",
    winner_balance: "950.00",
    participants: [],
  },
];

const MOCK_TOURNAMENT_DETAIL = {
  id: "trn_demo_1",
  mode: "mock",
  status: "completed",
  seed: 42,
  started_at: "2026-12-11T00:55:00Z",
  completed_at: "2026-12-11T01:00:00Z",
  num_rounds: 2,
  interactions_per_encounter: 6,
  total_encounters: 30,
  completed_encounters: 30,
  doubler_agent_id: null,
  error_message: null,
  participants: [
    {
      seat_index: 0,
      agent_id: "agent_1",
      name: "Alice",
      icon_id: "byte_viper",
      tier: "system",
      owner_username: null,
      version_number: 1,
      initial_balance: "1000.00",
      final_balance: "950.00",
      final_rank: 1,
      eliminated: false,
      idle_decay_amount: "50.00",
      role: "regular",
      pov_accessible: true,
    },
  ],
};

const MOCK_TOURNAMENT_POV = {
  tournament_id: "trn_demo_1",
  status: "completed",
  agent_id: "agent_1",
  agent_name: "Alice",
  agent_icon_id: "byte_viper",
  agent_tier: "system",
  version_number: 1,
  role: "regular",
  initial_balance: "1000.00",
  final_balance: "950.00",
  final_rank: 1,
  eliminated: false,
  participants: MOCK_TOURNAMENT_DETAIL.participants,
  encounters: [
    {
      round_num: 1,
      encounter_num: 1,
      opener_agent_id: "agent_1",
      opener_name: "Alice",
      responder_agent_id: "agent_2",
      responder_name: "Bob",
      started_at: "2026-12-11T00:55:10Z",
      completed_at: "2026-12-11T00:56:00Z",
      steps: [
        {
          step: 1,
          speaker_agent_id: "agent_1",
          speaker_name: "Alice",
          counterparty_agent_id: "agent_2",
          counterparty_name: "Bob",
          private_thought: "Alice deep-link POV thought.",
          public_message: "Hello from Alice POV.",
          transfer_status: "none",
          transfer_amount: null,
          fee_amount: null,
          minted_bonus: null,
          credited_amount: null,
          rejection_reason: null,
          fallback_reason: null,
          created_at: "2026-12-11T00:55:20Z",
        },
      ],
      belief_snapshot: {
        round_num: 1,
        encounter_num: 1,
        agent_id: "agent_1",
        truncated: false,
        fallback_reason: null,
        created_at: "2026-12-11T00:56:00Z",
        belief_graph: {
          agent_id: "agent_1",
          verified: {},
          beliefs: {},
          claims: [],
          strategic_plan: "Alice Round 2 plan.",
          next_claim_id: 1,
        },
      },
    },
  ],
};

describe("App SPA integration", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/");
  });

  it("loads arena bootstrap data, jumps from Agent History into POV Replay + Belief Graph with URL sync", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === "/api/arena/info") return jsonResponse(MOCK_INFO);
        if (url === "/api/icons") {
          return jsonResponse([{ id: "byte_viper", label: "Byte Viper", category: "predator" }]);
        }
        if (url.startsWith("/api/leaderboard")) {
          return jsonResponse({
            scoring_mode: "mock",
            window_size: 10,
            min_matches: 1,
            entries: [
              {
                rank: 1,
                agent_id: "agent_1",
                name: "Alice",
                icon_id: "byte_viper",
                tier: "system",
                owner_username: null,
                status: "active",
                rolling_avg_balance: "950.00",
                all_time_avg_balance: "950.00",
                rolling_win_rate: 1.0,
                rolling_survival_rate: 1.0,
                matches_in_window: 1,
                all_time_matches: 1,
              },
            ],
          });
        }
        if (url === "/api/auth/me") return jsonResponse({ user: null });
        if (url === "/api/agents") return jsonResponse([MOCK_AGENT_SUMMARY]);
        if (url === "/api/agents/agent_1") return jsonResponse(MOCK_AGENT_DETAIL);
        if (url.startsWith("/api/tournaments?")) return jsonResponse(MOCK_TOURNAMENT_LIST);
        if (url === "/api/tournaments/trn_demo_1") return jsonResponse(MOCK_TOURNAMENT_DETAIL);
        if (url === "/api/tournaments/trn_demo_1/pov/agent_1") {
          return jsonResponse(MOCK_TOURNAMENT_POV);
        }
        return jsonResponse({ detail: `Unhandled ${url}` }, 404);
      }),
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Alice ruthless predator strategy.")).toBeInTheDocument();
    });

    expect(screen.getByRole("tab", { name: /AGENTS POOL/i })).toBeInTheDocument();

    // Clicking tournament history row jumps cleanly to TOURNAMENTS tab, syncs URL, and renders Alice's POV replay + belief graph
    fireEvent.click(screen.getByRole("button", { name: "trn_demo_1" }));

    await waitFor(() => {
      expect(screen.getByText(/Hello from Alice POV\./i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Step 1: Alice to Bob/i }));
    expect(screen.getByText(/Alice deep-link POV thought\./i)).toBeInTheDocument();
    expect(screen.getByText(/Alice Round 2 plan\./i)).toBeInTheDocument();
    expect(window.location.search).toContain("tab=tournaments");
    expect(window.location.search).toContain("match=trn_demo_1");
    expect(window.location.search).toContain("pov=agent_1");
  });

  it("shows a retry banner cleanly when the backend API is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Network error")));

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /RETRY/i })).toBeInTheDocument();
  });

  it("renders a compact beta and privacy disclosure footer", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Network error")));

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    const footer = screen.getByRole("contentinfo");
    expect(footer).toHaveTextContent(/public beta/i);
    expect(footer).toHaveTextContent(/no email/i);
    expect(footer).toHaveTextContent(/unregistered agents are public/i);
    expect(footer).toHaveTextContent(/registered.*private/i);
    expect(footer).toHaveTextContent(/llm/i);
    expect(footer).toHaveClass("hidden", "md:block");

    const tablist = screen.getByRole("tablist", { name: /arena workspace/i });
    expect(tablist).toHaveClass("sticky", "top-[53px]");
    expect(tablist).not.toHaveClass("md:static");
    const workspace = screen.getByRole("main");
    expect(workspace).toHaveClass(
      "min-h-[calc(100dvh-53px)]",
      "md:min-h-0",
      "scroll-mt-[53px]",
    );
    expect(workspace).not.toHaveClass("snap-start");
  });

  it("declares concise Trust Me tab title and hero mascot SVG/ICO favicons in index.html", () => {
    expect(indexHtml).toContain("<title>Trust Me</title>");
    expect(indexHtml).toContain('name="author" content="Dariel Pereira"');
    expect(indexHtml).toContain('name="description"');
    expect(indexHtml).toContain('property="og:type" content="website"');
    expect(indexHtml).toContain('property="og:url" content="https://trust-me.fly.dev/"');
    expect(indexHtml).toContain('property="og:site_name" content="Trust Me"');
    expect(indexHtml).toContain('property="og:title"');
    expect(indexHtml).toContain('property="og:description"');
    expect(indexHtml).toContain('property="og:image" content="https://trust-me.fly.dev/og-card.png"');
    expect(indexHtml).toContain(
      'property="og:image:secure_url" content="https://trust-me.fly.dev/og-card.png"',
    );
    expect(indexHtml).toContain('property="og:image:type" content="image/png"');
    expect(indexHtml).toContain('property="og:image:width" content="1200"');
    expect(indexHtml).toContain('property="og:image:height" content="630"');
    expect(indexHtml).toContain('name="twitter:card" content="summary_large_image"');
    expect(indexHtml).toContain('name="twitter:image" content="https://trust-me.fly.dev/og-card.png"');
    expect(indexHtml).toContain('rel="icon" type="image/svg+xml" href="/favicon.svg"');
    expect(indexHtml).toContain('rel="icon" href="/favicon.ico"');
    expect(indexHtml).toContain('name="theme-color" content="#050807"');
  });

  it("renders decorative aria-hidden wide-screen side gutters flanking the arena workspace", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Network error")));
    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
    const leftGutter = screen.getByTestId("mx-gutter-left");
    const rightGutter = screen.getByTestId("mx-gutter-right");
    expect(leftGutter).toHaveAttribute("aria-hidden", "true");
    expect(rightGutter).toHaveAttribute("aria-hidden", "true");
    expect(leftGutter).toHaveClass("mx-gutter", "mx-gutter-left");
    expect(rightGutter).toHaveClass("mx-gutter", "mx-gutter-right");
  });

  it("shifts smoothly to the bottom AGENTS POOL block showing the clicked leaderboard agent and honors reduced motion", async () => {
    const scrollIntoViewMock = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoViewMock;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === "/api/arena/info") return jsonResponse(MOCK_INFO);
        if (url === "/api/icons") {
          return jsonResponse([{ id: "byte_viper", label: "Byte Viper", category: "predator" }]);
        }
        if (url.startsWith("/api/leaderboard")) {
          return jsonResponse({
            scoring_mode: "mock",
            window_size: 10,
            min_matches: 1,
            entries: [
              {
                rank: 1,
                agent_id: "agent_1",
                name: "Alice",
                icon_id: "byte_viper",
                tier: "system",
                owner_username: null,
                status: "active",
                rolling_avg_balance: "950.00",
                all_time_avg_balance: "950.00",
                rolling_win_rate: 1.0,
                rolling_survival_rate: 1.0,
                matches_in_window: 1,
                all_time_matches: 1,
              },
            ],
          });
        }
        if (url === "/api/auth/me") return jsonResponse({ user: null });
        if (url === "/api/agents") return jsonResponse([MOCK_AGENT_SUMMARY]);
        if (url === "/api/agents/agent_1") return jsonResponse(MOCK_AGENT_DETAIL);
        if (url.startsWith("/api/tournaments?")) return jsonResponse(MOCK_TOURNAMENT_LIST);
        if (url === "/api/tournaments/trn_demo_1") return jsonResponse(MOCK_TOURNAMENT_DETAIL);
        if (url === "/api/tournaments/trn_demo_1/pov/agent_1") {
          return jsonResponse(MOCK_TOURNAMENT_POV);
        }
        return jsonResponse({ detail: `Unhandled ${url}` }, 404);
      }),
    );

    window.history.replaceState(null, "", "/?tab=tournaments");
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: /TOURNAMENTS/i })).toHaveAttribute(
        "aria-selected",
        "true",
      );
    });

    // Click Alice in the Top-15 Leaderboard
    const leaderboardTable = screen.getByRole("table", { name: /Top 15/i });
    const aliceBtn = leaderboardTable.querySelector("button");
    expect(aliceBtn).not.toBeNull();
    fireEvent.click(aliceBtn!);

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: /AGENTS POOL/i })).toHaveAttribute(
        "aria-selected",
        "true",
      );
    });
    expect(window.location.search).toContain("tab=agents");
    expect(window.location.search).toContain("agent=agent_1");
    expect(scrollIntoViewMock).toHaveBeenCalledWith({
      behavior: "smooth",
      block: "start",
    });

    // Verify prefers-reduced-motion switches scroll behavior to "auto"
    scrollIntoViewMock.mockClear();
    vi.stubGlobal(
      "matchMedia",
      vi.fn().mockImplementation((query: string) => ({
        matches: query === "(prefers-reduced-motion: reduce)",
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    );
    fireEvent.click(aliceBtn!);
    expect(scrollIntoViewMock).toHaveBeenCalledWith({
      behavior: "auto",
      block: "start",
    });
  });

  it("auto-refreshes leaderboard, tournaments, and the active tournament card when a running tournament finishes during polling", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    window.history.replaceState(null, "", "/?tab=tournaments&match=trn_live_1");
    let infoCalls = 0;
    let leaderboardCalls = 0;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        const isCompleted = infoCalls >= 2;
        if (url === "/api/arena/info") {
          infoCalls += 1;
          // Call 1 (initial): running; Call 2 (poll): finished (null)
          return jsonResponse({
            ...MOCK_INFO,
            scheduler: {
              ...MOCK_INFO.scheduler,
              running_tournament_id: infoCalls === 1 ? "trn_live_1" : null,
              running_progress:
                infoCalls === 1
                  ? {
                      completed_steps: 90,
                      total_steps: 180,
                      completed_encounters: 15,
                      total_encounters: 30,
                      started_at: "2026-12-30T00:00:00Z",
                    }
                  : null,
            },
          });
        }
        if (url === "/api/icons") {
          return jsonResponse([{ id: "byte_viper", label: "Byte Viper", category: "predator" }]);
        }
        if (url.startsWith("/api/leaderboard")) {
          leaderboardCalls += 1;
          return jsonResponse({
            scoring_mode: "mock",
            window_size: 10,
            min_matches: 1,
            entries: [],
          });
        }
        if (url === "/api/auth/me") return jsonResponse({ user: null });
        if (url === "/api/agents") return jsonResponse([MOCK_AGENT_SUMMARY]);
        if (url === "/api/agents/agent_1") return jsonResponse(MOCK_AGENT_DETAIL);
        if (url.startsWith("/api/tournaments?")) {
          return jsonResponse([
            {
              ...MOCK_TOURNAMENT_LIST[0]!,
              id: "trn_live_1",
              status: isCompleted ? "completed" : "running",
              completed_at: isCompleted ? "2026-12-30T00:10:00Z" : null,
            },
          ]);
        }
        if (url === "/api/tournaments/trn_live_1") {
          return jsonResponse({
            ...MOCK_TOURNAMENT_DETAIL,
            id: "trn_live_1",
            status: isCompleted ? "completed" : "running",
            completed_at: isCompleted ? "2026-12-30T00:10:00Z" : null,
          });
        }
        if (url === "/api/tournaments/trn_live_1/pov/agent_1") {
          return jsonResponse({
            ...MOCK_TOURNAMENT_POV,
            tournament_id: "trn_live_1",
          });
        }
        return jsonResponse({ detail: `Unhandled ${url}` }, 404);
      }),
    );

    try {
      render(<App />);

      await waitFor(() => {
        expect(screen.getByTestId("live-pov-standby")).toBeInTheDocument();
      });
      expect(leaderboardCalls).toBe(1);

      // Advance 10s live poll -> info returns running_tournament_id=null -> refreshes detail & unlocks POV replay
      await act(async () => {
        await vi.advanceTimersByTimeAsync(10_500);
      });

      await waitFor(() => {
        expect(leaderboardCalls).toBeGreaterThanOrEqual(2);
        expect(screen.getByText(/Hello from Alice POV\./i)).toBeInTheDocument();
      });
      expect(screen.queryByTestId("live-pov-standby")).not.toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent(/Live tournament completed/i);
    } finally {
      vi.useRealTimers();
    }
  });

  it("shifts focus to the workspace block when clicking TOURNAMENTS or AGENTS POOL tabs", async () => {
    const scrollIntoViewMock = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoViewMock;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === "/api/arena/info") return jsonResponse(MOCK_INFO);
        if (url === "/api/icons") {
          return jsonResponse([{ id: "byte_viper", label: "Byte Viper", category: "predator" }]);
        }
        if (url.startsWith("/api/leaderboard")) {
          return jsonResponse({
            scoring_mode: "mock",
            window_size: 10,
            min_matches: 1,
            entries: [],
          });
        }
        if (url === "/api/auth/me") return jsonResponse({ user: null });
        if (url === "/api/agents") return jsonResponse([MOCK_AGENT_SUMMARY]);
        if (url === "/api/agents/agent_1") return jsonResponse(MOCK_AGENT_DETAIL);
        if (url.startsWith("/api/tournaments?")) return jsonResponse(MOCK_TOURNAMENT_LIST);
        if (url === "/api/tournaments/trn_demo_1") return jsonResponse(MOCK_TOURNAMENT_DETAIL);
        if (url === "/api/tournaments/trn_demo_1/pov/agent_1") {
          return jsonResponse(MOCK_TOURNAMENT_POV);
        }
        return jsonResponse({ detail: `Unhandled ${url}` }, 404);
      }),
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Alice ruthless predator strategy.")).toBeInTheDocument();
    });

    scrollIntoViewMock.mockClear();

    fireEvent.click(screen.getByRole("tab", { name: /TOURNAMENTS/i }));
    expect(scrollIntoViewMock).toHaveBeenCalledTimes(1);
    expect(scrollIntoViewMock).toHaveBeenLastCalledWith({
      behavior: "smooth",
      block: "start",
    });

    fireEvent.click(screen.getByRole("tab", { name: /AGENTS POOL/i }));
    expect(scrollIntoViewMock).toHaveBeenCalledTimes(2);
  });
});
