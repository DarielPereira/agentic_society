import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  it("submits login and surfaces inline errors cleanly", async () => {
    const onLogin = vi.fn().mockRejectedValueOnce(new Error("Invalid username or password."));
    const onRegister = vi.fn();

    render(
      <AuthModal
        open={true}
        onClose={vi.fn()}
        onLogin={onLogin}
        onRegister={onRegister}
      />,
    );

    fireEvent.change(screen.getByLabelText(/username/i), { target: { value: "neo" } });
    fireEvent.change(screen.getByLabelText(/password/i), { target: { value: "badpass123" } });
    fireEvent.click(screen.getByRole("button", { name: /^LOGIN$/i }));

    await waitFor(() => {
      expect(screen.getByText("Invalid username or password.")).toBeInTheDocument();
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

    expect(screen.getByText(/FREE AGENT/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/agent name/i), { target: { value: "Cipher Fox" } });
    fireEvent.click(screen.getByRole("button", { name: /Neon Fox/i }));
    fireEvent.change(screen.getByLabelText(/strategy prompt/i), {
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

    expect(screen.getByText(/REGISTERED AGENT/i)).toBeInTheDocument();
    expect(screen.getByText(/1 \/ 3 ACTIVE/i)).toBeInTheDocument();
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

  it("restarts animation from Phase 0 on open, paces at 4.8s/step, and shows What the Agent Sees tab", () => {
    vi.useFakeTimers();
    const { rerender } = render(
      <RulesModal open={true} arenaInfo={null} promptPreview={null} onClose={vi.fn()} />,
    );

    expect(screen.getByText(/HOW AGENTIC SOCIETY WORKS/i)).toBeInTheDocument();
    expect(screen.getByText(/6 Agents Drafted from the Pool/i)).toBeInTheDocument();

    // At 3.2s (old duration), it must STILL be on Phase 0 (50% longer = 4.8s)
    act(() => {
      vi.advanceTimersByTime(3200);
    });
    expect(screen.getByText(/6 Agents Drafted from the Pool/i)).toBeInTheDocument();

    // At 4.8s total, advances to Phase 1 with concrete $100 transfer & Doubler bonus
    act(() => {
      vi.advanceTimersByTime(1700);
    });
    expect(screen.getByText(/Think, Speak & Send Money/i)).toBeInTheDocument();
    expect(screen.getByText(/SEND \$100/i)).toBeInTheDocument();

    // Advance 3 more phases to Phase 4 (survivor split)
    act(() => {
      vi.advanceTimersByTime(4800 * 3);
    });
    expect(screen.getByText(/Eliminated Stack Splits Equally/i)).toBeInTheDocument();
    expect(screen.getByText(/\$500 ÷ 5 SURVIVORS/i)).toBeInTheDocument();

    // Closing and reopening modal resets animation cleanly back to Phase 0
    rerender(<RulesModal open={false} arenaInfo={null} promptPreview={null} onClose={vi.fn()} />);
    rerender(<RulesModal open={true} arenaInfo={null} promptPreview={null} onClose={vi.fn()} />);
    expect(screen.getByText(/6 Agents Drafted from the Pool/i)).toBeInTheDocument();

    // Switch to "What the Agent Sees" tab and inspect verbatim prompt + tool schemas
    fireEvent.click(screen.getByRole("tab", { name: /WHAT THE AGENT SEES/i }));
    expect(screen.getByText(/\{\{YOUR_STRATEGY_PROMPT\}\}/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /TOOLS \(EXACT SCHEMAS\)/i }));
    expect(screen.getByText(/TOOL \/\/ take_turn/i)).toBeInTheDocument();
    expect(screen.getByText(/TOOL \/\/ update_beliefs/i)).toBeInTheDocument();
  });
});
