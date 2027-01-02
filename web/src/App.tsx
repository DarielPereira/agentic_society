import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, arenaApi } from "./api/client";
import type {
  AgentDetail,
  AgentPromptPreviewResponse,
  AgentStatus,
  AgentSummary,
  ArenaInfoResponse,
  IconInfo,
  LeaderboardResponse,
  TournamentDetail,
  TournamentListItem,
  UserPublic,
} from "./api/types";
import { AgentsTab } from "./components/AgentsTab";
import { AuthModal } from "./components/AuthModal";
import { CreateAgentModal } from "./components/CreateAgentModal";
import { DevSchedulerModal } from "./components/DevSchedulerModal";
import { RulesModal } from "./components/RulesModal";
import { ScrollDownCue } from "./components/ScrollDownCue";
import { TopBlock } from "./components/TopBlock";
import { TournamentsTab } from "./components/TournamentsTab";
import {
  type ArenaTab,
  type ArenaUrlState,
  parseArenaUrlState,
  syncArenaUrlState,
} from "./lib/urlState";

export function App() {
  const [urlState, setUrlState] = useState<ArenaUrlState>(() =>
    parseArenaUrlState(typeof window !== "undefined" ? window.location.search : ""),
  );

  const [arenaInfo, setArenaInfo] = useState<ArenaInfoResponse | null>(null);
  const [promptPreview, setPromptPreview] = useState<AgentPromptPreviewResponse | null>(null);
  const [loadingPromptPreview, setLoadingPromptPreview] = useState(false);
  const [promptPreviewError, setPromptPreviewError] = useState<string | null>(null);
  const [icons, setIcons] = useState<IconInfo[]>([]);
  const [leaderboard, setLeaderboard] = useState<LeaderboardResponse | null>(null);
  const [user, setUser] = useState<UserPublic | null>(null);
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [tournaments, setTournaments] = useState<TournamentListItem[]>([]);

  const [selectedAgentDetail, setSelectedAgentDetail] = useState<AgentDetail | null>(null);
  const [loadingAgentDetail, setLoadingAgentDetail] = useState(false);

  const [selectedTournamentDetail, setSelectedTournamentDetail] = useState<TournamentDetail | null>(
    null,
  );
  const [loadingTournamentDetail, setLoadingTournamentDetail] = useState(false);

  const [globalError, setGlobalError] = useState<string | null>(null);
  const [liveAnnouncement, setLiveAnnouncement] = useState<string>("");

  const [rulesOpen, setRulesOpen] = useState(false);
  const [authOpen, setAuthOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [devOpen, setDevOpen] = useState(false);
  const [mobileAgentDetailSeq, setMobileAgentDetailSeq] = useState(0);
  const [mobileTournamentDetailSeq, setMobileTournamentDetailSeq] = useState(0);
  const [mobileListResetSeq, setMobileListResetSeq] = useState(0);

  const workspaceRef = useRef<HTMLElement | null>(null);
  const prevRunningIdRef = useRef<string | null>(null);
  const selectedMatchIdRef = useRef<string | null>(urlState.matchId);
  selectedMatchIdRef.current = urlState.matchId;
  const selectedAgentIdRef = useRef<string | null>(urlState.agentId);
  selectedAgentIdRef.current = urlState.agentId;

  const scrollToWorkspace = useCallback(() => {
    const target = workspaceRef.current;
    if (!target || typeof target.scrollIntoView !== "function") {
      return;
    }
    const prefersReduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    target.scrollIntoView({
      behavior: prefersReduced ? "auto" : "smooth",
      block: "start",
    });
  }, []);

  const updateUrl = useCallback((updater: (prev: ArenaUrlState) => ArenaUrlState) => {
    setUrlState((prev) => {
      const next = updater(prev);
      syncArenaUrlState(next);
      return next;
    });
  }, []);

  const refreshCoreData = useCallback(async () => {
    try {
      const [infoRes, iconsRes, lbRes, meRes, agentsRes, trnRes] = await Promise.all([
        arenaApi.getArenaInfo(),
        arenaApi.listIcons(),
        arenaApi.getLeaderboard(15),
        arenaApi.getMe(),
        arenaApi.listAgents(),
        arenaApi.listTournaments(30),
      ]);
      setArenaInfo(infoRes);
      prevRunningIdRef.current = infoRes.scheduler?.running_tournament_id ?? null;
      setIcons(iconsRes);
      setLeaderboard(lbRes);
      setUser(meRes.user);
      setAgents(agentsRes);
      setTournaments(trnRes);
      setGlobalError(null);

      setUrlState((prev) => {
        const nextAgentId = prev.agentId ?? agentsRes[0]?.id ?? null;
        const nextMatchId = prev.matchId ?? trnRes[0]?.id ?? null;
        if (nextAgentId === prev.agentId && nextMatchId === prev.matchId) {
          return prev;
        }
        const next = { ...prev, agentId: nextAgentId, matchId: nextMatchId };
        syncArenaUrlState(next);
        return next;
      });
    } catch (err) {
      setGlobalError(
        err instanceof Error ? err.message : "Unable to reach the Arena API.",
      );
    }
  }, []);

  const runningTournamentId = arenaInfo?.scheduler?.running_tournament_id ?? null;

  useEffect(() => {
    void refreshCoreData();
  }, [refreshCoreData]);

  useEffect(() => {
    const pollMs = runningTournamentId ? 10_000 : 15_000;
    const timer = window.setInterval(() => {
      void arenaApi
        .getArenaInfo()
        .then(async (info) => {
          const nextRunningId = info.scheduler?.running_tournament_id ?? null;
          const prevRunningId = prevRunningIdRef.current;
          prevRunningIdRef.current = nextRunningId;
          setArenaInfo(info);

          if (prevRunningId !== null && nextRunningId === null) {
            setLiveAnnouncement("Live tournament completed. Leaderboard and history updated.");
            const activeMatchId = selectedMatchIdRef.current;
            const activeAgentId = selectedAgentIdRef.current;
            await Promise.all([
              refreshCoreData(),
              activeMatchId
                ? arenaApi
                    .getTournament(activeMatchId)
                    .then((detail) => setSelectedTournamentDetail(detail))
                    .catch(() => {})
                : Promise.resolve(),
              activeAgentId
                ? arenaApi
                    .getAgent(activeAgentId)
                    .then((detail) => setSelectedAgentDetail(detail))
                    .catch(() => {})
                : Promise.resolve(),
            ]);
            return;
          }

          if (nextRunningId !== null) {
            const trnRes = await arenaApi.listTournaments(30);
            setTournaments(trnRes);
            if (selectedMatchIdRef.current === nextRunningId) {
              const detail = await arenaApi.getTournament(nextRunningId);
              setSelectedTournamentDetail(detail);
            }
          }
        })
        .catch(() => {
          // Transient poll errors do not overwrite the active workspace
        });
    }, pollMs);
    return () => window.clearInterval(timer);
  }, [runningTournamentId, refreshCoreData]);

  useEffect(() => {
    const onPopState = () => {
      setUrlState(parseArenaUrlState(window.location.search));
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  // Load selected agent detail whenever selected agent or authenticated user changes
  useEffect(() => {
    const targetId = urlState.agentId;
    if (!targetId) {
      setSelectedAgentDetail(null);
      return;
    }
    let cancelled = false;
    setLoadingAgentDetail(true);
    void arenaApi
      .getAgent(targetId)
      .then((detail) => {
        if (!cancelled) {
          setSelectedAgentDetail(detail);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setSelectedAgentDetail(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoadingAgentDetail(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [urlState.agentId, user?.id]);

  // Load selected tournament detail when on tournaments tab or matchId changes
  useEffect(() => {
    const targetMatch = urlState.matchId;
    if (!targetMatch) {
      setSelectedTournamentDetail(null);
      return;
    }
    let cancelled = false;
    setLoadingTournamentDetail(true);
    void arenaApi
      .getTournament(targetMatch)
      .then((detail) => {
        if (!cancelled) {
          setSelectedTournamentDetail(detail);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setSelectedTournamentDetail(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoadingTournamentDetail(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [urlState.matchId, user?.id]);

  const loadPromptPreview = useCallback(async () => {
    setLoadingPromptPreview(true);
    setPromptPreviewError(null);
    try {
      const preview = await arenaApi.getPromptPreview();
      setPromptPreview(preview);
    } catch (err) {
      setPromptPreviewError(
        err instanceof Error ? err.message : "Unable to load live prompt preview.",
      );
    } finally {
      setLoadingPromptPreview(false);
    }
  }, []);

  // Lazy-fetch verbatim agent prompt & tool preview when HOW IT WORKS is opened
  useEffect(() => {
    if (!rulesOpen || promptPreview !== null) {
      return;
    }
    void loadPromptPreview();
  }, [rulesOpen, promptPreview, loadPromptPreview]);

  function handleSelectTab(tab: ArenaTab) {
    setMobileListResetSeq((seq) => seq + 1);
    updateUrl((prev) => ({ ...prev, tab }));
    scrollToWorkspace();
  }

  const handleScrollDownCue = useCallback(() => {
    const workspace = workspaceRef.current;
    if (workspace && workspace.getBoundingClientRect().top > 72) {
      scrollToWorkspace();
      return;
    }
    if (typeof window === "undefined" || typeof window.scrollBy !== "function") {
      return;
    }
    const prefersReduced =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollBy({
      top: Math.round(window.innerHeight * 0.7),
      behavior: prefersReduced ? "auto" : "smooth",
    });
  }, [scrollToWorkspace]);

  function handleSelectAgent(agentId: string) {
    updateUrl((prev) => ({ ...prev, tab: "agents", agentId }));
  }

  function handleSelectAgentFromLeaderboard(agentId: string) {
    handleSelectAgent(agentId);
    setMobileAgentDetailSeq((seq) => seq + 1);
    scrollToWorkspace();
  }

  function handleOpenTournament(tournamentId: string, povAgentId?: string) {
    updateUrl((prev) => ({
      ...prev,
      tab: "tournaments",
      matchId: tournamentId,
      povAgentId: povAgentId ?? (tournamentId === prev.matchId ? prev.povAgentId : null),
    }));
  }

  function handleOpenRunningTournament(tournamentId: string) {
    handleOpenTournament(tournamentId);
    setMobileTournamentDetailSeq((seq) => seq + 1);
    scrollToWorkspace();
  }

  function handleSelectPov(povId: string | null) {
    updateUrl((prev) => ({ ...prev, povAgentId: povId }));
  }

  async function handleLogin(username: string, password: string) {
    const res = await arenaApi.login(username, password);
    setUser(res.user);
    updateUrl((prev) => ({ ...prev, povAgentId: null }));
    await refreshCoreData();
  }

  async function handleRegister(username: string, password: string) {
    const res = await arenaApi.register(username, password);
    setUser(res.user);
    updateUrl((prev) => ({ ...prev, povAgentId: null }));
    await refreshCoreData();
  }

  async function handleLogout() {
    await arenaApi.logout();
    setUser(null);
    setDevOpen(false);
    updateUrl((prev) => ({ ...prev, povAgentId: null }));
    await refreshCoreData();
  }

  async function handleCreateAgent(payload: {
    name: string;
    icon_id: string;
    strategy_prompt: string;
  }) {
    const created = await arenaApi.createAgent(payload);
    setSelectedAgentDetail(created);
    setMobileAgentDetailSeq((seq) => seq + 1);
    updateUrl((prev) => ({ ...prev, tab: "agents", agentId: created.id }));
    await refreshCoreData();
  }

  async function handleSaveVersion(agentId: string, strategyPrompt: string) {
    try {
      const updated = await arenaApi.createAgentVersion(agentId, strategyPrompt);
      setSelectedAgentDetail(updated);
      await refreshCoreData();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
        setAuthOpen(true);
      }
      throw err;
    }
  }

  async function handleToggleStatus(agentId: string, nextStatus: AgentStatus) {
    try {
      const updated = await arenaApi.updateAgentStatus(agentId, nextStatus);
      setSelectedAgentDetail(updated);
      await refreshCoreData();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
        setAuthOpen(true);
      }
      throw err;
    }
  }

  async function handleDeleteAgent(agentId: string) {
    try {
      const result = await arenaApi.deleteDevAgent(agentId);
      if (result.mode === "hard_deleted") {
        const remaining = agents.find((a) => a.id !== agentId)?.id ?? null;
        setSelectedAgentDetail(null);
        updateUrl((prev) => ({ ...prev, agentId: remaining }));
      } else {
        const refreshed = await arenaApi.getAgent(agentId);
        setSelectedAgentDetail(refreshed);
      }
      await refreshCoreData();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
        setAuthOpen(true);
      }
      throw err;
    }
  }

  async function handleDevPause(reason?: string) {
    await arenaApi.pauseScheduler(reason);
    await refreshCoreData();
  }

  async function handleDevResume() {
    await arenaApi.resumeScheduler();
    await refreshCoreData();
  }

  async function handleDevTrigger(seed?: number): Promise<string> {
    const res = await arenaApi.triggerScheduler(seed);
    await refreshCoreData();
    updateUrl((prev) => ({ ...prev, matchId: res.tournament_id }));
    return res.tournament_id;
  }

  return (
    <div className="relative mx-auto flex min-h-screen max-w-[1380px] flex-col gap-6 px-4 pb-6 pt-[60px] sm:px-6 sm:pb-8 sm:pt-[76px]">
      <div aria-hidden="true" data-testid="mx-gutter-left" className="mx-gutter mx-gutter-left" />
      <div aria-hidden="true" data-testid="mx-gutter-right" className="mx-gutter mx-gutter-right" />
      {globalError ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-red-950/60 px-4 py-2.5 font-mono-code text-xs text-red-200 ring-1 ring-red-500/45"
        >
          <span>ARENA API OFFLINE // {globalError}</span>
          <button
            type="button"
            onClick={() => void refreshCoreData()}
            className="mx-btn-ghost px-3 py-1 text-xs text-red-200"
          >
            RETRY
          </button>
        </div>
      ) : null}

      {/* Block 1: Prominent Hero & Clean Top-15 Leaderboard */}
      <TopBlock
        arenaInfo={arenaInfo}
        leaderboard={leaderboard}
        user={user}
        onSelectAgent={handleSelectAgentFromLeaderboard}
        onOpenRunningTournament={handleOpenRunningTournament}
        onOpenRules={() => setRulesOpen(true)}
        onOpenCreate={() => setCreateOpen(true)}
        onOpenAuth={() => setAuthOpen(true)}
        onOpenDev={() => setDevOpen(true)}
        onLogout={() => void handleLogout()}
      />

      <div className="sr-only" role="status" aria-live="polite">
        {liveAnnouncement}
      </div>

      {/* Block 2: Open Editorial Two-Tab Workspace */}
      <main
        id="arena-workspace"
        ref={workspaceRef}
        className="mt-2 flex min-h-[calc(100dvh-53px)] min-w-0 flex-1 scroll-mt-[53px] flex-col border-t border-white/[0.08] md:min-h-0"
      >
        <div
          role="tablist"
          aria-label="Arena workspace"
          className="sticky top-[53px] z-30 -mx-4 grid grid-cols-2 gap-2 border-y border-emerald-400/25 bg-[#070e0b]/95 px-4 py-2 shadow-[0_10px_24px_rgba(0,0,0,0.65)] backdrop-blur-md sm:-mx-6 sm:px-6 md:mx-0 md:flex md:h-[52px] md:items-center md:justify-center md:gap-24 md:border-t-0 md:border-b md:border-white/[0.08] md:bg-[#060c09]/95 md:px-0 md:py-0 md:shadow-[0_8px_24px_rgba(0,0,0,0.45)] lg:gap-32"
        >
          <button
            id="tab-tournaments"
            type="button"
            role="tab"
            aria-selected={urlState.tab === "tournaments"}
            onClick={() => handleSelectTab("tournaments")}
            className={`mx-tab font-pixel rounded-md px-2 py-2.5 text-center text-xs font-bold uppercase tracking-[0.1em] transition-all md:inline-flex md:h-full md:items-center md:rounded-none md:bg-transparent md:px-0 md:py-0 md:text-base md:font-normal md:tracking-[0.12em] md:ring-0 md:shadow-none ${
              urlState.tab === "tournaments"
                ? "bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-400/50 shadow-[0_0_16px_rgba(74,222,128,0.18)]"
                : "bg-white/[0.03] text-[var(--mx-text-muted)] ring-1 ring-white/[0.07] hover:bg-white/[0.06]"
            }`}
          >
            TOURNAMENTS{" "}
            <span className="font-mono-code ml-1 text-[11px] font-normal opacity-75 md:text-xs md:opacity-65">
              ({tournaments.length})
            </span>
          </button>
          <button
            id="tab-agents"
            type="button"
            role="tab"
            aria-selected={urlState.tab === "agents"}
            onClick={() => handleSelectTab("agents")}
            className={`mx-tab font-pixel rounded-md px-2 py-2.5 text-center text-xs font-bold uppercase tracking-[0.1em] transition-all md:inline-flex md:h-full md:items-center md:rounded-none md:bg-transparent md:px-0 md:py-0 md:text-base md:font-normal md:tracking-[0.12em] md:ring-0 md:shadow-none ${
              urlState.tab === "agents"
                ? "bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-400/50 shadow-[0_0_16px_rgba(74,222,128,0.18)]"
                : "bg-white/[0.03] text-[var(--mx-text-muted)] ring-1 ring-white/[0.07] hover:bg-white/[0.06]"
            }`}
          >
            AGENTS POOL{" "}
            <span className="font-mono-code ml-1 text-[11px] font-normal opacity-75 md:text-xs md:opacity-65">
              ({agents.length})
            </span>
          </button>
        </div>

        <div
          role="tabpanel"
          aria-labelledby="tab-tournaments"
          hidden={urlState.tab !== "tournaments"}
          className="min-w-0"
        >
          <TournamentsTab
            tournaments={tournaments}
            selectedTournamentId={urlState.matchId}
            selectedTournament={selectedTournamentDetail}
            loadingDetail={loadingTournamentDetail}
            selectedPovId={urlState.povAgentId}
            user={user}
            mobileDetailRequestSeq={mobileTournamentDetailSeq}
            mobileListResetSeq={mobileListResetSeq}
            onSelectTournament={(tid) => handleOpenTournament(tid)}
            onSelectPov={handleSelectPov}
            onSelectAgent={handleSelectAgent}
          />
        </div>

        <div
          role="tabpanel"
          aria-labelledby="tab-agents"
          hidden={urlState.tab !== "agents"}
          className="min-w-0"
        >
          <AgentsTab
            agents={agents}
            selectedAgentId={urlState.agentId}
            selectedDetail={selectedAgentDetail}
            loadingDetail={loadingAgentDetail}
            user={user}
            maxPromptChars={arenaInfo?.max_prompt_chars ?? 2000}
            mobileDetailRequestSeq={mobileAgentDetailSeq}
            mobileListResetSeq={mobileListResetSeq}
            onSelectAgent={handleSelectAgent}
            onSaveVersion={handleSaveVersion}
            onToggleStatus={handleToggleStatus}
            onDeleteAgent={handleDeleteAgent}
            onOpenTournament={(tid, pov) => handleOpenTournament(tid, pov)}
          />
        </div>
      </main>

      <footer className="mx-auto mt-10 hidden w-full max-w-[1380px] border-t border-white/[0.08] px-4 py-6 text-center font-mono-code text-[11px] leading-relaxed text-[var(--mx-text-muted)]/80 sm:px-6 md:block">
        <p>
          <span className="font-semibold text-emerald-300/90">PUBLIC BETA</span> · No email
          collected (username + password only). Unregistered agents are public; registered agent
          prompts stay private to their owner. Agent prompts and match dialogue are sent to a
          third-party LLM provider for simulation — do not include secrets or personal data.
        </p>
      </footer>

      {/* Reactive Scroll-Down Cue (Desktop & Mobile) */}
      <ScrollDownCue
        hidden={rulesOpen || authOpen || createOpen || devOpen}
        workspaceRef={workspaceRef}
        onScrollNext={handleScrollDownCue}
      />

      {/* Native <dialog> Modals */}
      <RulesModal
        open={rulesOpen}
        arenaInfo={arenaInfo}
        promptPreview={promptPreview}
        loadingPromptPreview={loadingPromptPreview}
        promptPreviewError={promptPreviewError}
        onRetryPromptPreview={() => void loadPromptPreview()}
        onClose={() => setRulesOpen(false)}
      />
      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onLogin={handleLogin}
        onRegister={handleRegister}
      />
      <CreateAgentModal
        open={createOpen}
        user={user}
        icons={icons}
        maxPromptChars={arenaInfo?.max_prompt_chars ?? 2000}
        onClose={() => setCreateOpen(false)}
        onSubmit={handleCreateAgent}
      />
      {user?.is_developer ? (
        <DevSchedulerModal
          open={devOpen}
          scoringMode={arenaInfo?.scoring_mode ?? "live"}
          scheduler={arenaInfo?.scheduler ?? null}
          onClose={() => setDevOpen(false)}
          onPause={handleDevPause}
          onResume={handleDevResume}
          onTrigger={handleDevTrigger}
        />
      ) : null}
    </div>
  );
}
