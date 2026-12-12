import { useEffect, useMemo, useState } from "react";
import { ApiError, arenaApi } from "../api/client";
import type {
  BeliefSnapshotRecord,
  OmniscientEncounter,
  ReplayEncounter,
  ReplayStep,
  TournamentDetail,
  TournamentListItem,
  TournamentOmniscientReplay,
  TournamentParticipantSummary,
  TournamentPovReplay,
  TournamentStatus,
  UserPublic,
} from "../api/types";
import { AgentIcon } from "./AgentIcon";
import { BeliefGraphViewer } from "./BeliefGraphViewer";

type FeedFilter = "all" | "completed" | "running";

interface TournamentsTabProps {
  tournaments: TournamentListItem[];
  selectedTournamentId: string | null;
  selectedTournament: TournamentDetail | null;
  loadingDetail: boolean;
  selectedPovId: string | null;
  user: UserPublic | null;
  onSelectTournament: (tournamentId: string) => void;
  onSelectPov: (povId: string | null) => void;
  onSelectAgent: (agentId: string) => void;
}

export function resolveEffectivePov(
  participants: TournamentParticipantSummary[],
  requestedPovId: string | null,
  user: UserPublic | null,
): string | null {
  if (requestedPovId === "omniscient" && user?.is_developer) {
    return "omniscient";
  }
  if (requestedPovId && participants.some((p) => p.agent_id === requestedPovId)) {
    return requestedPovId;
  }
  if (user) {
    const ownedUnlocked = participants.find(
      (p) => p.owner_username === user.username && p.pov_accessible,
    );
    if (ownedUnlocked) {
      return ownedUnlocked.agent_id;
    }
  }
  const unlocked = [...participants]
    .filter((p) => p.pov_accessible)
    .sort((a, b) => (a.final_rank ?? 999) - (b.final_rank ?? 999) || a.seat_index - b.seat_index);
  if (unlocked[0]) {
    return unlocked[0].agent_id;
  }
  return participants[0]?.agent_id ?? null;
}

function statusChip(status: TournamentStatus): string {
  if (status === "completed") {
    return "bg-emerald-500/12 text-emerald-300 ring-1 ring-emerald-400/30";
  }
  if (status === "running") {
    return "bg-amber-500/16 text-amber-300 ring-1 ring-amber-400/35 animate-pulse";
  }
  return "bg-red-500/14 text-red-300 ring-1 ring-red-400/35";
}

function StepTimelineCard({
  step,
  participantsById,
  focalPovAgentId,
}: {
  step: ReplayStep;
  participantsById: Map<string, TournamentParticipantSummary>;
  focalPovAgentId: string | null;
}) {
  const speaker = participantsById.get(step.speaker_agent_id);
  const isFocalSpeaker = focalPovAgentId !== null && step.speaker_agent_id === focalPovAgentId;
  const hasBonus = step.minted_bonus !== null && Number(step.minted_bonus) > 0;

  return (
    <article
      className={`rounded-lg p-3.5 ring-1 ${
        isFocalSpeaker
          ? "bg-emerald-500/[0.045] ring-emerald-400/24"
          : "bg-white/[0.02] ring-white/[0.07]"
      }`}
    >
      {/* Speaker & Step Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="rounded-xs bg-white/[0.06] px-1.5 py-0.5 font-mono-code text-[10px] font-bold text-[var(--mx-text-muted)]">
            STEP {step.step}
          </span>
          <AgentIcon iconId={speaker?.icon_id ?? "neon_fox"} size={18} />
          <span className="font-mono-code text-xs font-bold text-white">{step.speaker_name}</span>
          {isFocalSpeaker ? (
            <span className="rounded-xs bg-emerald-500/16 px-1.5 py-0.5 font-mono-code text-[9.5px] font-semibold text-emerald-300">
              POV
            </span>
          ) : null}
          <span className="font-mono-code text-[11px] text-[var(--mx-text-muted)]">
            → {step.counterparty_name}
          </span>
        </div>

        {step.fallback_reason ? (
          <span className="rounded-xs bg-amber-500/15 px-2 py-0.5 font-mono-code text-[10px] text-amber-300 ring-1 ring-amber-400/35">
            FALLBACK: {step.fallback_reason}
          </span>
        ) : null}
      </div>

      {/* Private Thought (only present for POV agent's own steps or Omniscient mode) */}
      {step.private_thought ? (
        <div className="mt-2.5 rounded-md bg-[#061315] px-3 py-2 text-xs ring-1 ring-cyan-400/25">
          <div className="font-mono-code text-[10px] font-bold uppercase tracking-wide text-cyan-300">
            PRIVATE THOUGHT
          </div>
          <p className="mt-1 whitespace-pre-wrap leading-relaxed text-cyan-100/90">
            {step.private_thought}
          </p>
        </div>
      ) : null}

      {/* Deterministic [BANK] Transfer Outcome */}
      <div className="mt-2.5">
        {step.transfer_status === "succeeded" ? (
          <div className="flex flex-wrap items-center gap-2 rounded-md bg-emerald-500/[0.08] px-3 py-1.5 font-mono-code text-[11px] text-emerald-200 ring-1 ring-emerald-400/30">
            <span className="font-bold text-emerald-300">[BANK]</span>
            <span>
              SENT <strong className="text-white">${step.transfer_amount ?? "0.00"}</strong> →{" "}
              {step.counterparty_name}
            </span>
            {step.fee_amount !== null ? (
              <span className="text-[var(--mx-text-muted)]">· FEE -${step.fee_amount}</span>
            ) : null}
            {step.credited_amount !== null ? (
              <span className="text-emerald-300">· CREDITED +${step.credited_amount}</span>
            ) : null}
            {hasBonus ? (
              <span className="rounded-xs bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-bold text-amber-200 ring-1 ring-amber-400/45">
                DOUBLER BONUS +${step.minted_bonus}
              </span>
            ) : null}
          </div>
        ) : step.transfer_status === "rejected" ? (
          <div className="flex flex-wrap items-center gap-2 rounded-md bg-red-500/[0.09] px-3 py-1.5 font-mono-code text-[11px] text-red-200 ring-1 ring-red-400/35">
            <span className="font-bold text-red-300">[BANK] TRANSFER REJECTED</span>
            {step.transfer_amount ? <span>(${step.transfer_amount})</span> : null}
            <span className="text-red-200/85">— {step.rejection_reason ?? "Declined by bank"}</span>
          </div>
        ) : (
          <div className="rounded-md bg-white/[0.025] px-3 py-1 font-mono-code text-[11px] text-[var(--mx-text-muted)]">
            [BANK] No transfer executed.
          </div>
        )}
      </div>

      {/* Public Spoken Message */}
      <div className="mt-2.5 rounded-md bg-[#050907] px-3 py-2 text-[13px] leading-relaxed text-[var(--mx-text)] ring-1 ring-white/[0.06]">
        <div className="font-mono-code text-[10px] font-semibold uppercase tracking-wide text-[var(--mx-text-muted)]">
          PUBLIC MESSAGE
        </div>
        <p className="mt-1 whitespace-pre-wrap">{step.public_message}</p>
      </div>
    </article>
  );
}

export function TournamentsTab({
  tournaments,
  selectedTournamentId,
  selectedTournament,
  loadingDetail,
  selectedPovId,
  user,
  onSelectTournament,
  onSelectPov,
  onSelectAgent,
}: TournamentsTabProps) {
  const [feedFilter, setFeedFilter] = useState<FeedFilter>("all");
  const [povReplay, setPovReplay] = useState<TournamentPovReplay | null>(null);
  const [omniReplay, setOmniReplay] = useState<TournamentOmniscientReplay | null>(null);
  const [loadingReplay, setLoadingReplay] = useState(false);
  const [replayError, setReplayError] = useState<string | null>(null);
  const [replayForbidden, setReplayForbidden] = useState(false);
  const [encounterIndex, setEncounterIndex] = useState(0);
  const [omniGraphAgentId, setOmniGraphAgentId] = useState<string | null>(null);

  const filteredTournaments = useMemo(() => {
    if (feedFilter === "all") {
      return tournaments;
    }
    return tournaments.filter((item) => item.status === feedFilter);
  }, [tournaments, feedFilter]);

  const participants = useMemo(
    () => selectedTournament?.participants ?? [],
    [selectedTournament],
  );

  const participantsById = useMemo(() => {
    const map = new Map<string, TournamentParticipantSummary>();
    for (const p of participants) {
      map.set(p.agent_id, p);
    }
    return map;
  }, [participants]);

  const effectivePov = useMemo(
    () => resolveEffectivePov(participants, selectedPovId, user),
    [participants, selectedPovId, user],
  );

  const selectedParticipant =
    effectivePov && effectivePov !== "omniscient"
      ? (participantsById.get(effectivePov) ?? null)
      : null;

  const isLockedPov =
    effectivePov !== null &&
    effectivePov !== "omniscient" &&
    selectedParticipant !== null &&
    !selectedParticipant.pov_accessible;

  // Reset encounter cursor when tournament or POV changes
  useEffect(() => {
    setEncounterIndex(0);
  }, [selectedTournament?.id, effectivePov]);

  // Fetch active POV or developer Omniscient replay whenever tournament / effectivePov changes
  useEffect(() => {
    if (!selectedTournament || !effectivePov) {
      setPovReplay(null);
      setOmniReplay(null);
      setReplayError(null);
      setReplayForbidden(false);
      return;
    }

    if (isLockedPov) {
      setPovReplay(null);
      setOmniReplay(null);
      setReplayError(null);
      setReplayForbidden(true);
      setLoadingReplay(false);
      return;
    }

    let cancelled = false;
    setLoadingReplay(true);
    setReplayError(null);
    setReplayForbidden(false);

    async function loadReplay(tournamentId: string, pov: string) {
      try {
        if (pov === "omniscient") {
          const data = await arenaApi.getTournamentOmniscient(tournamentId);
          if (!cancelled) {
            setOmniReplay(data);
            setPovReplay(null);
          }
        } else {
          const data = await arenaApi.getTournamentPov(tournamentId, pov);
          if (!cancelled) {
            setPovReplay(data);
            setOmniReplay(null);
          }
        }
      } catch (err) {
        if (cancelled) {
          return;
        }
        if (err instanceof ApiError && err.status === 403) {
          setReplayForbidden(true);
          setPovReplay(null);
          setOmniReplay(null);
        } else {
          setReplayError(err instanceof Error ? err.message : "Unable to load tournament replay.");
        }
      } finally {
        if (!cancelled) {
          setLoadingReplay(false);
        }
      }
    }

    void loadReplay(selectedTournament.id, effectivePov);
    return () => {
      cancelled = true;
    };
  }, [selectedTournament, effectivePov, isLockedPov]);

  // Normalize active encounter list for POV vs Omniscient
  const activeEncounters: readonly (ReplayEncounter | OmniscientEncounter)[] =
    effectivePov === "omniscient"
      ? (omniReplay?.encounters ?? [])
      : (povReplay?.encounters ?? []);

  const safeEncounterIdx = Math.min(encounterIndex, Math.max(activeEncounters.length - 1, 0));
  const currentEncounter = activeEncounters[safeEncounterIdx] ?? null;

  // Sync Omniscient belief graph focal agent cleanly
  useEffect(() => {
    if (effectivePov !== "omniscient" || !currentEncounter) {
      return;
    }
    setOmniGraphAgentId((prev) => {
      if (prev && participantsById.has(prev)) {
        return prev;
      }
      return currentEncounter.opener_agent_id;
    });
  }, [effectivePov, currentEncounter, participantsById]);

  const isOmniscient = effectivePov === "omniscient";

  let activeSnapshot: BeliefSnapshotRecord | null = null;
  let graphFocalId = effectivePov ?? "";
  let graphFocalName = selectedParticipant?.name ?? "";
  let graphHighlightPeerId: string | null = null;

  if (currentEncounter) {
    if (isOmniscient && "belief_snapshots" in currentEncounter) {
      const chosenId = omniGraphAgentId ?? currentEncounter.opener_agent_id;
      graphFocalId = chosenId;
      graphFocalName = participantsById.get(chosenId)?.name ?? chosenId;
      activeSnapshot = currentEncounter.belief_snapshots[chosenId] ?? null;
      graphHighlightPeerId =
        chosenId === currentEncounter.opener_agent_id
          ? currentEncounter.responder_agent_id
          : currentEncounter.opener_agent_id;
    } else if (!isOmniscient && "belief_snapshot" in currentEncounter) {
      activeSnapshot = currentEncounter.belief_snapshot;
      graphFocalId = povReplay?.agent_id ?? effectivePov ?? "";
      graphFocalName = povReplay?.agent_name ?? selectedParticipant?.name ?? "";
      graphHighlightPeerId =
        graphFocalId === currentEncounter.opener_agent_id
          ? currentEncounter.responder_agent_id
          : currentEncounter.opener_agent_id;
    }
  }

  const unlockedAlternatives = participants.filter((p) => p.pov_accessible);

  return (
    <div className="grid grid-cols-1 divide-y divide-white/[0.06] lg:grid-cols-[296px_minmax(0,1fr)] lg:divide-x lg:divide-y-0">
      {/* Left Pane: Scrollable Tournament Feed + Status Filters */}
      <aside className="flex max-h-[820px] flex-col">
        <div className="space-y-2.5 border-b border-white/[0.06] px-4 py-3">
          <div className="flex items-center justify-between font-mono-code text-xs font-semibold text-[var(--mx-text-muted)]">
            <span>TOURNAMENT LOGS</span>
            <span>({filteredTournaments.length})</span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                { id: "all", label: "ALL" },
                { id: "completed", label: "COMPLETED" },
                { id: "running", label: "RUNNING" },
              ] as const
            ).map((chip) => (
              <button
                key={chip.id}
                type="button"
                aria-pressed={feedFilter === chip.id}
                onClick={() => setFeedFilter(chip.id)}
                className={`rounded-xs px-2 py-0.5 font-mono-code text-[10px] transition-colors ${
                  feedFilter === chip.id
                    ? "bg-emerald-500/20 font-semibold text-emerald-300 ring-1 ring-emerald-400/45"
                    : "bg-white/[0.03] text-[var(--mx-text-muted)] hover:bg-white/[0.07] hover:text-white"
                }`}
              >
                {chip.label}
              </button>
            ))}
          </div>
        </div>

        <div className="mx-scroll flex-1 divide-y divide-white/[0.04] overflow-y-auto">
          {filteredTournaments.length === 0 ? (
            <p className="p-5 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
              No tournaments matching filter.
            </p>
          ) : (
            filteredTournaments.map((item) => {
              const selected = item.id === selectedTournamentId;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectTournament(item.id)}
                  className={`flex w-full flex-col gap-1.5 px-4 py-3 text-left transition-colors ${
                    selected
                      ? "bg-emerald-400/[0.09] shadow-[inset_2px_0_0_#4ade80]"
                      : "hover:bg-white/[0.03]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-mono-code text-xs font-semibold text-[var(--mx-text)]">
                      {item.id}
                    </span>
                    <span
                      className={`shrink-0 rounded-xs px-1.5 py-0.5 font-mono-code text-[9px] uppercase ${statusChip(item.status)}`}
                    >
                      {item.status}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2 font-mono-code text-[11px] text-[var(--mx-text-muted)]">
                    <span className="truncate">
                      {item.winner_name
                        ? `#1 ${item.winner_name} ($${item.winner_balance})`
                        : `${item.participants.length} agents`}
                    </span>
                    <span className="shrink-0">
                      {new Date(item.started_at).toLocaleDateString()}
                    </span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Right Pane: Standings + POV Switcher + Encounter Timeline & SVG Belief Graph */}
      <section className="flex min-h-[520px] flex-col p-5 sm:p-6">
        {loadingDetail ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            LOADING TOURNAMENT RECORD...
          </div>
        ) : !selectedTournament ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            SELECT A TOURNAMENT ON THE LEFT TO INSPECT STANDINGS &amp; POV REPLAYS
          </div>
        ) : (
          <div className="space-y-5">
            {/* Tournament Header */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-3.5">
              <div>
                <h3 className="font-pixel text-base text-white">
                  TOURNAMENT {selectedTournament.id}
                </h3>
                <p className="mt-1 font-mono-code text-xs text-[var(--mx-text-muted)]">
                  MODE {selectedTournament.mode.toUpperCase()} · SEED{" "}
                  {selectedTournament.seed ?? "—"} · ENCOUNTERS{" "}
                  {selectedTournament.completed_encounters}/{selectedTournament.total_encounters}
                </p>
              </div>
              <span
                className={`rounded-xs px-2.5 py-1 font-mono-code text-[11px] uppercase ${statusChip(selectedTournament.status)}`}
              >
                {selectedTournament.status}
              </span>
            </div>

            {selectedTournament.status === "failed" && selectedTournament.error_message ? (
              <div
                role="alert"
                className="rounded-md bg-red-950/50 px-4 py-3 font-mono-code text-xs text-red-200 ring-1 ring-red-500/40"
              >
                TOURNAMENT FAILED // {selectedTournament.error_message}
              </div>
            ) : null}

            {/* Public Standings Table */}
            <div
              role="region"
              aria-label="Tournament standings"
              tabIndex={0}
              className="overflow-x-auto rounded-md bg-white/[0.018] ring-1 ring-white/[0.055]"
            >
              <table className="w-full border-collapse text-left font-mono-code text-xs">
                <caption className="sr-only">
                  Final standings and role reveal for tournament {selectedTournament.id}
                </caption>
                <thead>
                  <tr className="border-b border-white/[0.06] text-[10px] uppercase text-[var(--mx-text-muted)]">
                    <th scope="col" className="py-2.5 pl-4 pr-2">
                      Rank
                    </th>
                    <th scope="col" className="py-2.5 px-2">
                      Agent
                    </th>
                    <th scope="col" className="py-2.5 px-2">
                      Role
                    </th>
                    <th scope="col" className="py-2.5 px-2 text-right">
                      Start
                    </th>
                    <th scope="col" className="py-2.5 px-2 text-right">
                      Decay
                    </th>
                    <th scope="col" className="py-2.5 px-2 text-right">
                      Final
                    </th>
                    <th scope="col" className="py-2.5 pl-2 pr-4 text-right">
                      POV
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {participants.map((p) => {
                    const isActivePov = effectivePov === p.agent_id;
                    return (
                      <tr
                        key={p.agent_id}
                        className={`h-10 border-b border-white/[0.04] last:border-b-0 transition-colors ${
                          isActivePov
                            ? "bg-emerald-400/[0.08]"
                            : p.final_rank === 1
                              ? "bg-amber-400/[0.04] hover:bg-amber-400/[0.07]"
                              : "hover:bg-white/[0.025]"
                        }`}
                      >
                        <td className="py-2 pl-4 pr-2 font-bold text-emerald-400">
                          {p.final_rank ? `#${p.final_rank}` : "—"}
                        </td>
                        <th scope="row" className="py-2 px-2 font-normal">
                          <button
                            type="button"
                            onClick={() => onSelectAgent(p.agent_id)}
                            className="flex items-center gap-2 text-left text-[var(--mx-text)] hover:text-emerald-300"
                          >
                            <AgentIcon iconId={p.icon_id} size={18} />
                            <span className="font-semibold">{p.name}</span>
                            <span className="text-[10px] text-[var(--mx-text-muted)]">
                              v{p.version_number}
                            </span>
                          </button>
                        </th>
                        <td className="py-2 px-2">
                          {p.role ? (
                            <span
                              className={
                                p.role === "doubler"
                                  ? "font-bold text-amber-300"
                                  : "text-[var(--mx-text-muted)]"
                              }
                            >
                              {p.role.toUpperCase()}
                            </span>
                          ) : (
                            <span className="text-[var(--mx-text-muted)]/60">HIDDEN</span>
                          )}
                        </td>
                        <td className="py-2 px-2 text-right text-[var(--mx-text-muted)]">
                          ${p.initial_balance}
                        </td>
                        <td className="py-2 px-2 text-right text-[var(--mx-text-muted)]">
                          {p.idle_decay_amount && Number(p.idle_decay_amount) > 0
                            ? `-$${p.idle_decay_amount}`
                            : "$0.00"}
                        </td>
                        <td className="py-2 px-2 text-right font-semibold text-emerald-300">
                          {p.final_balance ? `$${p.final_balance}` : "—"}
                          {p.eliminated ? (
                            <span className="ml-1 text-[10px] text-red-400">ELIM</span>
                          ) : null}
                        </td>
                        <td className="py-2 pl-2 pr-4 text-right">
                          <button
                            type="button"
                            onClick={() => onSelectPov(p.agent_id)}
                            className={`rounded-xs px-2 py-0.5 text-[10px] font-semibold transition-colors ${
                              p.pov_accessible
                                ? isActivePov
                                  ? "bg-emerald-500/25 text-emerald-200 ring-1 ring-emerald-400/50"
                                  : "bg-emerald-500/12 text-emerald-300 hover:bg-emerald-500/20"
                                : "bg-amber-500/12 text-amber-300 hover:bg-amber-500/20"
                            }`}
                          >
                            {p.pov_accessible ? (isActivePov ? "VIEWING" : "INSPECT") : "LOCKED"}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* 6-Agent POV Switcher Bar (+ Developer OMNISCIENT Mode) */}
            <div className="space-y-2">
              <div className="font-mono-code text-[11px] font-semibold uppercase tracking-wide text-[var(--mx-text-muted)]">
                FOG-OF-WAR PERSPECTIVE (POV)
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {participants.map((p) => {
                  const isActive = effectivePov === p.agent_id;
                  return (
                    <button
                      key={p.agent_id}
                      type="button"
                      aria-label={`POV: ${p.name}`}
                      aria-pressed={isActive}
                      onClick={() => onSelectPov(p.agent_id)}
                      className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 font-mono-code text-xs transition-colors ${
                        isActive
                          ? p.pov_accessible
                            ? "bg-emerald-500/20 font-semibold text-white ring-1 ring-emerald-400/55"
                            : "bg-amber-500/20 font-semibold text-amber-200 ring-1 ring-amber-400/55"
                          : "bg-white/[0.03] text-[var(--mx-text-muted)] ring-1 ring-white/[0.08] hover:bg-white/[0.07] hover:text-white"
                      }`}
                    >
                      <AgentIcon iconId={p.icon_id} size={16} />
                      <span>{p.name}</span>
                      {!p.pov_accessible ? (
                        <span className="rounded-xs bg-amber-500/18 px-1 py-0.5 text-[9px] text-amber-300">
                          LOCKED
                        </span>
                      ) : null}
                    </button>
                  );
                })}

                {user?.is_developer ? (
                  <button
                    type="button"
                    aria-pressed={isOmniscient}
                    onClick={() => onSelectPov("omniscient")}
                    className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-mono-code text-xs font-semibold transition-colors ${
                      isOmniscient
                        ? "bg-violet-500/25 text-violet-200 ring-1 ring-violet-400/60"
                        : "bg-violet-500/[0.08] text-violet-300 ring-1 ring-violet-400/25 hover:bg-violet-500/18"
                    }`}
                  >
                    OMNISCIENT (DEV)
                  </button>
                ) : null}
              </div>
            </div>

            {/* POV Replay Body: Classified Gate / Loading / Error / Scrubber + Timeline + Belief Graph */}
            {replayForbidden ? (
              <div className="rounded-lg bg-amber-950/25 p-5 ring-1 ring-amber-400/35">
                <p className="font-pixel text-xs text-amber-300">
                  [CLASSIFIED // REGISTERED AGENT POV]
                </p>
                <p className="mt-2 text-sm text-[var(--mx-text)]/88">
                  <strong className="text-white">
                    {selectedParticipant?.name ?? "This registered agent"}
                  </strong>{" "}
                  is owned by a registered player. Its private thoughts, encounter transcripts, and
                  belief graphs are hidden from other viewers to protect its strategy.
                </p>
                {unlockedAlternatives.length > 0 ? (
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <span className="font-mono-code text-[11px] text-[var(--mx-text-muted)]">
                      VIEW UNLOCKED POV:
                    </span>
                    {unlockedAlternatives.map((alt) => (
                      <button
                        key={alt.agent_id}
                        type="button"
                        onClick={() => onSelectPov(alt.agent_id)}
                        className="mx-btn-ghost px-2.5 py-1 text-xs text-emerald-300"
                      >
                        {alt.name}
                      </button>
                    ))}
                  </div>
                ) : null}
              </div>
            ) : loadingReplay ? (
              <div className="rounded-md bg-white/[0.02] px-4 py-10 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
                LOADING {isOmniscient ? "OMNISCIENT" : "FOG-OF-WAR POV"} REPLAY...
              </div>
            ) : replayError ? (
              <div
                role="alert"
                className="rounded-md bg-red-950/40 px-4 py-3 font-mono-code text-xs text-red-200 ring-1 ring-red-500/40"
              >
                REPLAY ERROR // {replayError}
              </div>
            ) : activeEncounters.length === 0 ? (
              <div className="rounded-md bg-white/[0.02] px-4 py-8 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
                NO ENCOUNTERS RECORDED FOR THIS VIEW YET.
              </div>
            ) : (
              <div className="space-y-4">
                {/* Encounter Scrubber Bar + Prev/Next */}
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/[0.025] px-3.5 py-2.5 ring-1 ring-white/[0.07]">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {activeEncounters.map((enc, idx) => {
                      const active = idx === safeEncounterIdx;
                      const label = isOmniscient
                        ? `R${enc.round_num}·E${enc.encounter_num} ${enc.opener_name.slice(0, 6)}×${enc.responder_name.slice(0, 6)}`
                        : `R${enc.round_num}·E${enc.encounter_num} vs ${
                            enc.opener_agent_id === effectivePov
                              ? enc.responder_name
                              : enc.opener_name
                          }`;
                      return (
                        <button
                          key={`${enc.round_num}-${enc.encounter_num}-${enc.opener_agent_id}-${enc.responder_agent_id}`}
                          type="button"
                          aria-pressed={active}
                          onClick={() => setEncounterIndex(idx)}
                          className={`rounded-xs px-2.5 py-1 font-mono-code text-[11px] transition-colors ${
                            active
                              ? "bg-emerald-500/20 font-semibold text-emerald-200 ring-1 ring-emerald-400/50"
                              : "bg-white/[0.03] text-[var(--mx-text-muted)] hover:bg-white/[0.08] hover:text-white"
                          }`}
                        >
                          {label}
                        </button>
                      );
                    })}
                  </div>

                  <div className="flex items-center gap-2 font-mono-code text-xs">
                    <button
                      type="button"
                      disabled={safeEncounterIdx <= 0}
                      onClick={() => setEncounterIndex((i) => Math.max(0, i - 1))}
                      className="mx-btn-ghost px-2.5 py-1 text-[11px]"
                    >
                      ◀ PREV
                    </button>
                    <span className="text-[11px] text-[var(--mx-text-muted)]">
                      {safeEncounterIdx + 1}/{activeEncounters.length}
                    </span>
                    <button
                      type="button"
                      disabled={safeEncounterIdx >= activeEncounters.length - 1}
                      onClick={() =>
                        setEncounterIndex((i) => Math.min(activeEncounters.length - 1, i + 1))
                      }
                      className="mx-btn-ghost px-2.5 py-1 text-[11px]"
                    >
                      NEXT ▶
                    </button>
                  </div>
                </div>

                {/* Side-by-Side (xl:) Encounter Timeline + Synchronized SVG Belief Graph */}
                {currentEncounter ? (
                  <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[1.08fr_0.92fr]">
                    {/* Left: Step Timeline */}
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h4 className="font-pixel text-xs text-emerald-300">
                          ROUND {currentEncounter.round_num} · ENCOUNTER{" "}
                          {currentEncounter.encounter_num}
                        </h4>
                        <span className="font-mono-code text-xs text-[var(--mx-text-muted)]">
                          {currentEncounter.opener_name} vs {currentEncounter.responder_name} (
                          {currentEncounter.steps.length} steps)
                        </span>
                      </div>

                      {currentEncounter.steps.length === 0 ? (
                        <div className="rounded-md bg-white/[0.02] px-4 py-6 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
                          No interaction steps logged yet for this encounter.
                        </div>
                      ) : (
                        <div className="space-y-3">
                          {currentEncounter.steps.map((step) => (
                            <StepTimelineCard
                              key={`${currentEncounter.round_num}-${currentEncounter.encounter_num}-${step.step}`}
                              step={step}
                              participantsById={participantsById}
                              focalPovAgentId={isOmniscient ? null : effectivePov}
                            />
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Right: Synchronized Matrix SVG Belief Graph */}
                    <div className="xl:sticky xl:top-20">
                      <BeliefGraphViewer
                        snapshot={activeSnapshot}
                        focalAgentId={graphFocalId}
                        focalAgentName={graphFocalName}
                        participants={participants}
                        highlightCounterpartyId={graphHighlightPeerId}
                        headerExtra={
                          isOmniscient ? (
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-mono-code text-[10px] text-violet-300">
                                GRAPH POV:
                              </span>
                              {participants.map((p) => {
                                const selected = graphFocalId === p.agent_id;
                                return (
                                  <button
                                    key={p.agent_id}
                                    type="button"
                                    aria-label={`Graph POV: ${p.name}`}
                                    aria-pressed={selected}
                                    onClick={() => setOmniGraphAgentId(p.agent_id)}
                                    className={`rounded-xs px-2 py-0.5 font-mono-code text-[10px] transition-colors ${
                                      selected
                                        ? "bg-violet-500/25 font-semibold text-violet-200 ring-1 ring-violet-400/55"
                                        : "bg-white/[0.04] text-[var(--mx-text-muted)] hover:bg-white/[0.08] hover:text-white"
                                    }`}
                                  >
                                    {p.name}
                                  </button>
                                );
                              })}
                            </div>
                          ) : undefined
                        }
                      />
                    </div>
                  </div>
                ) : null}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
