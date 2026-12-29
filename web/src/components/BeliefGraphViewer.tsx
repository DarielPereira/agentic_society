import { type ReactNode, useEffect, useMemo, useState } from "react";
import type {
  BeliefSnapshotRecord,
  ClaimKind,
  ClaimStance,
  OpponentBelief,
  SuspectedRole,
  TournamentParticipantSummary,
  TrustLevel,
  VerifiedCounterpartyStats,
} from "../api/types";
import { AgentIcon } from "./AgentIcon";

interface BeliefGraphViewerProps {
  snapshot: BeliefSnapshotRecord | null;
  focalAgentId: string;
  focalAgentName: string;
  participants: TournamentParticipantSummary[];
  highlightCounterpartyId?: string | null;
  headerExtra?: ReactNode;
}

const TRUST_STYLE: Record<
  TrustLevel,
  {
    stroke: string;
    dash?: string;
    width: number;
    badgeClass: string;
    label: string;
  }
> = {
  high: {
    stroke: "#4ade80",
    width: 2.5,
    badgeClass: "bg-emerald-500/16 text-emerald-300 ring-1 ring-emerald-400/40",
    label: "HIGH",
  },
  medium: {
    stroke: "#2dd4bf",
    width: 2.0,
    badgeClass: "bg-cyan-500/16 text-cyan-300 ring-1 ring-cyan-400/40",
    label: "MEDIUM",
  },
  low: {
    stroke: "#f59e0b",
    dash: "6 4",
    width: 1.9,
    badgeClass: "bg-amber-500/16 text-amber-300 ring-1 ring-amber-400/40",
    label: "LOW",
  },
  hostile: {
    stroke: "#ef4444",
    dash: "4 3",
    width: 2.3,
    badgeClass: "bg-red-500/16 text-red-300 ring-1 ring-red-400/45",
    label: "HOSTILE",
  },
  unknown: {
    stroke: "rgba(142, 169, 154, 0.34)",
    dash: "2 5",
    width: 1.4,
    badgeClass: "bg-white/[0.06] text-[var(--mx-text-muted)] ring-1 ring-white/[0.1]",
    label: "UNKNOWN",
  },
};

const ROLE_BADGE: Record<SuspectedRole, { label: string; className: string }> = {
  likely_doubler: {
    label: "LIKELY DOUBLER",
    className: "bg-amber-500/22 text-amber-200 ring-1 ring-amber-400/55",
  },
  possible_doubler: {
    label: "POSSIBLE DOUBLER",
    className: "bg-amber-500/14 text-amber-200/90 ring-1 ring-amber-400/35",
  },
  doubler: {
    label: "SUSPECTED DOUBLER",
    className: "bg-amber-500/18 text-amber-200 ring-1 ring-amber-400/45",
  },
  regular: {
    label: "SUSPECTED REGULAR",
    className: "bg-white/[0.06] text-[var(--mx-text)] ring-1 ring-white/[0.12]",
  },
  unknown: {
    label: "ROLE UNKNOWN",
    className: "bg-white/[0.04] text-[var(--mx-text-muted)] ring-1 ring-white/[0.08]",
  },
};

function isDoublerHypothesis(role: SuspectedRole): boolean {
  return role === "likely_doubler" || role === "possible_doubler" || role === "doubler";
}

const STANCE_BADGE: Record<ClaimStance, string> = {
  believed: "bg-emerald-500/16 text-emerald-300 ring-1 ring-emerald-400/40",
  verified: "bg-emerald-500/16 text-emerald-300 ring-1 ring-emerald-400/40",
  plausible: "bg-cyan-500/16 text-cyan-300 ring-1 ring-cyan-400/35",
  unverified: "bg-white/[0.06] text-[var(--mx-text-muted)] ring-1 ring-white/[0.1]",
  doubted: "bg-amber-500/16 text-amber-300 ring-1 ring-amber-400/40",
  disputed: "bg-amber-500/16 text-amber-300 ring-1 ring-amber-400/40",
  contradicted: "bg-red-500/16 text-red-300 ring-1 ring-red-400/40",
  false: "bg-red-500/16 text-red-300 ring-1 ring-red-400/40",
};

const KIND_LABEL: Record<ClaimKind, string> = {
  claimed_doubler: "CLAIMED DOUBLER",
  accused_defector: "ACCUSED DEFECTOR",
  reported_payout: "REPORTED PAYOUT",
  alliance_offer: "ALLIANCE OFFER",
  future_promise: "FUTURE PROMISE",
  role_claim: "ROLE CLAIM",
  deal: "DEAL",
  rumor: "RUMOR",
  betrayal: "BETRAYAL",
  other: "NOTE",
};

const EMPTY_VERIFIED: VerifiedCounterpartyStats = {
  encounters_met: 0,
  sent_count: 0,
  total_sent: "0.00",
  received_count: 0,
  total_received: "0.00",
  net_flow: "0.00",
  last_round_met: null,
};

const EMPTY_BELIEF: OpponentBelief = {
  trust: "unknown",
  suspected_role: "unknown",
  note: "",
};

const CX = 230;
const CY = 162;
const RING_R = 104;

function formatSignedMoney(raw: string): { text: string; className: string } {
  const num = Number(raw);
  if (Number.isNaN(num) || num === 0) {
    return { text: "$0.00", className: "text-[var(--mx-text-muted)]" };
  }
  if (num > 0) {
    return { text: `+$${Math.abs(num).toFixed(2)}`, className: "text-emerald-300" };
  }
  return { text: `-$${Math.abs(num).toFixed(2)}`, className: "text-rose-300" };
}

function shortLabel(name: string): string {
  const trimmed = name.trim();
  return trimmed.length > 12 ? `${trimmed.slice(0, 11)}…` : trimmed;
}

export function BeliefGraphViewer({
  snapshot,
  focalAgentId,
  focalAgentName,
  participants,
  highlightCounterpartyId = null,
  headerExtra,
}: BeliefGraphViewerProps) {
  const counterparties = useMemo(
    () => participants.filter((p) => p.agent_id !== focalAgentId),
    [participants, focalAgentId],
  );

  const nameById = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of participants) {
      map.set(p.agent_id, p.name);
    }
    return map;
  }, [participants]);

  const [selectedId, setSelectedId] = useState<string | null>(() => {
    if (highlightCounterpartyId && counterparties.some((c) => c.agent_id === highlightCounterpartyId)) {
      return highlightCounterpartyId;
    }
    return counterparties[0]?.agent_id ?? null;
  });

  // Sync inspector focus when switching encounters or focal POV agent
  useEffect(() => {
    if (highlightCounterpartyId && counterparties.some((c) => c.agent_id === highlightCounterpartyId)) {
      setSelectedId(highlightCounterpartyId);
      return;
    }
    setSelectedId((prev) =>
      prev && counterparties.some((c) => c.agent_id === prev)
        ? prev
        : (counterparties[0]?.agent_id ?? null),
    );
  }, [highlightCounterpartyId, counterparties, focalAgentId]);

  const resolveAgentLabel = (id: string): string => {
    if (id === "self") {
      return "SELF";
    }
    if (id === "tournament") {
      return "ARENA";
    }
    return nameById.get(id) ?? id;
  };

  const graph = snapshot?.belief_graph ?? null;
  const selectedParticipant =
    counterparties.find((p) => p.agent_id === selectedId) ?? counterparties[0] ?? null;

  const selectedVerified =
    selectedParticipant && graph
      ? (graph.verified[selectedParticipant.agent_id] ?? EMPTY_VERIFIED)
      : EMPTY_VERIFIED;
  const selectedBelief =
    selectedParticipant && graph
      ? (graph.beliefs[selectedParticipant.agent_id] ?? EMPTY_BELIEF)
      : EMPTY_BELIEF;
  const selectedNet = formatSignedMoney(selectedVerified.net_flow);

  return (
    <section className="flex min-w-0 flex-col gap-4 border-t border-white/[0.07] pt-5 xl:border-l xl:border-t-0 xl:border-white/[0.07] xl:pl-6 xl:pt-0">
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-emerald-400/18 pb-2">
        <div>
          <h4 className="font-pixel text-xs tracking-wider text-emerald-300">
            BELIEF GRAPH · {focalAgentName.toUpperCase()}
          </h4>
          <p className="mt-0.5 font-mono-code text-[10.5px] text-[var(--mx-text-muted)]">
            {snapshot
              ? `SNAPSHOT AFTER R${snapshot.round_num}·E${snapshot.encounter_num}`
              : "SUBJECTIVE MEMORY SNAPSHOT"}
          </p>
        </div>
        {snapshot?.fallback_reason ? (
          <span className="rounded-xs bg-amber-500/15 px-2 py-0.5 font-mono-code text-[10px] text-amber-300">
            FALLBACK
          </span>
        ) : null}
      </div>

      {headerExtra ? <div>{headerExtra}</div> : null}

      {!snapshot || !graph ? (
        <div className="py-8 text-center font-mono-code text-xs text-[var(--mx-text-muted)]">
          NO BELIEF SNAPSHOT RECORDED FOR THIS ENCOUNTER YET.
        </div>
      ) : (
        <>
          {/* Open Transparent Radial Matrix SVG Graph */}
          <figure className="m-0 min-w-0">
            <svg
              viewBox="0 0 460 320"
              preserveAspectRatio="xMidYMid meet"
              className="mx-auto block aspect-[460/320] h-auto w-full max-w-[440px]"
              role="img"
              aria-label={`Subjective belief graph for ${focalAgentName} after Round ${snapshot.round_num} Encounter ${snapshot.encounter_num}`}
            >
              <defs>
                <radialGradient id="mxBeliefGlow" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stopColor="#22c55e" stopOpacity="0.16" />
                  <stop offset="70%" stopColor="#22c55e" stopOpacity="0.02" />
                  <stop offset="100%" stopColor="#040806" stopOpacity="0" />
                </radialGradient>
              </defs>

              <circle cx={CX} cy={CY} r={136} fill="url(#mxBeliefGlow)" />
              <circle
                cx={CX}
                cy={CY}
                r={RING_R}
                fill="none"
                stroke="rgba(142, 169, 154, 0.14)"
                strokeDasharray="4 6"
              />

              {/* Trust & Verified Cashflow Edges */}
              {counterparties.map((peer, idx) => {
                const angleDeg = -90 + (360 / Math.max(counterparties.length, 1)) * idx;
                const rad = (angleDeg * Math.PI) / 180;
                const px = Number((CX + RING_R * Math.cos(rad)).toFixed(1));
                const py = Number((CY + RING_R * Math.sin(rad)).toFixed(1));
                const belief = graph.beliefs[peer.agent_id] ?? EMPTY_BELIEF;
                const verified = graph.verified[peer.agent_id] ?? EMPTY_VERIFIED;
                const style = TRUST_STYLE[belief.trust] ?? TRUST_STYLE.unknown;
                const isSelected = selectedParticipant?.agent_id === peer.agent_id;
                const hasTransfers = verified.sent_count + verified.received_count > 0;
                const midX = Number(((CX + px) / 2).toFixed(1));
                const midY = Number(((CY + py) / 2).toFixed(1));
                const netNum = Number(verified.net_flow);
                const netShort =
                  netNum > 0
                    ? `+$${Math.round(netNum)}`
                    : netNum < 0
                      ? `-$${Math.round(Math.abs(netNum))}`
                      : "$0";

                return (
                  <g key={`edge-${peer.agent_id}`}>
                    <line
                      x1={CX}
                      y1={CY}
                      x2={px}
                      y2={py}
                      stroke={style.stroke}
                      strokeWidth={isSelected ? style.width + 1 : style.width}
                      strokeDasharray={style.dash}
                      opacity={isSelected ? 1 : 0.78}
                    />
                    {hasTransfers ? (
                      <g transform={`translate(${midX}, ${midY})`}>
                        <rect
                          x={-23}
                          y={-9}
                          width={46}
                          height={18}
                          rx={4}
                          fill="#07110c"
                          stroke={style.stroke}
                          strokeWidth={0.9}
                        />
                        <text
                          y={3.5}
                          textAnchor="middle"
                          fontSize="9.5"
                          fontWeight="700"
                          fill={netNum > 0 ? "#86efac" : netNum < 0 ? "#fda4af" : "#cbd5e1"}
                          fontFamily="monospace"
                        >
                          {netShort}
                        </text>
                      </g>
                    ) : null}
                  </g>
                );
              })}

              {/* Center Focal POV Node */}
              <g transform={`translate(${CX}, ${CY})`}>
                <circle r={24} fill="#091a12" stroke="#4ade80" strokeWidth={2.2} />
                <text
                  y={-2}
                  textAnchor="middle"
                  fontSize="9"
                  fontWeight="700"
                  fill="#86efac"
                  fontFamily="monospace"
                >
                  POV
                </text>
                <text
                  y={10}
                  textAnchor="middle"
                  fontSize="9.5"
                  fontWeight="700"
                  fill="#ffffff"
                  fontFamily="monospace"
                >
                  {shortLabel(focalAgentName).slice(0, 7)}
                </text>
              </g>

              {/* Satellite Counterparty Nodes */}
              {counterparties.map((peer, idx) => {
                const angleDeg = -90 + (360 / Math.max(counterparties.length, 1)) * idx;
                const rad = (angleDeg * Math.PI) / 180;
                const px = Number((CX + RING_R * Math.cos(rad)).toFixed(1));
                const py = Number((CY + RING_R * Math.sin(rad)).toFixed(1));
                const belief = graph.beliefs[peer.agent_id] ?? EMPTY_BELIEF;
                const style = TRUST_STYLE[belief.trust] ?? TRUST_STYLE.unknown;
                const isDoublerSuspect = isDoublerHypothesis(belief.suspected_role);
                const isSelected = selectedParticipant?.agent_id === peer.agent_id;

                return (
                  <g
                    key={`node-${peer.agent_id}`}
                    transform={`translate(${px}, ${py})`}
                    role="button"
                    tabIndex={0}
                    aria-pressed={isSelected}
                    aria-label={`Select ${peer.name} in belief graph`}
                    onClick={() => setSelectedId(peer.agent_id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        setSelectedId(peer.agent_id);
                      } else if (e.key === " ") {
                        e.preventDefault();
                      }
                    }}
                    onKeyUp={(e) => {
                      if (e.key === " ") {
                        setSelectedId(peer.agent_id);
                      }
                    }}
                    className="cursor-pointer focus:outline-none"
                  >
                    {isDoublerSuspect ? (
                      <circle
                        r={25}
                        fill="none"
                        stroke="#f59e0b"
                        strokeWidth={1.8}
                        strokeDasharray="4 4"
                        className="mx-anim-pulse"
                      />
                    ) : null}
                    {isSelected ? (
                      <circle
                        r={21}
                        fill="none"
                        stroke="#ffffff"
                        strokeWidth={1.4}
                        opacity={0.75}
                      />
                    ) : null}
                    <circle
                      r={17}
                      fill={isSelected ? "#102419" : "#0b1410"}
                      stroke={isDoublerSuspect ? "#f59e0b" : style.stroke}
                      strokeWidth={isSelected ? 2.4 : 1.7}
                    />
                    <text
                      y={3.5}
                      textAnchor="middle"
                      fontSize="10"
                      fontWeight="700"
                      fill="#eaf6ef"
                      fontFamily="monospace"
                    >
                      {peer.name.slice(0, 2).toUpperCase()}
                    </text>

                    <text
                      y={29}
                      textAnchor="middle"
                      fontSize="10.5"
                      fontWeight="700"
                      fill={isSelected ? "#ffffff" : "#cbd5e1"}
                      fontFamily="monospace"
                    >
                      {shortLabel(peer.name)}
                    </text>
                    {isDoublerSuspect ? (
                      <g transform="translate(0, -29)">
                        <rect
                          x={-28}
                          y={-9}
                          width={56}
                          height={14}
                          rx={3}
                          fill="rgba(245, 158, 11, 0.24)"
                          stroke="rgba(245, 158, 11, 0.65)"
                          strokeWidth={0.8}
                        />
                        <text
                          y={1}
                          textAnchor="middle"
                          fontSize="8"
                          fontWeight="700"
                          fill="#fde68a"
                          fontFamily="monospace"
                        >
                          DOUBLER?
                        </text>
                      </g>
                    ) : null}
                  </g>
                );
              })}
            </svg>

            <figcaption className="mt-1 flex flex-wrap items-center justify-center gap-3 border-t border-white/[0.05] pt-1.5 font-mono-code text-[10px] text-[var(--mx-text-muted)]">
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-emerald-400" aria-hidden="true" />
                HIGH
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-cyan-400" aria-hidden="true" />
                MED
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-amber-400" aria-hidden="true" />
                LOW / DOUBLER?
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-red-400" aria-hidden="true" />
                HOSTILE
              </span>
            </figcaption>
          </figure>

          {/* Accessible Native Counterparty Selector Chips */}
          <div className="flex flex-wrap gap-1 border-t border-white/[0.07] pt-3">
            {counterparties.map((peer) => {
              const isSelected = selectedParticipant?.agent_id === peer.agent_id;
              const belief = graph.beliefs[peer.agent_id] ?? EMPTY_BELIEF;
              return (
                <button
                  key={peer.agent_id}
                  type="button"
                  aria-label={`Inspect ${peer.name}`}
                  aria-pressed={isSelected}
                  onClick={() => setSelectedId(peer.agent_id)}
                  className={`inline-flex items-center gap-1.5 rounded-xs px-2.5 py-1 font-mono-code text-[11px] transition-colors ${
                    isSelected
                      ? "bg-emerald-500/18 font-semibold text-white"
                      : "text-[var(--mx-text-muted)] hover:bg-white/[0.05] hover:text-white"
                  }`}
                >
                  <AgentIcon iconId={peer.icon_id} size={14} />
                  <span>{peer.name}</span>
                  {isDoublerHypothesis(belief.suspected_role) ? (
                    <span className="text-[9px] font-bold text-amber-300">2×?</span>
                  ) : null}
                </button>
              );
            })}
          </div>

          {/* Selected Counterparty Inspector (Borderless Layer 1 + Layer 2) */}
          {selectedParticipant ? (
            <div className="space-y-3 border-t border-white/[0.07] pt-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AgentIcon iconId={selectedParticipant.icon_id} size={18} />
                  <span className="font-mono-code text-xs font-bold text-white">
                    {selectedParticipant.name}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 font-mono-code text-[10px]">
                  {(() => {
                    const trustStyle = TRUST_STYLE[selectedBelief.trust] ?? TRUST_STYLE.unknown;
                    const roleBadge = ROLE_BADGE[selectedBelief.suspected_role] ?? ROLE_BADGE.unknown;
                    return (
                      <>
                        <span
                          className={`rounded-xs px-1.5 py-0.5 font-semibold ${trustStyle.badgeClass}`}
                        >
                          TRUST: {trustStyle.label}
                        </span>
                        <span
                          className={`rounded-xs px-1.5 py-0.5 font-semibold ${roleBadge.className}`}
                        >
                          {roleBadge.label}
                        </span>
                      </>
                    );
                  })()}
                </div>
              </div>

              {/* Layer 1: Deterministic Verified Ledger Stats Strip */}
              <div className="grid grid-cols-2 gap-x-4 gap-y-2.5 border-y border-white/[0.06] py-2.5 font-mono-code text-[11px] tabular-nums">
                <div className="min-w-0">
                  <div className="text-[9px] tracking-wider text-[var(--mx-text-muted)]">MET</div>
                  <div className="mt-0.5 font-semibold text-white">
                    {selectedVerified.encounters_met}×
                  </div>
                </div>
                <div className="min-w-0">
                  <div className="text-[9px] tracking-wider text-[var(--mx-text-muted)]">
                    NET FLOW
                  </div>
                  <div className={`mt-0.5 font-semibold ${selectedNet.className}`}>
                    {selectedNet.text}
                  </div>
                </div>
                <div className="min-w-0">
                  <div className="text-[9px] tracking-wider text-[var(--mx-text-muted)]">SENT</div>
                  <div className="mt-0.5 whitespace-nowrap font-semibold text-white">
                    ${selectedVerified.total_sent}{" "}
                    <span className="text-[10px] text-[var(--mx-text-muted)]">
                      ({selectedVerified.sent_count})
                    </span>
                  </div>
                </div>
                <div className="min-w-0">
                  <div className="text-[9px] tracking-wider text-[var(--mx-text-muted)]">
                    RECEIVED
                  </div>
                  <div className="mt-0.5 whitespace-nowrap font-semibold text-white">
                    ${selectedVerified.total_received}{" "}
                    <span className="text-[10px] text-[var(--mx-text-muted)]">
                      ({selectedVerified.received_count})
                    </span>
                  </div>
                </div>
              </div>

              {/* Layer 2: Subjective Note */}
              <p className="break-words text-xs leading-relaxed text-[var(--mx-text)]/88">
                {selectedBelief.note || "No subjective notes recorded for this opponent yet."}
              </p>
            </div>
          ) : null}

          {/* Strategic Plan (Left Accent Editorial Callout) */}
          <div className="border-l-2 border-emerald-400/55 bg-emerald-500/[0.035] py-2 pl-3 pr-2">
            <h5 className="font-mono-code text-[10px] font-bold uppercase tracking-wider text-emerald-300">
              STRATEGIC PLAN
            </h5>
            <p className="mt-1 break-words text-xs leading-relaxed text-[var(--mx-text)]/90">
              {graph.strategic_plan || "No strategic plan recorded yet."}
            </p>
          </div>

          {/* Attributed Claims & Rumors (Hairline Editorial List) */}
          <div className="space-y-2 border-t border-white/[0.07] pt-3">
            <h5 className="font-mono-code text-[10px] font-bold uppercase tracking-wider text-cyan-300">
              ATTRIBUTED CLAIMS &amp; RUMORS ({graph.claims.length})
            </h5>
            {graph.claims.length === 0 ? (
              <p className="font-mono-code text-[11px] text-[var(--mx-text-muted)]/80">
                No claims or rumors logged yet.
              </p>
            ) : (
              <ul className="divide-y divide-white/[0.055]">
                {graph.claims.map((claim) => (
                  <li key={claim.claim_id} className="py-2 first:pt-0 last:pb-0 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-1.5 font-mono-code text-[10px]">
                      <span className="font-semibold text-white">
                        #{claim.claim_id} · {resolveAgentLabel(claim.source)} →{" "}
                        {resolveAgentLabel(claim.subject)}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <span className="text-[var(--mx-text-muted)]">
                          {KIND_LABEL[claim.kind] ?? String(claim.kind).replace(/_/g, " ").toUpperCase()}{" "}
                          · R{claim.round}
                        </span>
                        <span
                          className={`rounded-xs px-1.5 py-0.5 font-semibold uppercase leading-none ${STANCE_BADGE[claim.stance] ?? STANCE_BADGE.unverified}`}
                        >
                          {claim.stance}
                        </span>
                      </div>
                    </div>
                    <p className="mt-1 break-words leading-snug text-[var(--mx-text)]/88">
                      {claim.summary}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </section>
  );
}
