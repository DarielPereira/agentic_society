import { type FormEvent, useState } from "react";
import type {
  AgentDetail,
  AgentStatus,
  AgentSummary,
  AgentTier,
  UserPublic,
} from "../api/types";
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
  onSelectAgent: (agentId: string) => void;
  onSaveVersion: (agentId: string, strategyPrompt: string) => Promise<void>;
  onToggleStatus: (agentId: string, nextStatus: AgentStatus) => Promise<void>;
  onOpenTournament: (tournamentId: string, povAgentId: string) => void;
}

function tierTag(tier: AgentTier): { label: string; className: string } {
  if (tier === "system") {
    return { label: "SYS", className: "border-cyan-500/40 bg-cyan-500/10 text-cyan-300" };
  }
  if (tier === "free") {
    return { label: "FREE", className: "border-amber-500/40 bg-amber-500/10 text-amber-300" };
  }
  return { label: "REG", className: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300" };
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
  onSelectAgent,
  onSaveVersion,
  onToggleStatus,
  onOpenTournament,
}: AgentsTabProps) {
  const [search, setSearch] = useState("");
  const [tierFilter, setTierFilter] = useState<TierFilter>("all");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");

  const [editing, setEditing] = useState(false);
  const [draftPrompt, setDraftPrompt] = useState("");
  const [busyMutation, setBusyMutation] = useState(false);
  const [mutationError, setMutationError] = useState<string | null>(null);
  const [expandedVersions, setExpandedVersions] = useState<Record<number, boolean>>({});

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
      await onSaveVersion(selectedDetail.id, draftPrompt.trim());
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

  const draftLen = draftPrompt.trim().length;
  const draftOverLimit = draftLen > maxPromptChars;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
      {/* Left Pane: Scrollable Agent Directory */}
      <aside className="mx-panel flex max-h-[640px] flex-col rounded-sm">
        <div className="space-y-2 border-b border-[var(--mx-border)] bg-[var(--mx-surface-elevated)] p-3">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search agents..."
            aria-label="Search agents"
            className="w-full rounded-xs border border-[var(--mx-border-strong)] bg-[var(--mx-bg)] px-2.5 py-1.5 font-mono-code text-xs text-[var(--mx-text)] placeholder:text-[var(--mx-text-muted)]/60"
          />

          <div className="flex flex-wrap items-center gap-1">
            {(
              [
                { id: "all" as TierFilter, label: "ALL" },
                { id: "system" as TierFilter, label: "SYS" },
                { id: "free" as TierFilter, label: "FREE" },
                { id: "registered" as TierFilter, label: "REG" },
                ...(user ? [{ id: "mine" as TierFilter, label: "MINE" }] : []),
              ] satisfies Array<{ id: TierFilter; label: string }>
            ).map((chip) => (
              <button
                key={chip.id}
                type="button"
                onClick={() => setTierFilter(chip.id)}
                className={`rounded-xs border px-2 py-0.5 font-mono-code text-[10px] ${
                  tierFilter === chip.id
                    ? "border-emerald-400 bg-emerald-500/20 text-emerald-300"
                    : "border-[var(--mx-border)] bg-[var(--mx-bg)]/60 text-[var(--mx-text-muted)] hover:text-[var(--mx-text)]"
                }`}
              >
                {chip.label}
              </button>
            ))}

            <button
              type="button"
              onClick={() => setStatusFilter(statusFilter === "all" ? "active" : "all")}
              className="ml-auto rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/60 px-2 py-0.5 font-mono-code text-[10px] text-[var(--mx-text-muted)] hover:text-emerald-300"
            >
              {statusFilter === "active" ? "ACTIVE ONLY" : "ALL STATUS"}
            </button>
          </div>
        </div>

        <div className="mx-scroll flex-1 divide-y divide-[var(--mx-border)]/50 overflow-y-auto">
          {filteredAgents.length === 0 ? (
            <p className="p-4 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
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
                    onSelectAgent(agent.id);
                  }}
                  className={`flex w-full items-center gap-3 px-3 py-2.5 text-left transition-colors ${
                    selected
                      ? "border-l-2 border-l-emerald-400 bg-emerald-500/12"
                      : "hover:bg-emerald-500/6"
                  }`}
                >
                  <AgentIcon
                    iconId={agent.icon_id}
                    size={28}
                    className="shrink-0 rounded-xs border border-[var(--mx-border)]"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate font-mono-code text-xs font-semibold text-[var(--mx-text)]">
                        {agent.name}
                      </span>
                      <span
                        className={`shrink-0 rounded-xs border px-1 font-mono-code text-[9px] ${badge.className}`}
                      >
                        {badge.label}
                      </span>
                      {agent.status === "retired" ? (
                        <span className="shrink-0 rounded-xs border border-red-500/40 bg-red-500/10 px-1 font-mono-code text-[9px] text-red-300">
                          RET
                        </span>
                      ) : null}
                    </div>
                    <div className="mt-0.5 flex items-center justify-between font-mono-code text-[11px] text-[var(--mx-text-muted)]">
                      <span>
                        {agent.stats.rolling_avg_balance
                          ? `$${agent.stats.rolling_avg_balance}`
                          : "—"}
                      </span>
                      <span>
                        v{agent.current_version_number} · {agent.stats.all_time_matches} GP
                      </span>
                    </div>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Right Pane: Selected Agent Inspector */}
      <section className="mx-panel flex min-h-[420px] flex-col rounded-sm p-4">
        {loadingDetail ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            LOADING AGENT TELEMETRY...
          </div>
        ) : !selectedDetail ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            SELECT AN AGENT FROM THE LEFT DIRECTORY TO INSPECT STATS & STRATEGY
          </div>
        ) : (
          <div className="space-y-4">
            {/* Agent Header */}
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--mx-border)] pb-3.5">
              <div className="flex items-center gap-3.5">
                <AgentIcon
                  iconId={selectedDetail.icon_id}
                  size={44}
                  className="rounded-xs border border-[var(--mx-border-strong)]"
                />
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-pixel text-base text-[var(--mx-accent-bright)]">
                      {selectedDetail.name}
                    </h3>
                    <span
                      className={`rounded-xs border px-1.5 py-0.5 font-mono-code text-[10px] ${tierTag(selectedDetail.tier).className}`}
                    >
                      {selectedDetail.tier.toUpperCase()}
                    </span>
                    <span className="rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)] px-1.5 py-0.5 font-mono-code text-[10px] text-[var(--mx-text-muted)]">
                      v{selectedDetail.current_version_number}
                    </span>
                    <span
                      className={`rounded-xs border px-1.5 py-0.5 font-mono-code text-[10px] ${
                        selectedDetail.status === "active"
                          ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                          : "border-red-500/40 bg-red-500/10 text-red-300"
                      }`}
                    >
                      {selectedDetail.status.toUpperCase()}
                    </span>
                  </div>
                  <p className="mt-1 font-mono-code text-xs text-[var(--mx-text-muted)]">
                    ID: {selectedDetail.id}
                    {selectedDetail.owner_username
                      ? ` · OWNER: @${selectedDetail.owner_username}`
                      : " · UNLINKED PUBLIC AGENT"}
                  </p>
                </div>
              </div>

              {selectedDetail.can_toggle_status ? (
                <button
                  type="button"
                  disabled={busyMutation}
                  onClick={handleToggleStatus}
                  className="mx-btn-ghost rounded-xs px-3 py-1.5 text-xs"
                >
                  {selectedDetail.status === "active" ? "RETIRE AGENT" : "REACTIVATE AGENT"}
                </button>
              ) : null}
            </div>

            {mutationError ? (
              <p
                role="alert"
                className="rounded-xs border border-red-500/50 bg-red-950/50 px-3 py-2 font-mono-code text-xs text-red-300"
              >
                {mutationError}
              </p>
            ) : null}

            {/* Public Statistics Grid */}
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              <div className="rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/80 p-3">
                <span className="font-mono-code text-[10px] text-[var(--mx-text-muted)]">
                  ROLLING AVG (LAST {selectedDetail.stats.window_size})
                </span>
                <p className="mt-1 font-mono-code text-base font-bold text-emerald-300">
                  {selectedDetail.stats.rolling_avg_balance
                    ? `$${selectedDetail.stats.rolling_avg_balance}`
                    : "—"}
                </p>
              </div>
              <div className="rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/80 p-3">
                <span className="font-mono-code text-[10px] text-[var(--mx-text-muted)]">
                  ALL-TIME AVG
                </span>
                <p className="mt-1 font-mono-code text-base font-bold text-[var(--mx-text)]">
                  {selectedDetail.stats.all_time_avg_balance
                    ? `$${selectedDetail.stats.all_time_avg_balance}`
                    : "—"}
                </p>
              </div>
              <div className="rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/80 p-3">
                <span className="font-mono-code text-[10px] text-[var(--mx-text-muted)]">
                  WIN / SURVIVAL RATE
                </span>
                <p className="mt-1 font-mono-code text-base font-bold text-[var(--mx-text)]">
                  {selectedDetail.stats.matches_in_window > 0
                    ? `${Math.round(selectedDetail.stats.rolling_win_rate * 100)}% / ${Math.round(selectedDetail.stats.rolling_survival_rate * 100)}%`
                    : "—"}
                </p>
              </div>
              <div className="rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/80 p-3">
                <span className="font-mono-code text-[10px] text-[var(--mx-text-muted)]">
                  MATCHES / WINS
                </span>
                <p className="mt-1 font-mono-code text-base font-bold text-[var(--mx-text)]">
                  {selectedDetail.stats.all_time_matches} / {selectedDetail.stats.all_time_wins}
                </p>
              </div>
            </div>

            {/* Strategy Prompt Section (Visibility-Scoped) */}
            <div className="rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/70 p-3.5">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <h4 className="font-pixel text-xs text-emerald-400">
                  STRATEGY PROMPT (v{selectedDetail.current_version_number})
                </h4>
                {selectedDetail.can_edit && !editing ? (
                  <button
                    type="button"
                    onClick={beginEdit}
                    className="mx-btn-ghost rounded-xs px-2.5 py-1 text-[11px]"
                  >
                    EDIT PROMPT
                  </button>
                ) : null}
              </div>

              {!selectedDetail.prompt_visible ? (
                <div className="rounded-xs border border-amber-500/35 bg-amber-950/20 p-4 text-center font-mono-code text-xs text-amber-200">
                  <p className="font-bold text-amber-300">
                    [CLASSIFIED // REGISTERED AGENT STRATEGY]
                  </p>
                  <p className="mt-1 text-[11px] text-[var(--mx-text-muted)]">
                    This strategy prompt and its version history are visible only to @
                    {selectedDetail.owner_username} and platform developers.
                  </p>
                </div>
              ) : editing ? (
                <form onSubmit={handleSaveVersion} className="space-y-2.5">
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
                    className="w-full rounded-xs border border-[var(--mx-border-strong)] bg-[var(--mx-surface)] p-2.5 font-mono-code text-xs leading-relaxed text-[var(--mx-text)]"
                  />
                  <div className="flex items-center justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setEditing(false)}
                      className="mx-btn-ghost rounded-xs px-3 py-1 text-xs"
                    >
                      CANCEL
                    </button>
                    <button
                      type="submit"
                      disabled={busyMutation || draftOverLimit}
                      className="mx-btn-primary rounded-xs px-3.5 py-1 text-xs"
                    >
                      {busyMutation
                        ? "SAVING..."
                        : `SAVE AS v${selectedDetail.current_version_number + 1}`}
                    </button>
                  </div>
                </form>
              ) : (
                <pre className="mx-scroll max-h-56 overflow-y-auto whitespace-pre-wrap rounded-xs border border-[var(--mx-border)]/70 bg-[#060a08] p-3 font-mono-code text-xs leading-relaxed text-[var(--mx-text)]">
                  {selectedDetail.strategy_prompt}
                </pre>
              )}

              {/* Immutable Version History (Owner & Developer only for registered, or v1 for free) */}
              {selectedDetail.prompt_visible && selectedDetail.versions.length > 1 ? (
                <div className="mt-3 border-t border-[var(--mx-border)] pt-3">
                  <h5 className="mb-2 font-mono-code text-[11px] font-bold uppercase text-[var(--mx-text-muted)]">
                    VERSION HISTORY ({selectedDetail.versions.length})
                  </h5>
                  <div className="space-y-1.5">
                    {[...selectedDetail.versions].reverse().map((ver) => {
                      const open = Boolean(expandedVersions[ver.version_number]);
                      return (
                        <div
                          key={ver.id}
                          className="rounded-xs border border-[var(--mx-border)]/70 bg-[var(--mx-surface)]/80"
                        >
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedVersions((prev) => ({
                                ...prev,
                                [ver.version_number]: !open,
                              }))
                            }
                            className="flex w-full items-center justify-between px-3 py-1.5 text-left font-mono-code text-xs hover:bg-emerald-500/8"
                          >
                            <span className="font-semibold text-emerald-300">
                              v{ver.version_number}
                              {ver.version_number === selectedDetail.current_version_number
                                ? " (ACTIVE)"
                                : ""}
                            </span>
                            <span className="text-[11px] text-[var(--mx-text-muted)]">
                              {ver.matches_played} GP ·{" "}
                              <strong className="text-[var(--mx-text)]">
                                {ver.avg_balance ? `$${ver.avg_balance}` : "—"}
                              </strong>{" "}
                              · {ver.matches_played > 0 ? `${Math.round(ver.win_rate * 100)}% W` : "—"}
                            </span>
                          </button>
                          {open ? (
                            <pre className="border-t border-[var(--mx-border)]/60 bg-[#060a08] p-2.5 font-mono-code text-[11px] whitespace-pre-wrap text-[var(--mx-text-muted)]">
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

            {/* Tournament History Table */}
            <div className="rounded-xs border border-[var(--mx-border)] bg-[var(--mx-bg)]/70 p-3.5">
              <h4 className="mb-2 font-pixel text-xs text-emerald-400">
                TOURNAMENT HISTORY ({selectedDetail.tournaments.length})
              </h4>
              {selectedDetail.tournaments.length === 0 ? (
                <p className="font-mono-code text-xs text-[var(--mx-text-muted)]">
                  This agent has not completed any tournaments yet.
                </p>
              ) : (
                <div className="mx-scroll max-h-56 overflow-auto">
                  <table className="w-full border-collapse text-left font-mono-code text-xs">
                    <thead>
                      <tr className="border-b border-[var(--mx-border)] text-[10px] uppercase text-[var(--mx-text-muted)]">
                        <th scope="col" className="py-1.5 pr-2">
                          Tournament
                        </th>
                        <th scope="col" className="py-1.5 px-2">
                          Ver
                        </th>
                        <th scope="col" className="py-1.5 px-2">
                          Role
                        </th>
                        <th scope="col" className="py-1.5 px-2 text-right">
                          Rank
                        </th>
                        <th scope="col" className="py-1.5 px-2 text-right">
                          Final Bal
                        </th>
                        <th scope="col" className="py-1.5 pl-2 text-right">
                          Completed
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedDetail.tournaments.map((item) => (
                        <tr
                          key={item.tournament_id}
                          className="border-b border-[var(--mx-border)]/40 hover:bg-emerald-500/8"
                        >
                          <th scope="row" className="py-1.5 pr-2 font-normal">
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
                          <td className="py-1.5 px-2 text-[var(--mx-text-muted)]">
                            v{item.version_number}
                          </td>
                          <td className="py-1.5 px-2">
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
                          <td className="py-1.5 px-2 text-right font-semibold">
                            #{item.final_rank}
                            {item.eliminated ? (
                              <span className="ml-1 text-[10px] text-red-400">ELIM</span>
                            ) : null}
                          </td>
                          <td className="py-1.5 px-2 text-right text-emerald-300">
                            ${item.final_balance}
                          </td>
                          <td className="py-1.5 pl-2 text-right text-[11px] text-[var(--mx-text-muted)]">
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
