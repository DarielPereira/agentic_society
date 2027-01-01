import { useEffect, useMemo, useRef, useState } from "react";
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
import { buildParticipantColorMap } from "../lib/agentColors";
import { AgentIcon } from "./AgentIcon";
import { BalanceHistoryChart } from "./BalanceHistoryChart";
import { BeliefGraphViewer } from "./BeliefGraphViewer";
import { LiveTournamentProgress } from "./LiveTournamentProgress";

type FeedFilter = "all" | "completed" | "running";
type OverviewView = "scoreboard" | "chart";

interface TournamentsTabProps {
  tournaments: TournamentListItem[];
  selectedTournamentId: string | null;
  selectedTournament: TournamentDetail | null;
  loadingDetail: boolean;
  selectedPovId: string | null;
  user: UserPublic | null;
  mobileDetailRequestSeq?: number | undefined;
  mobileListResetSeq?: number | undefined;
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

function statusChip(status: TournamentStatus): string {
  if (status === "completed") {
    return "bg-emerald-500/12 text-emerald-300";
  }
  if (status === "running") {
    return "bg-amber-500/16 text-amber-300 animate-pulse";
  }
  return "bg-red-500/14 text-red-300";
}

function StepTimelineCard({
  step,
  participantsById,
  colorByAgentId,
  focalPovAgentId,
  expanded,
  onToggle,
}: {
  step: ReplayStep;
  participantsById: Map<string, TournamentParticipantSummary>;
  colorByAgentId: Map<string, string>;
  focalPovAgentId: string | null;
  expanded: boolean;
  onToggle: () => void;
}) {
  const speaker = participantsById.get(step.speaker_agent_id);
  const speakerColor = colorByAgentId.get(step.speaker_agent_id);
  const isFocalSpeaker = focalPovAgentId !== null && step.speaker_agent_id === focalPovAgentId;
  const hasBonus = step.minted_bonus !== null && Number(step.minted_bonus) > 0;

  return (
    <article className="min-w-0 overflow-hidden border-b border-white/[0.06] last:border-b-0">
      <div
        className={`border-l-2 transition-colors ${
          expanded
            ? isFocalSpeaker
              ? "bg-emerald-500/[0.025]"
              : "bg-white/[0.018]"
            : "hover:bg-white/[0.025]"
        }`}
        style={{
          borderLeftColor: speakerColor
            ? expanded
              ? speakerColor
              : `${speakerColor}99`
            : isFocalSpeaker
              ? "rgba(74, 222, 128, 0.7)"
              : "rgba(255, 255, 255, 0.14)",
        }}
      >
        {/* Compact Click-to-Expand Summary Row */}
        <button
          type="button"
          aria-expanded={expanded}
          aria-label={`Step ${step.step}: ${step.speaker_name} to ${step.counterparty_name}`}
          onClick={onToggle}
          className="flex w-full min-w-0 flex-col gap-1 px-3 py-2.5 text-left"
        >
          <div className="flex w-full flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2">
              <span
                aria-hidden="true"
                className="font-mono-code text-[11px] text-[var(--mx-text-muted)]"
              >
                {expanded ? "▾" : "▸"}
              </span>
              <span className="shrink-0 font-mono-code text-[10px] font-bold tracking-wider text-[var(--mx-text-muted)]">
                STEP {step.step}
              </span>
              {speakerColor ? (
                <span
                  aria-hidden="true"
                  className="h-2 w-2 shrink-0 rounded-full"
                  style={{ backgroundColor: speakerColor }}
                />
              ) : null}
              <AgentIcon iconId={speaker?.icon_id ?? "neon_fox"} size={16} className="shrink-0" />
              <span className="truncate font-mono-code text-xs font-bold text-white">
                {step.speaker_name}
              </span>
              {isFocalSpeaker ? (
                <span className="shrink-0 rounded-xs bg-emerald-500/16 px-1.5 py-0.5 font-mono-code text-[9px] font-semibold leading-none text-emerald-300">
                  POV
                </span>
              ) : null}
              <span className="truncate font-mono-code text-[11px] text-[var(--mx-text-muted)]">
                → {step.counterparty_name}
              </span>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-1.5 font-mono-code text-[10px] tabular-nums">
              {step.private_thought && !expanded ? (
                <span className="rounded-xs bg-cyan-500/12 px-1.5 py-0.5 font-semibold leading-none text-cyan-300">
                  THOUGHT
                </span>
              ) : null}
              {step.transfer_status === "succeeded" ? (
                <span className="rounded-xs bg-emerald-500/14 px-1.5 py-0.5 font-semibold leading-none text-emerald-300">
                  SENT ${step.transfer_amount ?? "0.00"}
                </span>
              ) : step.transfer_status === "rejected" ? (
                <span className="rounded-xs bg-red-500/16 px-1.5 py-0.5 font-semibold leading-none text-red-300">
                  REJECTED
                </span>
              ) : null}
              {hasBonus ? (
                <span className="rounded-xs bg-amber-500/18 px-1.5 py-0.5 font-bold leading-none text-amber-200">
                  2× +${step.minted_bonus}
                </span>
              ) : null}
              {step.fallback_reason ? (
                <span className="rounded-xs bg-amber-500/15 px-1.5 py-0.5 leading-none text-amber-300">
                  FALLBACK
                </span>
              ) : null}
            </div>
          </div>

          {!expanded ? (
            <p className="w-full min-w-0 truncate pl-5 text-xs text-[var(--mx-text-muted)]/90">
              {step.public_message}
            </p>
          ) : null}
        </button>

        {/* Expanded Detail Body */}
        {expanded ? (
          <div className="space-y-2.5 px-3.5 pb-3.5 pt-0.5">
            {step.fallback_reason ? (
              <div className="font-mono-code text-[10.5px] text-amber-300">
                FALLBACK: {step.fallback_reason}
              </div>
            ) : null}

            {/* Private Thought (only present for POV agent's own steps or Omniscient mode) */}
            {step.private_thought ? (
              <div className="border-l-2 border-cyan-400/45 bg-cyan-950/20 px-3 py-2 text-xs">
                <div className="font-mono-code text-[9.5px] font-bold uppercase tracking-wider text-cyan-300/90">
                  PRIVATE THOUGHT
                </div>
                <p className="mt-1 whitespace-pre-wrap leading-relaxed text-cyan-100/85">
                  {step.private_thought}
                </p>
              </div>
            ) : null}

            {/* Deterministic [BANK] Transfer Outcome */}
            <div>
              {step.transfer_status === "succeeded" ? (
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 bg-emerald-500/[0.06] px-2.5 py-1 font-mono-code text-[11px] tabular-nums text-emerald-200">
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
                    <span className="rounded-xs bg-amber-500/18 px-1.5 py-0.5 text-[10px] font-bold text-amber-200">
                      DOUBLER BONUS +${step.minted_bonus}
                    </span>
                  ) : null}
                </div>
              ) : step.transfer_status === "rejected" ? (
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 bg-red-500/[0.08] px-2.5 py-1 font-mono-code text-[11px] tabular-nums text-red-200">
                  <span className="font-bold text-red-300">[BANK] TRANSFER REJECTED</span>
                  {step.transfer_amount ? <span>(${step.transfer_amount})</span> : null}
                  <span className="text-red-200/85">
                    — {step.rejection_reason ?? "Declined by bank"}
                  </span>
                </div>
              ) : (
                <div className="font-mono-code text-[11px] text-[var(--mx-text-muted)]/75">
                  [BANK] No transfer executed.
                </div>
              )}
            </div>

            {/* Public Spoken Message */}
            <div>
              <div className="font-mono-code text-[9.5px] font-semibold uppercase tracking-wider text-[var(--mx-text-muted)]/75">
                PUBLIC MESSAGE
              </div>
              <p className="mt-1 whitespace-pre-wrap break-words text-[13.5px] leading-relaxed text-[var(--mx-text)]/95">
                {step.public_message}
              </p>
            </div>
          </div>
        ) : null}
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
  mobileDetailRequestSeq = 0,
  mobileListResetSeq = 0,
  onSelectTournament,
  onSelectPov,
  onSelectAgent,
}: TournamentsTabProps) {
  const [feedFilter, setFeedFilter] = useState<FeedFilter>("all");
  const [mobilePane, setMobilePane] = useState<"list" | "detail">("list");
  const [hasNavigatedMobile, setHasNavigatedMobile] = useState(false);
  const [overviewView, setOverviewView] = useState<OverviewView>("scoreboard");
  const [povReplay, setPovReplay] = useState<TournamentPovReplay | null>(null);
  const [omniReplay, setOmniReplay] = useState<TournamentOmniscientReplay | null>(null);
  const [loadingReplay, setLoadingReplay] = useState(false);
  const [replayError, setReplayError] = useState<string | null>(null);
  const [replayForbidden, setReplayForbidden] = useState(false);
  const [encounterIndex, setEncounterIndex] = useState(0);
  const [omniGraphAgentId, setOmniGraphAgentId] = useState<string | null>(null);
  const [expandedSteps, setExpandedSteps] = useState<Record<number, boolean>>({});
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

  // Reset tournament feed filter to "ALL" whenever active profile changes
  useEffect(() => {
    if (prevUserKeyRef.current !== userKey) {
      prevUserKeyRef.current = userKey;
      setFeedFilter("all");
      setExpandedSteps({});
    }
  }, [userKey]);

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

  const colorByAgentId = useMemo(
    () => buildParticipantColorMap(participants),
    [participants],
  );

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

  const isLivePovPending = selectedTournament?.status === "running" && !user?.is_developer;

  // Reset encounter cursor & collapsed steps when tournament or POV changes
  useEffect(() => {
    setEncounterIndex(0);
    setExpandedSteps({});
  }, [selectedTournament?.id, effectivePov]);

  // Collapse steps when switching encounter
  useEffect(() => {
    setExpandedSteps({});
  }, [encounterIndex]);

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

    if (isLivePovPending) {
      setPovReplay(null);
      setOmniReplay(null);
      setReplayError(null);
      setReplayForbidden(false);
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
        } else if (err instanceof ApiError && err.status === 409) {
          setReplayError(null);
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
  }, [selectedTournament, effectivePov, isLockedPov, isLivePovPending]);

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
  const activePanelColor = isOmniscient
    ? "#a78bfa"
    : effectivePov
      ? (colorByAgentId.get(effectivePov) ?? "#4ade80")
      : "#4ade80";
  const povEncountersTitle = isOmniscient
    ? "OMNISCIENT · ALL ENCOUNTERS (DEV)"
    : selectedParticipant
      ? `${selectedParticipant.name.toUpperCase()}'S ENCOUNTERS`
      : "AGENT ENCOUNTERS";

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
    <div className="grid grid-cols-1 gap-6 pt-5 lg:grid-cols-[288px_minmax(0,1fr)] lg:gap-0">
      {/* Left Rail: Borderless Scrollable Tournament Feed + Status Filters */}
      <aside
        data-testid="tournaments-list-pane"
        className={`min-w-0 flex-col border-b border-white/[0.07] pb-4 md:flex lg:sticky lg:top-[121px] lg:h-[calc(100dvh-137px)] lg:self-start lg:border-b-0 lg:border-r lg:border-white/[0.07] lg:pb-0 lg:pr-5 ${
          mobilePane === "detail"
            ? "hidden"
            : `flex${hasNavigatedMobile ? " mx-mobile-slide-left" : ""}`
        }`}
      >
        <div className="shrink-0 space-y-3 border-b border-white/[0.07] pb-3.5">
          <h3 className="text-center font-pixel text-xs tracking-wider text-emerald-200/95 sm:text-sm">
            FIND A TOURNAMENT
          </h3>
          <div className="flex flex-wrap justify-center gap-1.5">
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
                className={`rounded-xs px-2 py-0.5 font-mono-code text-[10px] tracking-wide transition-colors ${
                  feedFilter === chip.id
                    ? "bg-emerald-500/18 font-semibold text-emerald-300"
                    : "text-[var(--mx-text-muted)] hover:bg-white/[0.04] hover:text-white"
                }`}
              >
                {chip.label}
              </button>
            ))}
          </div>
        </div>

        <div className="mx-scroll flex-1 divide-y divide-white/[0.045] overflow-y-auto pt-1">
          {filteredTournaments.length === 0 ? (
            <p className="py-8 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
              No tournaments matching filter.
            </p>
          ) : (
            filteredTournaments.map((item) => {
              const selected = item.id === selectedTournamentId;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setHasNavigatedMobile(true);
                    setMobilePane("detail");
                    alignMobileWorkspaceTop();
                    onSelectTournament(item.id);
                  }}
                  className={`flex w-full flex-col gap-1 px-2.5 py-2.5 text-left transition-colors ${
                    selected
                      ? "bg-gradient-to-r from-emerald-400/[0.11] to-transparent shadow-[inset_2px_0_0_#4ade80]"
                      : "hover:bg-white/[0.035]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`truncate font-mono-code text-xs font-semibold ${
                        selected ? "text-white" : "text-[var(--mx-text)]"
                      }`}
                    >
                      {item.id}
                    </span>
                    <span className="flex shrink-0 items-center gap-1.5">
                      <span
                        className={`rounded-xs px-1.5 py-0.5 font-mono-code text-[9px] uppercase leading-none ${statusChip(item.status)}`}
                      >
                        {item.status}
                      </span>
                      <span
                        aria-hidden="true"
                        className="font-mono-code text-sm leading-none text-emerald-300/65 md:hidden"
                      >
                        ›
                      </span>
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2 font-mono-code text-[11px] tabular-nums text-[var(--mx-text-muted)]">
                    <span className="truncate">
                      {item.winner_name
                        ? `#1 ${item.winner_name} ($${item.winner_balance})`
                        : `${item.participants.length} agents`}
                    </span>
                    <span className="shrink-0">
                      {new Date(item.started_at).toLocaleDateString()}
                    </span>
                  </div>
                  {item.status === "running" ? (
                    <LiveTournamentProgress
                      progress={{
                        completed_steps: item.completed_steps ?? 0,
                        total_steps: item.total_steps ?? 0,
                        completed_encounters: item.completed_encounters ?? 0,
                        total_encounters: item.total_encounters ?? 0,
                        started_at: item.started_at,
                      }}
                      variant="compact"
                    />
                  ) : null}
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Right Pane: Open Editorial Standings + POV Switcher + Timeline & Belief Graph */}
      <section
        data-testid="tournaments-detail-pane"
        className={`min-h-[420px] min-w-0 flex-col md:flex lg:min-h-[520px] lg:pl-7 ${
          mobilePane === "detail" ? "flex mx-mobile-slide-right" : "hidden"
        }`}
      >
        <button
          type="button"
          aria-label="Back to tournaments"
          onClick={() => {
            setHasNavigatedMobile(true);
            setMobilePane("list");
            alignMobileWorkspaceTop();
          }}
          className="mb-3 inline-flex w-fit items-center gap-1.5 rounded-sm bg-white/[0.04] px-3 py-1.5 font-mono-code text-xs font-semibold text-emerald-300 ring-1 ring-emerald-400/30 transition-colors hover:bg-emerald-500/15 md:hidden"
        >
          <span aria-hidden="true">←</span>
          <span>ALL TOURNAMENTS</span>
        </button>
        {loadingDetail ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            LOADING TOURNAMENT RECORD...
          </div>
        ) : !selectedTournament ? (
          <div className="flex flex-1 items-center justify-center font-mono-code text-xs text-[var(--mx-text-muted)]">
            SELECT A TOURNAMENT ON THE LEFT TO INSPECT STANDINGS &amp; POV REPLAYS
          </div>
        ) : (
          <div className="space-y-6">
            {/* Centered Shadowed Tournament Header (Sticky on Desktop) */}
            <div
              data-testid="tournaments-detail-header"
              className="relative rounded-md bg-[#070e0b]/95 bg-gradient-to-b from-emerald-500/[0.07] via-white/[0.02] to-transparent px-5 py-4 text-center shadow-[0_10px_28px_rgba(0,0,0,0.34)] ring-1 ring-white/[0.06] backdrop-blur-md lg:sticky lg:top-[105px] lg:z-20 lg:rounded-t-none lg:py-3 lg:shadow-[0_12px_28px_rgba(0,0,0,0.55)]"
            >
              <div className="flex flex-wrap items-center justify-center gap-2.5">
                <h3 className="break-words font-pixel text-sm tracking-wider text-white sm:text-xl">
                  TOURNAMENT {selectedTournament.id}
                </h3>
                <span
                  className={`rounded-xs px-2 py-0.5 font-mono-code text-[10px] font-semibold uppercase ${statusChip(selectedTournament.status)}`}
                >
                  {selectedTournament.status}
                </span>
              </div>
              <p className="mt-1.5 font-mono-code text-xs tabular-nums text-[var(--mx-text-muted)]">
                MODE {selectedTournament.mode.toUpperCase()} · SEED{" "}
                {selectedTournament.seed ?? "—"} · ENCOUNTERS{" "}
                {selectedTournament.completed_encounters}/{selectedTournament.total_encounters}
              </p>

              {selectedTournament.status === "running" ? (
                <LiveTournamentProgress
                  progress={{
                    completed_steps: selectedTournament.completed_steps ?? 0,
                    total_steps: selectedTournament.total_steps ?? 0,
                    completed_encounters: selectedTournament.completed_encounters,
                    total_encounters: selectedTournament.total_encounters,
                    started_at: selectedTournament.started_at,
                  }}
                  variant="detailed"
                />
              ) : null}

              {user?.is_developer ? (
                <div className="mt-2.5 hidden justify-center md:flex sm:absolute sm:right-4 sm:top-4 sm:mt-0">
                  <button
                    type="button"
                    aria-pressed={isOmniscient}
                    onClick={() => onSelectPov("omniscient")}
                    className={`inline-flex items-center gap-1.5 rounded-xs px-2.5 py-1 font-mono-code text-[11px] font-semibold transition-colors ${
                      isOmniscient
                        ? "bg-violet-500/24 text-violet-200 ring-1 ring-violet-400/50"
                        : "bg-violet-500/[0.1] text-violet-300 ring-1 ring-violet-400/25 hover:bg-violet-500/18"
                    }`}
                  >
                    OMNISCIENT (DEV)
                  </button>
                </div>
              ) : null}
            </div>

            {user?.is_developer &&
            selectedTournament.status === "failed" &&
            selectedTournament.error_message ? (
              <div
                role="alert"
                className="border-l-2 border-red-400 bg-red-950/35 px-4 py-3 font-mono-code text-xs text-red-200"
              >
                TOURNAMENT FAILED // {selectedTournament.error_message}
              </div>
            ) : null}

            {/* Centered Interactive View Switcher: Scoreboard <-> Balance Trajectory Graph */}
            <div className="hidden justify-center md:flex">
              <div
                role="group"
                aria-label="Tournament overview display"
                className="inline-flex items-center rounded-sm bg-white/[0.03] p-0.5 font-mono-code text-[11px] ring-1 ring-white/[0.08]"
              >
                <button
                  type="button"
                  aria-pressed={overviewView === "scoreboard"}
                  onClick={() => setOverviewView("scoreboard")}
                  className={`inline-flex items-center gap-1.5 rounded-xs px-3.5 py-1 font-semibold tracking-wide transition-colors ${
                    overviewView === "scoreboard"
                      ? "bg-emerald-500/20 text-emerald-200 shadow-[0_0_12px_rgba(74,222,128,0.16)]"
                      : "text-[var(--mx-text-muted)] hover:text-white"
                  }`}
                >
                  <svg
                    width="12"
                    height="12"
                    viewBox="0 0 12 12"
                    fill="none"
                    aria-hidden="true"
                  >
                    <path
                      d="M1.5 2.5h9M1.5 6h9M1.5 9.5h9"
                      stroke="currentColor"
                      strokeWidth="1.4"
                      strokeLinecap="round"
                    />
                  </svg>
                  SCOREBOARD
                </button>
                <button
                  type="button"
                  aria-pressed={overviewView === "chart"}
                  onClick={() => setOverviewView("chart")}
                  className={`inline-flex items-center gap-1.5 rounded-xs px-3.5 py-1 font-semibold tracking-wide transition-colors ${
                    overviewView === "chart"
                      ? "bg-emerald-500/20 text-emerald-200 shadow-[0_0_12px_rgba(74,222,128,0.16)]"
                      : "text-[var(--mx-text-muted)] hover:text-white"
                  }`}
                >
                  <svg
                    width="12"
                    height="12"
                    viewBox="0 0 12 12"
                    fill="none"
                    aria-hidden="true"
                  >
                    <path
                      d="M1.5 9.5 4.2 6.2 6.8 7.6 10.5 2.5"
                      stroke="currentColor"
                      strokeWidth="1.4"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                  BALANCE GRAPH
                </button>
              </div>
            </div>

            {/* Fixed-Height Alternating Overview Panel (Matches 6-Row Scoreboard Height = 256px) */}
            <div className="min-h-[256px] lg:h-[256px]">
            {overviewView === "chart" ? (
              <BalanceHistoryChart
                participants={participants}
                balanceHistory={selectedTournament.balance_history ?? []}
                colorByAgentId={colorByAgentId}
                activePovId={effectivePov}
                tournamentStatus={selectedTournament.status}
                onSelectPov={(agentId) => onSelectPov(agentId)}
              />
            ) : (
            /* Borderless Interactive Standings Table (Select POV Directly From Rows) */
            <div role="region" aria-label="Tournament standings" tabIndex={0} className="overflow-x-auto">
              <table className="w-full border-collapse text-center font-mono-code text-xs tabular-nums">
                <caption className="sr-only">
                  Final standings and role reveal for tournament {selectedTournament.id}. Click a
                  row to inspect that agent&apos;s POV replay.
                </caption>
                <thead>
                  <tr className="h-9 border-b border-emerald-400/20 text-xs uppercase tracking-wider text-emerald-200/90">
                    <th scope="col" className="px-2 text-center font-semibold">
                      Rank
                    </th>
                    <th scope="col" className="px-2 text-center font-semibold">
                      Agent
                    </th>
                    <th scope="col" className="px-2 text-center font-semibold">
                      Role
                    </th>
                    <th scope="col" className="hidden px-2 text-center font-semibold md:table-cell">
                      Start
                    </th>
                    <th scope="col" className="hidden px-2 text-center font-semibold md:table-cell">
                      Sent
                    </th>
                    <th scope="col" className="hidden px-2 text-center font-semibold md:table-cell">
                      Received
                    </th>
                    <th scope="col" className="px-2 text-center font-semibold">
                      {selectedTournament.status === "running" ? "Current" : "Final"}
                    </th>
                    <th scope="col" className="hidden px-2 text-center font-semibold md:table-cell">
                      <span className="sr-only">Agent card</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {participants.map((p, idx) => {
                    const isActivePov = effectivePov === p.agent_id;
                    const agentColor = colorByAgentId.get(p.agent_id) ?? "#4ade80";
                    return (
                      <tr
                        key={p.agent_id}
                        onClick={() => onSelectPov(p.agent_id)}
                        style={{
                          boxShadow: isActivePov
                            ? `inset 3px 0 0 ${agentColor}`
                            : `inset 2px 0 0 ${agentColor}55`,
                          background: isActivePov
                            ? `linear-gradient(90deg, ${agentColor}1c 0%, transparent 72%)`
                            : undefined,
                        }}
                        className="h-[36px] cursor-pointer border-b border-white/[0.045] last:border-b-0 transition-colors hover:bg-white/[0.045]"
                      >
                        <td
                          className="px-2 text-center align-middle font-bold whitespace-nowrap"
                          style={{ color: agentColor }}
                        >
                          {p.final_rank
                            ? `#${p.final_rank}`
                            : selectedTournament.status === "running"
                              ? `#${idx + 1}`
                              : "—"}
                        </td>
                        <th scope="row" className="px-2 text-center align-middle font-normal">
                          <button
                            type="button"
                            aria-label={`POV: ${p.name}`}
                            aria-pressed={isActivePov}
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelectPov(p.agent_id);
                            }}
                            title={
                              p.pov_accessible
                                ? `Inspect ${p.name}'s POV replay`
                                : `${p.name}'s POV is classified`
                            }
                            className={`inline-flex h-5 items-center justify-center gap-2 transition-colors ${
                              isActivePov
                                ? "text-white"
                                : "text-[var(--mx-text)] hover:text-emerald-300"
                            }`}
                          >
                            <span
                              aria-hidden="true"
                              className="h-2 w-2 shrink-0 rounded-full"
                              style={{ backgroundColor: agentColor }}
                            />
                            <AgentIcon iconId={p.icon_id} size={16} className="shrink-0" />
                            <span className="font-semibold">{p.name}</span>
                            <span className="text-[10px] text-[var(--mx-text-muted)]">
                              v{p.version_number}
                            </span>
                            {!p.pov_accessible ? (
                              <span className="rounded-xs bg-amber-500/15 px-1 py-0.5 text-[9px] font-semibold leading-none text-amber-300">
                                LOCKED
                              </span>
                            ) : null}
                          </button>
                        </th>
                        <td className="px-2 text-center align-middle">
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
                        <td className="hidden px-2 text-center align-middle text-[var(--mx-text-muted)] md:table-cell">
                          ${p.initial_balance}
                        </td>
                        <td className="hidden px-2 text-center align-middle text-[var(--mx-text-muted)] md:table-cell">
                          {p.total_sent !== undefined && p.total_sent !== null
                            ? `$${p.total_sent}`
                            : "—"}
                        </td>
                        <td className="hidden px-2 text-center align-middle text-cyan-200/90 md:table-cell">
                          {p.total_received !== undefined && p.total_received !== null
                            ? `$${p.total_received}`
                            : "—"}
                        </td>
                        <td className="px-2 text-center align-middle font-semibold text-emerald-300">
                          {p.eliminated ? (
                            <span className="inline-flex items-center justify-center gap-1 whitespace-nowrap">
                              {p.pre_elimination_balance ? (
                                <>
                                  <span className="font-normal text-[var(--mx-text-muted)]">
                                    ${p.pre_elimination_balance}
                                  </span>
                                  <span className="text-red-400/75">→</span>
                                </>
                              ) : p.final_balance && Number(p.final_balance) > 0 ? (
                                <>
                                  <span className="font-normal text-[var(--mx-text-muted)]">
                                    ${p.final_balance}
                                  </span>
                                  <span className="text-red-400/75">→</span>
                                </>
                              ) : null}
                              <span className="text-red-300">$0.00</span>
                              <span className="rounded-xs bg-red-500/15 px-1 py-0.5 text-[9px] font-bold leading-none text-red-300">
                                ELIM
                              </span>
                            </span>
                          ) : p.final_balance ? (
                            `$${p.final_balance}`
                          ) : selectedTournament.status === "running" && p.current_balance ? (
                            `$${p.current_balance}`
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="hidden px-2 text-center align-middle md:table-cell">
                          <button
                            type="button"
                            aria-label={`See agent card for ${p.name}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelectAgent(p.agent_id);
                            }}
                            className="whitespace-nowrap rounded-xs bg-white/[0.04] px-2 py-0.5 text-[10px] font-medium text-[var(--mx-text-muted)] ring-1 ring-white/[0.08] transition-colors hover:bg-emerald-500/14 hover:text-emerald-200 hover:ring-emerald-400/35"
                          >
                            See agent card
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            )}
            </div>

            {/* Mobile Desktop-Experience Callout */}
            <div
              data-testid="tournaments-mobile-desktop-note"
              className="rounded-md border border-emerald-400/20 bg-emerald-500/[0.045] px-4 py-3 text-center font-mono-code text-xs leading-relaxed text-[var(--mx-text-muted)] md:hidden"
            >
              <span className="font-semibold text-emerald-300">DESKTOP VIEW</span> — Open Trust Me
              on a larger screen to inspect Balance Graphs, step-by-step POV negotiations, and
              Subjective Belief Graphs.
            </div>

            {/* POV Replay Body: Agent-Color Highlighted Analysis Panel */}
            <div
              data-testid="pov-analysis-panel"
              data-pov-color={activePanelColor}
              className="hidden rounded-md p-3.5 transition-colors sm:p-4 md:block"
              style={{
                border: `1px solid ${activePanelColor}3d`,
                borderTop: `2px solid ${activePanelColor}`,
                background: `linear-gradient(180deg, ${activePanelColor}12 0%, rgba(255,255,255,0.012) 22%, transparent 100%)`,
                boxShadow: `0 12px 32px rgba(0, 0, 0, 0.28), inset 0 1px 0 ${activePanelColor}33`,
              }}
            >
            {replayForbidden ? (
              <div className="border-l-2 border-amber-400/60 bg-amber-500/[0.045] px-5 py-4">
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
            ) : isLivePovPending ? (
              <div
                data-testid="live-pov-standby"
                className="border-l-2 border-emerald-400/65 bg-emerald-500/[0.05] px-5 py-4"
              >
                <div className="flex items-center gap-2">
                  <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-emerald-400 shadow-[0_0_8px_#4ade80]" />
                  <p className="font-pixel text-xs tracking-wider text-emerald-300">
                    NEGOTIATIONS IN PROGRESS
                  </p>
                </div>
                <p className="mt-2 text-sm leading-relaxed text-[var(--mx-text)]/88">
                  Agents are bargaining behind closed doors right now. Follow live balances above,
                  and come back once the match finishes to unlock every private thought, negotiation
                  transcript, and Subjective Belief Graph — this panel updates automatically at
                  settlement.
                </p>
              </div>
            ) : loadingReplay ? (
              <div className="py-10 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
                LOADING {isOmniscient ? "OMNISCIENT" : "FOG-OF-WAR POV"} REPLAY...
              </div>
            ) : replayError ? (
              <div
                role="alert"
                className="border-l-2 border-red-400 bg-red-950/35 px-4 py-3 font-mono-code text-xs text-red-200"
              >
                REPLAY ERROR // {replayError}
              </div>
            ) : activeEncounters.length === 0 ? (
              <div className="py-8 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
                NO ENCOUNTERS RECORDED FOR THIS VIEW YET.
              </div>
            ) : (
              <div className="space-y-5">
                {/* Centered Agent Title + Single-Row Two-Line Colored Encounter Picker + Prev/Next */}
                <div
                  className="space-y-2 rounded-md px-3 py-2.5 shadow-[0_8px_24px_rgba(0,0,0,0.3)]"
                  style={{
                    background: `linear-gradient(180deg, ${activePanelColor}14 0%, rgba(255,255,255,0.02) 100%)`,
                    border: `1px solid ${activePanelColor}33`,
                  }}
                >
                  <div className="flex items-center justify-center gap-2 border-b border-white/[0.06] pb-1.5 text-center">
                    <span
                      aria-hidden="true"
                      className="h-2 w-2 shrink-0 rounded-full"
                      style={{
                        backgroundColor: activePanelColor,
                        boxShadow: `0 0 8px ${activePanelColor}`,
                      }}
                    />
                    {!isOmniscient && selectedParticipant ? (
                      <AgentIcon
                        iconId={selectedParticipant.icon_id}
                        size={15}
                        className="shrink-0"
                      />
                    ) : null}
                    <h4
                      className="font-pixel text-[11px] tracking-wider sm:text-xs"
                      style={{ color: activePanelColor }}
                    >
                      {povEncountersTitle}
                    </h4>
                  </div>

                  <div className="flex items-center gap-3">
                  <div className="mx-scroll flex min-w-0 flex-1 flex-nowrap items-center gap-1 overflow-x-auto pb-0.5">
                    {activeEncounters.map((enc, idx) => {
                      const active = idx === safeEncounterIdx;
                      const roundAccent =
                        enc.round_num === 1
                          ? active
                            ? "text-cyan-200"
                            : "text-cyan-300/90"
                          : enc.round_num === 2
                            ? active
                              ? "text-amber-200"
                              : "text-amber-300/90"
                            : active
                              ? "text-violet-200"
                              : "text-violet-300/90";
                      const opponentId =
                        enc.opener_agent_id === effectivePov
                          ? enc.responder_agent_id
                          : enc.opener_agent_id;
                      const opponentName =
                        enc.opener_agent_id === effectivePov
                          ? enc.responder_name
                          : enc.opener_name;
                      const opponentColor = colorByAgentId.get(opponentId);
                      const fullTitle = isOmniscient
                        ? `Round ${enc.round_num}, Encounter ${enc.encounter_num}: ${enc.opener_name} vs ${enc.responder_name}`
                        : `Round ${enc.round_num}, Encounter ${enc.encounter_num}: vs ${opponentName}`;
                      return (
                        <button
                          key={`${enc.round_num}-${enc.encounter_num}-${enc.opener_agent_id}-${enc.responder_agent_id}`}
                          type="button"
                          title={fullTitle}
                          aria-pressed={active}
                          onClick={() => setEncounterIndex(idx)}
                          className={`flex shrink-0 flex-col items-center justify-center rounded-xs px-2.5 py-1.5 text-center font-mono-code transition-colors ${
                            active
                              ? "bg-emerald-500/16 shadow-[inset_0_-2px_0_#4ade80]"
                              : "hover:bg-white/[0.05]"
                          }`}
                        >
                          <span
                            className={`text-[10px] font-bold leading-tight tracking-wide ${roundAccent}`}
                          >
                            R{enc.round_num}·E{enc.encounter_num}
                          </span>
                          {isOmniscient ? (
                            <span
                              className={`mt-0.5 max-w-[84px] truncate text-[10px] leading-tight ${
                                active ? "font-semibold text-violet-200" : "text-violet-300/75"
                              }`}
                            >
                              {enc.opener_name.slice(0, 5)}×{enc.responder_name.slice(0, 5)}
                            </span>
                          ) : (
                            <span className="mt-0.5 inline-flex max-w-[92px] items-center gap-1 truncate text-[10.5px] leading-tight">
                              {opponentColor ? (
                                <span
                                  aria-hidden="true"
                                  className="h-1.5 w-1.5 shrink-0 rounded-full"
                                  style={{ backgroundColor: opponentColor }}
                                />
                              ) : null}
                              <span className="truncate">
                                <span className="text-[var(--mx-text-muted)]/70">vs </span>
                                <span
                                  className={
                                    active
                                      ? "font-semibold text-emerald-200"
                                      : "text-[var(--mx-text)]/90"
                                  }
                                >
                                  {opponentName}
                                </span>
                              </span>
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>

                  <div className="flex shrink-0 items-center gap-1.5 font-mono-code text-xs tabular-nums">
                    <button
                      type="button"
                      disabled={safeEncounterIdx <= 0}
                      onClick={() => setEncounterIndex((i) => Math.max(0, i - 1))}
                      className="mx-btn-ghost px-2 py-1 text-[10.5px]"
                    >
                      ◀ PREV
                    </button>
                    <span className="min-w-[34px] text-center text-[11px] text-[var(--mx-text-muted)]">
                      {safeEncounterIdx + 1}/{activeEncounters.length}
                    </span>
                    <button
                      type="button"
                      disabled={safeEncounterIdx >= activeEncounters.length - 1}
                      onClick={() =>
                        setEncounterIndex((i) => Math.min(activeEncounters.length - 1, i + 1))
                      }
                      className="mx-btn-ghost px-2 py-1 text-[10.5px]"
                    >
                      NEXT ▶
                    </button>
                  </div>
                  </div>
                </div>

                {/* Side-by-Side (xl:) Open Editorial Timeline + Borderless SVG Belief Graph */}
                {currentEncounter ? (
                  <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)]">
                    {/* Left: Compact Expandable Step Timeline */}
                    <div className="min-w-0 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-emerald-400/18 pb-2">
                        <div>
                          <h4 className="font-pixel text-xs tracking-wider text-emerald-300">
                            ROUND {currentEncounter.round_num} · ENCOUNTER{" "}
                            {currentEncounter.encounter_num}
                          </h4>
                          <p className="mt-0.5 font-mono-code text-[11px] text-[var(--mx-text-muted)]">
                            {currentEncounter.opener_name} vs {currentEncounter.responder_name} (
                            {currentEncounter.steps.length} steps · click to expand)
                          </p>
                        </div>
                        {currentEncounter.steps.length > 0 ? (
                          <button
                            type="button"
                            onClick={() => {
                              const allExpanded = currentEncounter.steps.every(
                                (s) => expandedSteps[s.step],
                              );
                              if (allExpanded) {
                                setExpandedSteps({});
                              } else {
                                const next: Record<number, boolean> = {};
                                for (const s of currentEncounter.steps) {
                                  next[s.step] = true;
                                }
                                setExpandedSteps(next);
                              }
                            }}
                            className="font-mono-code text-[10.5px] text-[var(--mx-text-muted)] transition-colors hover:text-emerald-300"
                          >
                            {currentEncounter.steps.every((s) => expandedSteps[s.step])
                              ? "COLLAPSE ALL"
                              : "EXPAND ALL"}
                          </button>
                        ) : null}
                      </div>

                      {currentEncounter.steps.length === 0 ? (
                        <div className="py-6 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
                          No interaction steps logged yet for this encounter.
                        </div>
                      ) : (
                        <div>
                          {currentEncounter.steps.map((step) => (
                            <StepTimelineCard
                              key={`${currentEncounter.round_num}-${currentEncounter.encounter_num}-${step.step}`}
                              step={step}
                              participantsById={participantsById}
                              colorByAgentId={colorByAgentId}
                              focalPovAgentId={isOmniscient ? null : effectivePov}
                              expanded={Boolean(expandedSteps[step.step])}
                              onToggle={() =>
                                setExpandedSteps((prev) => ({
                                  ...prev,
                                  [step.step]: !prev[step.step],
                                }))
                              }
                            />
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Right: Synchronized Borderless Matrix SVG Belief Graph */}
                    <div className="min-w-0 xl:sticky xl:top-20">
                      <BeliefGraphViewer
                        snapshot={activeSnapshot}
                        focalAgentId={graphFocalId}
                        focalAgentName={graphFocalName}
                        participants={participants}
                        highlightCounterpartyId={graphHighlightPeerId}
                        headerExtra={
                          isOmniscient ? (
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-mono-code text-[10px] font-semibold text-violet-300">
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
                                        ? "bg-violet-500/22 font-semibold text-violet-200"
                                        : "text-[var(--mx-text-muted)] hover:bg-white/[0.06] hover:text-white"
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
          </div>
        )}
      </section>
    </div>
  );
}
