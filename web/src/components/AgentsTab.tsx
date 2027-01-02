import { type FormEvent, useEffect, useRef, useState } from "react";
import type {
  AgentDetail,
  AgentStatus,
  AgentSummary,
  AgentTier,
  UserPublic,
} from "../api/types";
import { compileStrategyPrompt } from "../lib/strategyTemplates";
import { AgentIcon } from "./AgentIcon";

type TierFilter = "all" | AgentTier | "mine";
type StatusFilter = "active" | "all";

interface AgentsTabProps {
  agents: AgentSummary[];
  selectedAgentId: string | null;
  selectedDetail: AgentDetail | null;
  loadingDetail: boolean;
  user: UserPublic | null;
  maxPromptChars: number;
  mobileDetailRequestSeq?: number | undefined;
  mobileListResetSeq?: number | undefined;
  onSelectAgent: (agentId: string) => void;
  onSaveVersion: (agentId: string, strategyPrompt: string) => Promise<void>;
  onToggleStatus: (agentId: string, nextStatus: AgentStatus) => Promise<void>;
  onDeleteAgent?: ((agentId: string) => Promise<void>) | undefined;
  onOpenTournament: (tournamentId: string, povAgentId: string) => void;
}

function alignMobileWorkspaceTop() {
  if (typeof window === "undefined" || window.innerWidth >= 768) {
    return;
  }
  const workspace = document.getElementById("arena-workspace");
  if (!workspace) {
    return;
  }
  const targetY = Math.max(0, Math.round(workspace.getBoundingClientRect().top + window.scrollY - 53));
  if (window.scrollY > targetY) {
    window.scrollTo({ top: targetY, behavior: "auto" });
  }
}

function tierTag(tier: AgentTier): { label: string; className: string } {
  if (tier === "system") {
    return { label: "SYS", className: "bg-cyan-500/12 text-cyan-300" };
  }
  if (tier === "free") {
    return { label: "UNREG", className: "bg-amber-500/12 text-amber-300" };
  }
  return { label: "REG", className: "bg-emerald-500/12 text-emerald-300" };
}

function formatDateShort(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString(undefined, {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function AgentsTab({
  agents,
  selectedAgentId,
  selectedDetail,
  loadingDetail,
  user,
  maxPromptChars,
  mobileDetailRequestSeq = 0,
  mobileListResetSeq = 0,
  onSelectAgent,
  onSaveVersion,
  onToggleStatus,
  onDeleteAgent,
  onOpenTournament,
}: AgentsTabProps) {
  const [search, setSearch] = useState("");
  const [tierFilter, setTierFilter] = useState<TierFilter>("all");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [mobilePane, setMobilePane] = useState<"list" | "detail">("list");
  const [hasNavigatedMobile, setHasNavigatedMobile] = useState(false);

  const [editing, setEditing] = useState(false);
  const [draftPrompt, setDraftPrompt] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busyMutation, setBusyMutation] = useState(false);
  const [mutationError, setMutationError] = useState<string | null>(null);
  const [expandedVersions, setExpandedVersions] = useState<Record<number, boolean>>({});
  const userKey = user?.id ?? null;
  const prevUserKeyRef = useRef<string | null>(userKey);
  const prevMobileDetailSeqRef = useRef(mobileDetailRequestSeq);
  const prevMobileResetSeqRef = useRef(mobileListResetSeq);

  useEffect(() => {
    if (mobileDetailRequestSeq !== prevMobileDetailSeqRef.current) {
      prevMobileDetailSeqRef.current = mobileDetailRequestSeq;
      setHasNavigatedMobile(true);
      setMobilePane("detail");
    }
  }, [mobileDetailRequestSeq]);

  useEffect(() => {
    if (mobileListResetSeq !== prevMobileResetSeqRef.current) {
      prevMobileResetSeqRef.current = mobileListResetSeq;
      setHasNavigatedMobile(false);
      setMobilePane("list");
    }
  }, [mobileListResetSeq]);

  // Reset filters and transient edit state to "Show All" whenever active profile changes
  useEffect(() => {
    if (prevUserKeyRef.current !== userKey) {
      prevUserKeyRef.current = userKey;
      setTierFilter("all");
      setStatusFilter("all");
      setSearch("");
      setEditing(false);
      setConfirmDelete(false);
      setMutationError(null);
    }
  }, [userKey]);

  useEffect(() => {
    setConfirmDelete(false);
  }, [selectedAgentId]);

  const normalizedSearch = search.trim().toLowerCase();
  const filteredAgents = agents.filter((agent) => {
    if (statusFilter === "active" && agent.status !== "active") {
      return false;
    }
    if (tierFilter === "mine") {
      if (!user || agent.owner_username?.toLowerCase() !== user.username.toLowerCase()) {
        return false;
      }
    } else if (tierFilter !== "all" && agent.tier !== tierFilter) {
      return false;
    }
    if (normalizedSearch && !agent.name.toLowerCase().includes(normalizedSearch)) {
      return false;
    }
    return true;
  });

  function beginEdit() {
    if (!selectedDetail) {
      return;
    }
    setDraftPrompt(selectedDetail.strategy_prompt ?? "");
    setMutationError(null);
    setEditing(true);
  }

  async function handleSaveVersion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedDetail) {
      return;
    }
    setMutationError(null);
    setBusyMutation(true);
    try {
      const compiled = compileStrategyPrompt(draftPrompt);
      if (!compiled) {
        setMutationError(
          'Strategy prompt must include instructions outside "//" comment lines.',
        );
        return;
      }
      await onSaveVersion(selectedDetail.id, compiled);
      setEditing(false);
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : "Failed to save prompt version.");
    } finally {
      setBusyMutation(false);
    }
  }

  async function handleToggleStatus() {
    if (!selectedDetail) {
      return;
    }
    setMutationError(null);
    setBusyMutation(true);
    try {
      const nextStatus: AgentStatus = selectedDetail.status === "active" ? "retired" : "active";
      await onToggleStatus(selectedDetail.id, nextStatus);
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : "Failed to update agent status.");
    } finally {
      setBusyMutation(false);
    }
  }

  async function handleConfirmDelete() {
    if (!selectedDetail || !onDeleteAgent) {
      return;
    }
    setMutationError(null);
    setBusyMutation(true);
    try {
      await onDeleteAgent(selectedDetail.id);
      setConfirmDelete(false);
      setEditing(false);
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : "Failed to delete agent.");
    } finally {
      setBusyMutation(false);
    }
  }

  const draftLen = compileStrategyPrompt(draftPrompt).length;
  const draftOverLimit = draftLen > maxPromptChars;

  return (
    <div className="grid grid-cols-1 gap-6 pt-5 lg:grid-cols-[288px_minmax(0,1fr)] lg:gap-0">
      {/* Left Rail: Borderless Scrollable Agent Directory */}
      <aside
        data-testid="agents-list-pane"
        className={`min-w-0 flex-col border-b border-white/[0.07] pb-4 md:flex lg:sticky lg:top-[121px] lg:h-[calc(100dvh-137px)] lg:self-start lg:border-b-0 lg:border-r lg:border-white/[0.07] lg:pb-0 lg:pr-5 ${
          mobilePane === "detail"
            ? "hidden"
            : `flex${hasNavigatedMobile ? " mx-mobile-slide-left" : ""}`
        }`}
      >
        <div className="shrink-0 space-y-3 border-b border-white/[0.07] pb-3.5">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search agents..."
            aria-label="Search agents"
            className="w-full border-b border-white/[0.12] bg-transparent px-1 py-1.5 font-mono-code text-xs text-[var(--mx-text)] placeholder:text-[var(--mx-text-muted)]/55 focus:border-emerald-400/70 focus:outline-none"
          />

          <div className="flex flex-wrap items-center gap-1.5">
            {(
              [
                { id: "all" as TierFilter, label: "ALL" },
                { id: "system" as TierFilter, label: "SYS" },
                { id: "free" as TierFilter, label: "UNREG" },
                { id: "registered" as TierFilter, label: "REG" },
                ...(user ? [{ id: "mine" as TierFilter, label: "MINE" }] : []),
              ] satisfies Array<{ id: TierFilter; label: string }>
            ).map((chip) => (
              <button
                key={chip.id}
                type="button"
                aria-pressed={tierFilter === chip.id}
                onClick={() => setTierFilter(chip.id)}
                className={`rounded-xs px-2 py-0.5 font-mono-code text-[10px] tracking-wide transition-colors ${
                  tierFilter === chip.id
                    ? "bg-emerald-500/18 font-semibold text-emerald-300"
                    : "text-[var(--mx-text-muted)] hover:bg-white/[0.04] hover:text-[var(--mx-text)]"
                }`}
              >
                {chip.label}
              </button>
            ))}

            <button
              type="button"
              onClick={() => setStatusFilter(statusFilter === "all" ? "active" : "all")}
              className="ml-auto font-mono-code text-[10px] text-[var(--mx-text-muted)]/85 transition-colors hover:text-emerald-300"
            >
              {statusFilter === "active" ? "ACTIVE ONLY" : "ALL STATUS"}
            </button>
          </div>
        </div>

        <div className="mx-scroll flex-1 divide-y divide-white/[0.045] overflow-y-auto pt-1">
          {filteredAgents.length === 0 ? (
            <p className="py-8 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
              No agents match this filter.
            </p>
          ) : (
            filteredAgents.map((agent) => {
              const selected = agent.id === selectedAgentId;
              const badge = tierTag(agent.tier);
              return (
                <button
                  key={agent.id}
                  type="button"
                  onClick={() => {
                    setEditing(false);
                    setMutationError(null);
                    setHasNavigatedMobile(true);
                    setMobilePane("detail");
                    alignMobileWorkspaceTop();
                    onSelectAgent(agent.id);
                  }}
                  className={`flex w-full items-center gap-3 px-2.5 py-2.5 text-left transition-colors ${
                    selected
                      ? "bg-gradient-to-r from-emerald-400/[0.11] to-transparent shadow-[inset_2px_0_0_#4ade80]"
                      : "hover:bg-white/[0.035]"
                  }`}
                >
                  <AgentIcon iconId={agent.icon_id} size={28} className="shrink-0 rounded-xs" />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`truncate font-mono-code text-xs font-semibold ${
                          selected ? "text-white" : "text-[var(--mx-text)]"
                        }`}
                      >
                        {agent.name}
                      </span>
                      <span
                        className={`shrink-0 rounded-xs px-1.5 py-0.5 font-mono-code text-[9px] leading-none ${badge.className}`}
                      >
                        {badge.label}
                      </span>
                      {agent.status === "retired" ? (
                        <span className="shrink-0 rounded-xs bg-red-500/15 px-1 py-0.5 font-mono-code text-[9px] leading-none text-red-300">
                          RET
                        </span>
                      ) : null}
                    </div>
                    <div className="mt-1 flex items-center justify-between font-mono-code text-[11px] tabular-nums text-[var(--mx-text-muted)]">
                      <span className="font-medium text-emerald-300/90">
                        {agent.stats.rolling_avg_balance
                          ? `$${agent.stats.rolling_avg_balance}`
                          : "—"}
                      </span>
                      <span>
                        v{agent.current_version_number} · {agent.stats.all_time_matches} TP
                      </span>
                    </div>
                  </div>
                  <span
                    aria-hidden="true"
                    className="shrink-0 font-mono-code text-sm leading-none text-emerald-300/65 md:hidden"
                  >
                    ›
                  </span>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Right Pane: Open Editorial Agent Inspector */}
      <section
        data-testid="agents-detail-pane"
        className={`min-h-[380px] min-w-0 flex-col md:flex lg:min-h-[460px] lg:pl-7 ${
          mobilePane === "detail" ? "flex mx-mobile-slide-right" : "hidden"
        }`}
      >
        <button
          type="button"
          aria-label="Back to agents"
          onClick={() => {
            setHasNavigatedMobile(true);
            setMobilePane("list");
            alignMobileWorkspaceTop();
          }}
          className="mb-3 inline-flex w-fit items-center gap-1.5 rounded-sm bg-white/[0.04] px-3 py-1.5 font-mono-code text-xs font-semibold text-emerald-300 ring-1 ring-emerald-400/30 transition-colors hover:bg-emerald-500/15 md:hidden"
        >
          <span aria-hidden="true">←</span>
          <span>ALL AGENTS</span>
        </button>
        {loadingDetail ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            LOADING AGENT TELEMETRY...
          </div>
        ) : !selectedDetail ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            SELECT AN AGENT TO INSPECT STATS &amp; STRATEGY
          </div>
        ) : (
          <div className="space-y-5 sm:space-y-6">
            {/* Centered Shadowed Agent Header (Sticky on Desktop) */}
            <div
              data-testid="agents-detail-header"
              className="relative rounded-md bg-[#070e0b]/95 bg-gradient-to-b from-emerald-500/[0.07] via-white/[0.02] to-transparent px-4 py-4 text-center shadow-[0_10px_28px_rgba(0,0,0,0.34)] ring-1 ring-white/[0.06] backdrop-blur-md sm:px-5 sm:py-5 lg:sticky lg:top-[105px] lg:z-20 lg:rounded-t-none lg:py-3.5 lg:shadow-[0_12px_28px_rgba(0,0,0,0.55)]"
            >
              <div className="flex flex-col items-center">
                <div className="flex items-center justify-center gap-2.5 sm:gap-3">
                  <AgentIcon
                    iconId={selectedDetail.icon_id}
                    size={34}
                    className="shrink-0 rounded-md bg-white/[0.04] p-0.5 sm:h-10 sm:w-10"
                  />
                  <h3 className="break-words font-pixel text-base tracking-wider text-white sm:text-2xl">
                    {selectedDetail.name}
                  </h3>
                </div>
                <div className="mt-2.5 flex flex-wrap items-center justify-center gap-2">
                  <span
                    className={`rounded-xs px-2 py-0.5 font-mono-code text-[10px] ${tierTag(selectedDetail.tier).className}`}
                  >
                    {selectedDetail.tier === "free"
                      ? "UNREGISTERED"
                      : selectedDetail.tier.toUpperCase()}
                  </span>
                  <span className="rounded-xs bg-white/[0.06] px-2 py-0.5 font-mono-code text-[10px] text-[var(--mx-text-muted)]">
                    v{selectedDetail.current_version_number}
                  </span>
                  <span
                    className={`rounded-xs px-2 py-0.5 font-mono-code text-[10px] ${
                      selectedDetail.status === "active"
                        ? "bg-emerald-500/12 text-emerald-300"
                        : "bg-red-500/12 text-red-300"
                    }`}
                  >
                    {selectedDetail.status.toUpperCase()}
                  </span>
                  <span
                    className={`rounded-xs px-2 py-0.5 font-mono-code text-[10px] font-semibold tabular-nums ${
                      selectedDetail.global_rank === 1
                        ? "bg-amber-500/16 text-amber-300 ring-1 ring-amber-400/35"
                        : selectedDetail.global_rank === 2
                          ? "bg-cyan-500/16 text-cyan-300 ring-1 ring-cyan-400/35"
                          : selectedDetail.global_rank === 3
                            ? "bg-emerald-500/16 text-emerald-300 ring-1 ring-emerald-400/35"
                            : selectedDetail.global_rank != null
                              ? "bg-white/[0.08] text-white ring-1 ring-white/[0.14]"
                              : "bg-white/[0.04] font-normal text-[var(--mx-text-muted)]"
                    }`}
                  >
                    {selectedDetail.global_rank != null
                      ? selectedDetail.total_ranked_agents
                        ? `RANK #${selectedDetail.global_rank} / ${selectedDetail.total_ranked_agents}`
                        : `RANK #${selectedDetail.global_rank}`
                      : "UNRANKED"}
                  </span>
                </div>
                <p className="mt-2 font-mono-code text-xs text-[var(--mx-text-muted)]">
                  {selectedDetail.owner_username
                    ? `OWNER: @${selectedDetail.owner_username}`
                    : "PUBLIC UNLINKED AGENT"}{" "}
                  · {selectedDetail.id}
                </p>
              </div>

              {selectedDetail.can_toggle_status ||
              (user?.is_developer && selectedDetail.tier !== "system" && onDeleteAgent) ? (
                <div className="mt-3 flex flex-wrap items-center justify-center gap-2 sm:absolute sm:right-4 sm:top-4 sm:mt-0">
                  {selectedDetail.can_toggle_status ? (
                    <button
                      type="button"
                      disabled={busyMutation}
                      onClick={handleToggleStatus}
                      className="mx-btn-ghost px-3 py-1.5 text-xs"
                    >
                      {selectedDetail.status === "active" ? "RETIRE AGENT" : "REACTIVATE AGENT"}
                    </button>
                  ) : null}
                  {user?.is_developer && selectedDetail.tier !== "system" && onDeleteAgent ? (
                    <button
                      type="button"
                      disabled={busyMutation}
                      onClick={() => setConfirmDelete((prev) => !prev)}
                      className="rounded-xs bg-red-500/12 px-3 py-1.5 font-mono-code text-xs font-semibold text-red-300 ring-1 ring-red-400/35 transition-colors hover:bg-red-500/20 disabled:opacity-50"
                    >
                      DELETE AGENT
                    </button>
                  ) : null}
                </div>
              ) : null}

              {confirmDelete && user?.is_developer && selectedDetail.tier !== "system" ? (
                <div
                  role="region"
                  aria-label="Confirm agent deletion"
                  className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-sm bg-red-950/45 px-3.5 py-2.5 text-left ring-1 ring-red-400/40"
                >
                  <p className="font-mono-code text-[11px] text-red-200">
                    {selectedDetail.stats.all_time_matches > 0
                      ? "Agent has match history: name & prompts will be scrubbed and retired to preserve replays."
                      : "Agent has 0 matches and will be permanently deleted."}
                  </p>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busyMutation}
                      onClick={() => setConfirmDelete(false)}
                      className="mx-btn-ghost px-2.5 py-1 text-[11px]"
                    >
                      CANCEL
                    </button>
                    <button
                      type="button"
                      disabled={busyMutation}
                      onClick={() => void handleConfirmDelete()}
                      className="rounded-xs bg-red-500/25 px-3 py-1 font-mono-code text-[11px] font-semibold text-red-100 ring-1 ring-red-400/60 transition-colors hover:bg-red-500/35 disabled:opacity-50"
                    >
                      {busyMutation ? "DELETING..." : "CONFIRM DELETE"}
                    </button>
                  </div>
                </div>
              ) : null}
            </div>

            {mutationError ? (
              <p
                role="alert"
                className="border-l-2 border-red-400 bg-red-950/35 px-3.5 py-2.5 font-mono-code text-xs text-red-200"
              >
                {mutationError}
              </p>
            ) : null}

            {/* Borderless Horizontal KPI Strip */}
            <div className="grid grid-cols-2 gap-3 border-y border-white/[0.07] py-3 tabular-nums sm:grid-cols-4 sm:gap-y-4 sm:divide-x sm:divide-white/[0.07] sm:py-4">
              <div className="sm:pr-4">
                <span className="font-mono-code text-[9px] uppercase tracking-wider text-[var(--mx-text-muted)] sm:text-[10px]">
                  ROLLING AVG (LAST {selectedDetail.stats.window_size})
                </span>
                <p className="mt-0.5 font-mono-code text-base font-bold text-emerald-300 sm:mt-1 sm:text-xl">
                  {selectedDetail.stats.rolling_avg_balance
                    ? `$${selectedDetail.stats.rolling_avg_balance}`
                    : "—"}
                </p>
              </div>
              <div className="sm:px-5">
                <span className="font-mono-code text-[9px] uppercase tracking-wider text-[var(--mx-text-muted)] sm:text-[10px]">
                  ALL-TIME AVG
                </span>
                <p className="mt-0.5 font-mono-code text-base font-bold text-white sm:mt-1 sm:text-xl">
                  {selectedDetail.stats.all_time_avg_balance
                    ? `$${selectedDetail.stats.all_time_avg_balance}`
                    : "—"}
                </p>
              </div>
              <div className="sm:px-5">
                <span className="font-mono-code text-[9px] uppercase tracking-wider text-[var(--mx-text-muted)] sm:text-[10px]">
                  WIN / SURVIVAL
                </span>
                <p className="mt-0.5 font-mono-code text-base font-bold text-white sm:mt-1 sm:text-xl">
                  {selectedDetail.stats.matches_in_window > 0
                    ? `${Math.round(selectedDetail.stats.rolling_win_rate * 100)}% / ${Math.round(selectedDetail.stats.rolling_survival_rate * 100)}%`
                    : "—"}
                </p>
              </div>
              <div className="sm:pl-5">
                <span className="font-mono-code text-[9px] uppercase tracking-wider text-[var(--mx-text-muted)] sm:text-[10px]">
                  MATCHES / WINS
                </span>
                <p className="mt-0.5 font-mono-code text-base font-bold text-white sm:mt-1 sm:text-xl">
                  {selectedDetail.stats.all_time_matches} / {selectedDetail.stats.all_time_wins}
                </p>
              </div>
            </div>

            {/* Strategy Prompt Section */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-emerald-400/18 pb-2">
                <h4 className="font-pixel text-xs tracking-wider text-emerald-300">
                  STRATEGY PROMPT (v{selectedDetail.current_version_number})
                </h4>
                {selectedDetail.can_edit && !editing ? (
                  <button
                    type="button"
                    onClick={beginEdit}
                    className="mx-btn-ghost px-3 py-1 text-[11px]"
                  >
                    EDIT PROMPT
                  </button>
                ) : null}
              </div>

              {!selectedDetail.prompt_visible ? (
                <div className="border-l-2 border-amber-400/60 bg-amber-500/[0.045] px-4 py-4">
                  <p className="font-mono-code text-xs font-bold tracking-wide text-amber-300">
                    [CLASSIFIED // REGISTERED AGENT STRATEGY]
                  </p>
                  <p className="mt-1.5 text-sm text-[var(--mx-text-muted)]">
                    This strategy prompt and its version history are private to @
                    {selectedDetail.owner_username} and platform developers.
                  </p>
                </div>
              ) : editing ? (
                <form onSubmit={handleSaveVersion} className="space-y-3">
                  <div className="flex items-center justify-between font-mono-code text-[11px]">
                    <label htmlFor="edit-agent-prompt" className="text-[var(--mx-text-muted)]">
                      New Strategy Prompt (immutable v{selectedDetail.current_version_number + 1})
                    </label>
                    <span className={draftOverLimit ? "text-red-400" : "text-[var(--mx-text-muted)]"}>
                      {draftLen} / {maxPromptChars}
                    </span>
                  </div>
                  <textarea
                    id="edit-agent-prompt"
                    rows={6}
                    required
                    value={draftPrompt}
                    onChange={(e) => setDraftPrompt(e.target.value)}
                    className="w-full rounded-sm bg-black/40 p-3.5 font-mono-code text-xs leading-relaxed text-[var(--mx-text)] ring-1 ring-emerald-400/35 focus:ring-emerald-400/70 focus:outline-none"
                  />
                  <div className="flex items-center justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setEditing(false)}
                      className="mx-btn-ghost px-3 py-1.5 text-xs"
                    >
                      CANCEL
                    </button>
                    <button
                      type="submit"
                      disabled={busyMutation || draftOverLimit}
                      className="mx-btn-primary px-4 py-1.5 text-xs"
                    >
                      {busyMutation
                        ? "SAVING..."
                        : `SAVE AS v${selectedDetail.current_version_number + 1}`}
                    </button>
                  </div>
                </form>
              ) : (
                <pre className="mx-scroll max-h-60 overflow-y-auto whitespace-pre-wrap border-l-2 border-emerald-400/35 bg-white/[0.018] py-3 pl-4 pr-3 font-mono-code text-[13px] leading-relaxed text-[var(--mx-text)]/92">
                  {selectedDetail.strategy_prompt}
                </pre>
              )}

              {selectedDetail.prompt_visible && selectedDetail.versions.length > 1 ? (
                <div className="hidden pt-2 md:block">
                  <h5 className="mb-2 font-mono-code text-[11px] font-bold uppercase tracking-wider text-[var(--mx-text-muted)]">
                    VERSION HISTORY ({selectedDetail.versions.length})
                  </h5>
                  <div className="divide-y divide-white/[0.06] border-y border-white/[0.06]">
                    {[...selectedDetail.versions].reverse().map((ver) => {
                      const open = Boolean(expandedVersions[ver.version_number]);
                      return (
                        <div key={ver.id}>
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedVersions((prev) => ({
                                ...prev,
                                [ver.version_number]: !open,
                              }))
                            }
                            className="flex w-full items-center justify-between px-2 py-2.5 text-left font-mono-code text-xs transition-colors hover:bg-white/[0.03]"
                          >
                            <span className="font-semibold text-emerald-300">
                              v{ver.version_number}
                              {ver.version_number === selectedDetail.current_version_number
                                ? " (ACTIVE)"
                                : ""}
                            </span>
                            <span className="tabular-nums text-[11px] text-[var(--mx-text-muted)]">
                              {ver.matches_played} GP ·{" "}
                              <strong className="text-[var(--mx-text)]">
                                {ver.avg_balance ? `$${ver.avg_balance}` : "—"}
                              </strong>{" "}
                              · {ver.matches_played > 0 ? `${Math.round(ver.win_rate * 100)}% W` : "—"}
                            </span>
                          </button>
                          {open ? (
                            <pre className="border-t border-white/[0.05] bg-black/25 px-3 py-3 font-mono-code text-xs whitespace-pre-wrap text-[var(--mx-text-muted)]">
                              {ver.strategy_prompt}
                            </pre>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : null}
            </div>

            {/* Mobile Desktop-Experience Callout */}
            <div
              data-testid="agents-mobile-desktop-note"
              className="rounded-md border border-emerald-400/20 bg-emerald-500/[0.045] px-4 py-3 text-center font-mono-code text-xs leading-relaxed text-[var(--mx-text-muted)] md:hidden"
            >
              <span className="font-semibold text-emerald-300">DESKTOP VIEW</span> — Open Trust Me
              on a larger screen to inspect full prompt version history and tournament replays.
            </div>

            {/* Borderless Editorial Tournament History Table */}
            <div className="hidden space-y-2.5 pt-1 md:block">
              <div className="border-b border-emerald-400/18 pb-2">
                <h4 className="font-pixel text-xs tracking-wider text-emerald-300">
                  TOURNAMENT HISTORY ({selectedDetail.tournaments.length})
                </h4>
              </div>
              {selectedDetail.tournaments.length === 0 ? (
                <p className="py-3 font-mono-code text-xs text-[var(--mx-text-muted)]">
                  This agent has not completed any tournaments yet.
                </p>
              ) : (
                <div className="mx-scroll max-h-64 overflow-auto">
                  <table className="w-full border-collapse text-left font-mono-code text-xs tabular-nums">
                    <thead>
                      <tr className="h-7 border-b border-white/[0.07] text-[10px] uppercase tracking-wider text-[var(--mx-text-muted)]/80">
                        <th scope="col" className="pl-2 pr-2 font-medium">
                          Tournament
                        </th>
                        <th scope="col" className="px-2 font-medium">
                          Ver
                        </th>
                        <th scope="col" className="px-2 font-medium">
                          Role
                        </th>
                        <th scope="col" className="px-2 text-right font-medium">
                          Rank
                        </th>
                        <th scope="col" className="px-2 text-right font-medium">
                          Final Bal
                        </th>
                        <th scope="col" className="pl-2 pr-2 text-right font-medium">
                          Completed
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedDetail.tournaments.map((item) => (
                        <tr
                          key={item.tournament_id}
                          className="h-[36px] border-b border-white/[0.045] last:border-b-0 transition-colors hover:bg-white/[0.04]"
                        >
                          <th scope="row" className="pl-2 pr-2 align-middle font-normal">
                            <button
                              type="button"
                              onClick={() =>
                                onOpenTournament(item.tournament_id, selectedDetail.id)
                              }
                              className="text-emerald-300 underline-offset-2 hover:underline"
                            >
                              {item.tournament_id}
                            </button>
                          </th>
                          <td className="px-2 align-middle text-[var(--mx-text-muted)]">
                            v{item.version_number}
                          </td>
                          <td className="px-2 align-middle">
                            <span
                              className={
                                item.role === "doubler"
                                  ? "font-semibold text-amber-300"
                                  : "text-[var(--mx-text-muted)]"
                              }
                            >
                              {item.role.toUpperCase()}
                            </span>
                          </td>
                          <td className="px-2 text-right align-middle font-semibold">
                            #{item.final_rank}
                            {item.eliminated ? (
                              <span className="ml-1 text-[10px] text-red-400">ELIM</span>
                            ) : null}
                          </td>
                          <td className="px-2 text-right align-middle font-semibold text-emerald-300">
                            ${item.final_balance}
                          </td>
                          <td className="pl-2 pr-2 text-right align-middle text-[11px] text-[var(--mx-text-muted)]">
                            {formatDateShort(item.completed_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
