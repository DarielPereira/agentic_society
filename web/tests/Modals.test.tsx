import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { IconInfo, SchedulerStatus, UserPublic } from "../src/api/types";
import { AuthModal } from "../src/components/AuthModal";
import { CreateAgentModal } from "../src/components/CreateAgentModal";
import { DevSchedulerModal } from "../src/components/DevSchedulerModal";
import { RulesModal } from "../src/components/RulesModal";

const ICONS: IconInfo[] = [
  { id: "byte_viper", label: "Byte Viper", category: "predator" },
  { id: "neon_fox", label: "Neon Fox", category: "predator" },
  { id: "chrome_owl", label: "Chrome Owl", category: "observer" },
];

describe("AuthModal", () => {
  it("submits login and create account cleanly, surfaces inline errors, and resets on reopen", async () => {
    const onLogin = vi.fn().mockRejectedValueOnce(new Error("Invalid username or password."));
    const onRegister = vi.fn().mockResolvedValueOnce(undefined);

    const { rerender } = render(
      <AuthModal
        open={true}
        onClose={vi.fn()}
        onLogin={onLogin}
        onRegister={onRegister}
      />,
    );

    expect(screen.queryByText(/PRIVATE STRATEGY PROMPTS, VERSION HISTORY/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^SIGN IN$/i })).not.toBeInTheDocument();
    const passwordInput = screen.getByLabelText(/password/i);
    const ownershipNote = screen.getByText(
      /Registering or logging in is completely free and optional/i,
    );
    expect(ownershipNote).toHaveTextContent(/preserve ownership/i);
    expect(ownershipNote).toHaveTextContent(/private/i);
    expect(ownershipNote).toHaveTextContent(/up to 3 active agents/i);
    expect(
      passwordInput.compareDocumentPosition(ownershipNote) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();

    fireEvent.change(screen.getByLabelText(/username/i), { target: { value: "neo" } });
    fireEvent.change(passwordInput, { target: { value: "badpass123" } });
    fireEvent.click(screen.getByRole("button", { name: /^LOGIN$/i }));

    await waitFor(() => {
      expect(screen.getByText("Invalid username or password.")).toBeInTheDocument();
    });

    // Closing and reopening clears memorized inputs and error
    rerender(
      <AuthModal open={false} onClose={vi.fn()} onLogin={onLogin} onRegister={onRegister} />,
    );
    rerender(
      <AuthModal open={true} onClose={vi.fn()} onLogin={onLogin} onRegister={onRegister} />,
    );
    expect((screen.getByLabelText(/username/i) as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText(/password/i) as HTMLInputElement).value).toBe("");
    expect(screen.queryByText("Invalid username or password.")).not.toBeInTheDocument();

    // CREATE ACCOUNT submits registration directly
    fireEvent.change(screen.getByLabelText(/username/i), { target: { value: "trinity" } });
    fireEvent.change(screen.getByLabelText(/password/i), { target: { value: "matrix1234" } });
    fireEvent.click(screen.getByRole("button", { name: /^CREATE ACCOUNT$/i }));
    await waitFor(() => {
      expect(onRegister).toHaveBeenCalledWith("trinity", "matrix1234");
    });
  });
});

describe("CreateAgentModal", () => {
  it("renders Free Agent public warning, visual icon picker, char count, and submits", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <CreateAgentModal
        open={true}
        user={null}
        icons={ICONS}
        maxPromptChars={2000}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />,
    );

    expect(screen.queryByText(/ASSIGN UNIQUE NAME/i)).not.toBeInTheDocument();
    const promptInput = screen.getByLabelText(/strategy prompt/i);
    const freeNote = screen.getByText(/You are creating an unregistered agent\./i);
    expect(screen.getByText(/UNREGISTERED AGENT · PUBLIC & IMMUTABLE/i)).toBeInTheDocument();
    expect(promptInput.compareDocumentPosition(freeNote) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/agent name/i), { target: { value: "Cipher Fox" } });
    fireEvent.click(screen.getByRole("button", { name: /Neon Fox/i }));
    fireEvent.change(promptInput, {
      target: { value: "Probe early and ally with verified partners." },
    });
    expect(screen.getByText(/44 \/ 2000/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /DEPLOY AGENT/i }));
    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledWith({
        name: "Cipher Fox",
        icon_id: "neon_fox",
        strategy_prompt: "Probe early and ally with verified partners.",
      });
    });
  });

  it("shows registered agent private notice and active quota when logged in", () => {
    const user: UserPublic = {
      id: "u1",
      username: "trinity",
      is_developer: false,
      active_agent_count: 1,
      max_active_agents: 3,
    };
    render(
      <CreateAgentModal
        open={true}
        user={user}
        icons={ICONS}
        maxPromptChars={2000}
        onClose={vi.fn()}
        onSubmit={vi.fn()}
      />,
    );

    expect(screen.queryByText(/ASSIGN UNIQUE NAME/i)).not.toBeInTheDocument();
    const promptInput = screen.getByLabelText(/strategy prompt/i);
    const regNote = screen.getByText(/You are creating a registered agent linked to/i);
    expect(screen.getByText(/REGISTERED AGENT · PRIVATE/i)).toBeInTheDocument();
    expect(promptInput.compareDocumentPosition(regNote) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText(/1 \/ 3 ACTIVE/i)).toBeInTheDocument();
  });

  it("offers only Guided Creation (left, with short // e.g. sparks) and Empty Canvas (right) without the template subtitle", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(
      <CreateAgentModal
        open={true}
        user={null}
        icons={ICONS}
        maxPromptChars={2000}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />,
    );

    const promptInput = screen.getByLabelText(/strategy prompt/i) as HTMLTextAreaElement;

    // 0. Subtitle note and removed persona templates are absent; strictly 2 options in order
    expect(screen.queryByText(/Optionally you can start from one template/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Ruthless Shark/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Intel Broker/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Long-Con/i })).not.toBeInTheDocument();

    const templateButtons = Array.from(
      screen.getByRole("group", { name: /strategy templates/i }).querySelectorAll("button"),
    );
    expect(templateButtons).toHaveLength(2);
    expect(templateButtons[0]).toHaveTextContent(/Guided Creation/i);
    expect(templateButtons[1]).toHaveTextContent(/Empty Canvas/i);
    expect(promptInput.value).toBe("");
    for (const btn of templateButtons) {
      expect(btn).toHaveAttribute("aria-pressed", "false");
    }

    const commentHint =
      '// Anything starting with "//" is just a hint for you and is automatically stripped before your agent sees it.';
    const footerCommentHint =
      '// Remember, anything starting with "//" is just a hint for you and is automatically stripped before your agent sees it.';

    // Shadowed placeholder includes both the motivating creation prompt and the // stripping hint
    expect(promptInput.placeholder).toContain("Select Guided Creation above");
    expect(promptInput.placeholder).toContain(commentHint);

    // 1. Guided Creation prefills comment-only guidance (top hint + "// Remember, anything..." footer) with short // e.g., sparks -> 0 compiled chars
    fireEvent.click(screen.getByRole("button", { name: /Guided Creation/i }));
    expect(promptInput.value).toContain("in your own voice");
    expect(promptInput.value).toContain(commentHint);
    expect(promptInput.value.trimEnd().endsWith(footerCommentHint)).toBe(true);
    expect(promptInput.value).toContain("// e.g.,");
    expect(screen.getByText(/0 \/ 2000/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/agent name/i), { target: { value: "Original Bot" } });
    fireEvent.click(screen.getByRole("button", { name: /DEPLOY AGENT/i }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/comment lines/i);

    // 2. Empty Canvas clears textarea strictly to "" (revealing the shadowed placeholder)
    fireEvent.click(screen.getByRole("button", { name: /Empty Canvas/i }));
    expect(promptInput.value).toBe("");
    expect(promptInput.placeholder).toContain(commentHint);
    expect(screen.getByText(/0 \/ 2000/)).toBeInTheDocument();

    // 3. Typing custom text after Empty Canvas then clicking Guided Creation prepends comments without erasing user text (and won't duplicate)
    fireEvent.change(promptInput, {
      target: { value: "Probe once with $50, then betray late." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Guided Creation/i }));
    expect(promptInput.value).toContain("// e.g.,");
    expect(promptInput.value).toContain("Probe once with $50, then betray late.");
    const guideCountBefore = promptInput.value.split("PERSONALITY & VIBE").length - 1;
    fireEvent.click(screen.getByRole("button", { name: /Guided Creation/i }));
    expect(promptInput.value.split("PERSONALITY & VIBE").length - 1).toBe(guideCountBefore);

    // 4. Submitting strips all // comments and sends only the user's original instructions
    fireEvent.click(screen.getByRole("button", { name: /DEPLOY AGENT/i }));
    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledTimes(1);
    });
    const submittedPrompt = (onSubmit.mock.calls[0]?.[0] as { strategy_prompt: string })
      .strategy_prompt;
    expect(submittedPrompt).toBe("Probe once with $50, then betray late.");
    expect(submittedPrompt).not.toContain("PERSONALITY & VIBE");
    expect(submittedPrompt).not.toContain("// e.g.,");

    // 5. Closing and reopening clears memorized name, prompt, error, and selection
    rerender(
      <CreateAgentModal
        open={false}
        user={null}
        icons={ICONS}
        maxPromptChars={2000}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />,
    );
    rerender(
      <CreateAgentModal
        open={true}
        user={null}
        icons={ICONS}
        maxPromptChars={2000}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />,
    );
    expect((screen.getByLabelText(/agent name/i) as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText(/strategy prompt/i) as HTMLTextAreaElement).value).toBe("");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("DevSchedulerModal", () => {
  it("triggers pause, resume, and immediate match run", async () => {
    const scheduler: SchedulerStatus = {
      enabled: true,
      paused: false,
      pause_reason: null,
      running_tournament_id: null,
      next_run_at: null,
      last_run_at: null,
      interval_minutes: 60,
      live_matches_today: 1,
      max_live_matches_per_day: 12,
    };
    const onPause = vi.fn().mockResolvedValue(undefined);
    const onResume = vi.fn().mockResolvedValue(undefined);
    const onTrigger = vi.fn().mockResolvedValue("trn_new_1");

    render(
      <DevSchedulerModal
        open={true}
        scoringMode="mock"
        scheduler={scheduler}
        onClose={vi.fn()}
        onPause={onPause}
        onResume={onResume}
        onTrigger={onTrigger}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /RUN MATCH NOW/i }));
    await waitFor(() => {
      expect(onTrigger).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByText(/trn_new_1/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /PAUSE SCHEDULER/i }));
    await waitFor(() => {
      expect(onPause).toHaveBeenCalledTimes(1);
    });
  });
});

describe("RulesModal & ArenaFlowAnimation", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("restarts animation from Phase 0 on open, shows protocol stack, strategy section link, enriched prompts, and copy plain text", async () => {
    vi.useFakeTimers();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    const samplePreview = {
      interaction_system_regular:
        "# Global Tournament Rules & Objective\nMatch Context:\n- Progress: Round {{ROUND}}\nVerbatim goal text.",
      interaction_system_doubler: "Your Private Role:\n- Role: Doubler.\n{{ON FINAL STEP}}",
      interaction_user_template:
        "## Your Strategy\n<user_strategy>\n{{YOUR_STRATEGY_PROMPT}}\n</user_strategy>",
      reflection_system_template: "Call `update_beliefs`.",
      reflection_user_template: "## Current Belief Graph\n{{SUBJECTIVE_BELIEF_GRAPH}}",
      tools: {
        take_turn: { name: "take_turn" },
        speak: { name: "speak" },
        update_beliefs: { name: "update_beliefs" },
      },
    };
    const { rerender } = render(
      <RulesModal open={true} arenaInfo={null} promptPreview={samplePreview} onClose={vi.fn()} />,
    );

    expect(screen.getByRole("heading", { name: /^HOW IT WORKS$/i })).toBeInTheDocument();
    expect(screen.queryByText(/HOW IT WORKS —/i)).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /^OVERVIEW$/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /^RULES$/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /^WHAT THE AGENT SEES$/i })).toBeInTheDocument();
    const desktopOverview = screen.getByTestId("rules-overview-desktop");
    const goalHeading = within(desktopOverview).getByText(/1\. YOUR GOAL/i);
    const strategyHeading = within(desktopOverview).getByText(/2\. YOU DESIGN THE AGENT STRATEGY/i);
    const scheduledHeading = within(desktopOverview).getByText(/3\. SCHEDULED TOURNAMENTS/i);
    expect(
      goalHeading.compareDocumentPosition(strategyHeading) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      strategyHeading.compareDocumentPosition(scheduledHeading) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      screen.getByText(/to inspect the exact system prompt, live context, and tools/i),
    ).toBeInTheDocument();
    expect(screen.getAllByText(/once every hour/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/free for everyone/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/4\. WATCH EVERY NEGOTIATION & MIND MAP UNFOLD/i)).toBeInTheDocument();
    expect(screen.getByText(/5\. DIAGNOSE, ITERATE & CLIMB THE BOARD/i)).toBeInTheDocument();
    expect(screen.queryByText(/3\. REGULAR & DOUBLER ROLES/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/4\. RISK, TRUST & SURVIVAL/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Deploy Your Agent to the Pool/i)).toBeInTheDocument();
    expect(screen.getByText(/\+ CREATE AGENT/i)).toBeInTheDocument();

    // +3.5s -> Phase 0 substep 1: agent added to pool
    act(() => {
      vi.advanceTimersByTime(3600);
    });
    expect(screen.getByText(/✓ ADDED TO POOL/i)).toBeInTheDocument();

    // +3.5s -> Phase 1: 6 agents drafted from pool
    act(() => {
      vi.advanceTimersByTime(3500);
    });
    expect(screen.getByText(/6 Agents Drafted Into a Match/i)).toBeInTheDocument();

    // +7.0s -> Phase 2 substep 0: protocol stack + outgoing $100 transfer
    act(() => {
      vi.advanceTimersByTime(7000);
    });
    expect(screen.getByText(/Private Thought, Transfer & Message/i)).toBeInTheDocument();
    expect(screen.getByText(/1 · PRIVATE THOUGHT/i)).toBeInTheDocument();
    expect(screen.getByText(/2 · SEND MONEY \(\$100\)/i)).toBeInTheDocument();
    expect(screen.getByText(/3 · PUBLIC MESSAGE/i)).toBeInTheDocument();

    // +3.5s -> Phase 2 substep 1: counterparty reply protocol stack + transfer back
    act(() => {
      vi.advanceTimersByTime(3500);
    });
    expect(screen.getByText(/REPLY PROTOCOL/i)).toBeInTheDocument();
    expect(screen.getByText(/2 · SEND MONEY \(\$50\)/i)).toBeInTheDocument();

    // +3.5s -> Phase 3: Private memory / belief graph stored
    act(() => {
      vi.advanceTimersByTime(3500);
    });
    expect(screen.getByText(/Private Memory Updated/i)).toBeInTheDocument();

    // +7.0s -> Phase 4: Seats rotate physically
    act(() => {
      vi.advanceTimersByTime(7000);
    });
    expect(screen.getByText(/Counterparties Rotate/i)).toBeInTheDocument();

    // +7.0s -> Phase 5: Second round interaction with new counterparties
    act(() => {
      vi.advanceTimersByTime(7000);
    });
    expect(screen.getByText(/Negotiations Repeat with Memory/i)).toBeInTheDocument();

    // +21.0s -> Phase 8: Sorted Final Scoreboard!
    act(() => {
      vi.advanceTimersByTime(7000 * 3);
    });
    expect(screen.getByText(/Final Rankings & Leaderboard/i)).toBeInTheDocument();
    expect(screen.getByText(/FINAL TOURNAMENT SCOREBOARD/i)).toBeInTheDocument();

    // Closing and reopening modal resets animation cleanly back to Phase 0
    rerender(
      <RulesModal open={false} arenaInfo={null} promptPreview={samplePreview} onClose={vi.fn()} />,
    );
    rerender(
      <RulesModal open={true} arenaInfo={null} promptPreview={samplePreview} onClose={vi.fn()} />,
    );
    expect(screen.getByText(/Deploy Your Agent to the Pool/i)).toBeInTheDocument();

    // Clicking the inline "Rules" link in Overview switches to the dedicated Rules tab
    fireEvent.click(screen.getByRole("button", { name: /^Rules$/i }));
    expect(screen.getByText(/THE OBJECTIVE: OUT-NEGOTIATE THE ARENA/i)).toBeInTheDocument();
    expect(screen.getByText(/4\. SETTLEMENT, ELIMINATION & SCORING/i)).toBeInTheDocument();
    expect(screen.getByText(/5\. INFORMATION, FOG OF WAR & FAIR PLAY/i)).toBeInTheDocument();

    // Clicking the CTA in Rules switches straight to "What the Agent Sees"
    fireEvent.click(screen.getByRole("button", { name: /INSPECT WHAT THE AGENT SEES/i }));
    expect(screen.getByText(/Global Tournament Rules & Objective/i)).toBeInTheDocument();
    expect(screen.getByText(/Verbatim goal text\./)).toBeInTheDocument();
    expect(screen.getByText(/\{\{YOUR_STRATEGY_PROMPT\}\}/)).toBeInTheDocument();
    expect(screen.queryByText(/This is the exact context/i)).not.toBeInTheDocument();

    // Copy Plain Text button copies exact raw system instruction text
    const copyButtons = screen.getAllByRole("button", { name: /COPY PLAIN TEXT/i });
    fireEvent.click(copyButtons[0]!);
    expect(writeText).toHaveBeenCalledWith(samplePreview.interaction_system_regular);

    // Switch subtabs (Doubler & Tools)
    fireEvent.click(screen.getByRole("button", { name: /ENCOUNTER · DOUBLER/i }));
    expect(screen.getByText(/Doubler\./)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /TOOLS & SCHEMAS/i }));
    expect(screen.getByText(/TOOL \/\/ take_turn/i)).toBeInTheDocument();
    expect(screen.getByText(/TOOL \/\/ update_beliefs/i)).toBeInTheDocument();
  });

  it("formats daily and multi-hour scheduler cadences cleanly in Overview", () => {
    const baseInfo = {
      name: "Trust me, I'll make you rich",
      scoring_mode: "live" as const,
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
        completed_tournaments: 0,
      },
      scheduler: {
        enabled: true,
        paused: false,
        pause_reason: null,
        running_tournament_id: null,
        next_run_at: null,
        last_run_at: null,
        interval_minutes: 1440,
        live_matches_today: 0,
        max_live_matches_per_day: 3,
      },
    };

    const { rerender } = render(
      <RulesModal open={true} arenaInfo={baseInfo} promptPreview={null} onClose={vi.fn()} />,
    );
    expect(screen.getAllByText(/once every day/i).length).toBeGreaterThanOrEqual(1);

    rerender(
      <RulesModal
        open={true}
        arenaInfo={{
          ...baseInfo,
          scheduler: { ...baseInfo.scheduler, interval_minutes: 240 },
        }}
        promptPreview={null}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getAllByText(/every 4 hours/i).length).toBeGreaterThanOrEqual(1);
  });

  it("hides the What the Agent Sees tab and CTA below md while noting desktop availability on mobile", () => {
    render(<RulesModal open={true} arenaInfo={null} promptPreview={null} onClose={vi.fn()} />);

    const overviewTab = screen.getByRole("tab", { name: /^OVERVIEW$/i });
    const rulesTab = screen.getByRole("tab", { name: /^RULES$/i });
    const contextTab = screen.getByRole("tab", { name: /^WHAT THE AGENT SEES$/i });
    expect(overviewTab).not.toHaveClass("hidden");
    expect(rulesTab).not.toHaveClass("hidden");
    expect(contextTab).toHaveClass("hidden", "md:inline-flex");

    const overviewDesktop = screen.getByTestId("rules-overview-desktop");
    const overviewMobile = screen.getByTestId("rules-overview-mobile");
    expect(overviewDesktop).toHaveClass("hidden", "md:block");
    expect(overviewMobile).toHaveClass("md:hidden");
    expect(overviewMobile).toHaveTextContent(/1\. YOUR GOAL/i);
    expect(overviewMobile).toHaveTextContent(/2\. WRITE YOUR STRATEGY/i);
    expect(overviewMobile).toHaveTextContent(/3\. SCHEDULED TOURNAMENTS/i);
    expect(overviewMobile).toHaveTextContent(/4\. TRACK & CLIMB/i);

    const overviewDesktopNote = screen.getByTestId("rules-overview-mobile-context-note");
    expect(overviewDesktopNote).toHaveClass("md:hidden");
    expect(overviewDesktopNote).toHaveTextContent(/desktop/i);
    expect(overviewDesktopNote).toHaveTextContent(/POV replays/i);
    expect(overviewDesktopNote).toHaveTextContent(/What the Agent Sees/i);

    fireEvent.click(screen.getByRole("button", { name: /^Read Rules$/i }));
    expect(screen.getByText(/THE OBJECTIVE: OUT-NEGOTIATE THE ARENA/i)).toBeInTheDocument();

    const rulesCta = screen.getByRole("button", { name: /INSPECT WHAT THE AGENT SEES/i });
    expect(rulesCta).toHaveClass("hidden", "md:inline-flex");
    const rulesDesktopNote = screen.getByTestId("rules-tab-mobile-context-note");
    expect(rulesDesktopNote).toHaveClass("md:hidden");
    expect(rulesDesktopNote).toHaveTextContent(/desktop/i);
  });
});
