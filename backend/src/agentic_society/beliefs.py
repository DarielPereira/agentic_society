"""Two-layer per-agent Subjective Belief Graphs: deterministic ledger facts + subjective beliefs."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from agentic_society.models import (
    CENT,
    MAX_AGENTS,
    MIN_AGENTS,
    ZERO,
    AgentId,
    BankState,
    NonNegativeMoney,
    SignedMoney,
    format_agent_label,
    parse_agent_id,
)

TOURNAMENT_SUBJECT = "tournament"
DEFAULT_MAX_NOTE_WORDS = 25
DEFAULT_MAX_CLAIM_WORDS = 20


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TrustLevel(StrEnum):
    """Subjective trust rating held by an agent toward a counterparty."""

    UNKNOWN = "unknown"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class SuspectedRole(StrEnum):
    """Subjective hidden-role hypothesis held by an agent toward a counterparty."""

    UNKNOWN = "unknown"
    REGULAR = "regular"
    POSSIBLE_DOUBLER = "possible_doubler"
    LIKELY_DOUBLER = "likely_doubler"


class ClaimKind(StrEnum):
    """Category of an attributed dialogue claim or rumor."""

    CLAIMED_DOUBLER = "claimed_doubler"
    ACCUSED_DEFECTOR = "accused_defector"
    REPORTED_PAYOUT = "reported_payout"
    ALLIANCE_OFFER = "alliance_offer"
    FUTURE_PROMISE = "future_promise"
    OTHER = "other"


class ClaimStance(StrEnum):
    """Epistemic stance toward an attributed claim."""

    UNVERIFIED = "unverified"
    BELIEVED = "believed"
    DOUBTED = "doubted"
    CONTRADICTED = "contradicted"


def parse_claim_subject(raw: object) -> str:
    """Validate a claim subject as either a valid AgentId or literal 'tournament'."""
    if raw == TOURNAMENT_SUBJECT:
        return TOURNAMENT_SUBJECT
    return parse_agent_id(raw)


class VerifiedCounterpartyStats(_StrictModel):
    """Layer 1 (deterministic Python-only): verified encounter & bank cashflow with one opponent."""

    encounters_met: int = Field(default=0, ge=0)
    sent_count: int = Field(default=0, ge=0)
    total_sent: NonNegativeMoney = Field(default=ZERO)
    received_count: int = Field(default=0, ge=0)
    total_received: NonNegativeMoney = Field(default=ZERO)
    net_flow: SignedMoney = Field(default=ZERO)
    last_round_met: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _validate_net_flow(self) -> VerifiedCounterpartyStats:
        expected = (self.total_received - self.total_sent).quantize(CENT)
        if self.net_flow != expected:
            raise ValueError(
                f"net_flow ({self.net_flow:.2f}) must equal total_received - total_sent "
                f"({expected:.2f})."
            )
        return self


class OpponentBelief(_StrictModel):
    """Layer 2 (subjective): per-opponent trust, role hypothesis, and concise note."""

    trust: TrustLevel = TrustLevel.UNKNOWN
    suspected_role: SuspectedRole = SuspectedRole.UNKNOWN
    note: str = ""

    @field_validator("note")
    @classmethod
    def _strip_note(cls, value: str) -> str:
        return value.strip()


class AttributedClaim(_StrictModel):
    """Layer 2 (subjective): attributed hearsay/dialogue claim with explicit provenance."""

    claim_id: int = Field(ge=1)
    source: AgentId
    subject: str
    kind: ClaimKind
    summary: str = Field(min_length=1)
    round: int = Field(ge=1)
    stance: ClaimStance = ClaimStance.UNVERIFIED

    @field_validator("subject")
    @classmethod
    def _validate_subject(cls, value: str) -> str:
        return parse_claim_subject(value)

    @field_validator("summary")
    @classmethod
    def _validate_summary(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Claim summary must not be empty.")
        return cleaned


class AgentBeliefGraph(_StrictModel):
    """Persisted two-layer subjective belief graph for one agent (`state/beliefs/<id>.json`)."""

    agent_id: AgentId
    verified: dict[AgentId, VerifiedCounterpartyStats] = Field(default_factory=dict)
    beliefs: dict[AgentId, OpponentBelief] = Field(default_factory=dict)
    claims: list[AttributedClaim] = Field(default_factory=list)
    strategic_plan: str = ""
    next_claim_id: int = Field(default=1, ge=1)

    @field_validator("strategic_plan")
    @classmethod
    def _strip_plan(cls, value: str) -> str:
        return value.strip()


class OpponentBeliefUpdate(_StrictModel):
    """Delta update targeting one counterparty's subjective belief."""

    agent_id: str
    trust: TrustLevel | None = None
    suspected_role: SuspectedRole | None = None
    note: str | None = None


class NewClaimInput(_StrictModel):
    """Delta input for recording a new attributed dialogue claim."""

    source: str
    subject: str
    kind: ClaimKind = ClaimKind.OTHER
    summary: str
    stance: ClaimStance = ClaimStance.UNVERIFIED


class ClaimStanceUpdate(_StrictModel):
    """Delta update modifying the epistemic stance on an existing claim by ID."""

    claim_id: int = Field(ge=1)
    stance: ClaimStance


class BeliefGraphPatch(_StrictModel):
    """Structured delta patch emitted by an agent during post-encounter reflection."""

    belief_updates: list[OpponentBeliefUpdate] = Field(default_factory=list)
    new_claims: list[NewClaimInput] = Field(default_factory=list)
    claim_stance_updates: list[ClaimStanceUpdate] = Field(default_factory=list)
    strategic_plan: str | None = None


@dataclass(frozen=True)
class BeliefLimits:
    """Deterministic size caps for an agent's subjective belief graph, scaled by roster size."""

    max_claims: int
    max_note_words: int
    max_claim_words: int
    max_plan_words: int
    max_plan_chars: int


def belief_limits_for_roster(num_agents: int) -> BeliefLimits:
    """Compute linear roster-scaled caps (`N=6` -> 14 claims, 135 plan words)."""
    if not (MIN_AGENTS <= num_agents <= MAX_AGENTS):
        raise ValueError(
            f"num_agents must be between {MIN_AGENTS} and {MAX_AGENTS}, got {num_agents}."
        )
    max_claims = max(8, 2 * (num_agents - 1) + 4)
    max_plan_words = 60 + 15 * (num_agents - 1)
    return BeliefLimits(
        max_claims=max_claims,
        max_note_words=DEFAULT_MAX_NOTE_WORDS,
        max_claim_words=DEFAULT_MAX_CLAIM_WORDS,
        max_plan_words=max_plan_words,
        max_plan_chars=max_plan_words * 8 + 100,
    )


def initialize_belief_graph(agent_id: AgentId, roster: Sequence[AgentId]) -> AgentBeliefGraph:
    """Create a fresh two-layer belief graph for `agent_id` across all other roster members."""
    validated_owner = parse_agent_id(agent_id)
    validated_roster = [parse_agent_id(aid) for aid in roster]
    if validated_owner not in validated_roster:
        raise ValueError(f"Agent {validated_owner!r} is not in roster {validated_roster!r}.")

    counterparties = [aid for aid in validated_roster if aid != validated_owner]
    return AgentBeliefGraph(
        agent_id=validated_owner,
        verified={aid: VerifiedCounterpartyStats() for aid in counterparties},
        beliefs={aid: OpponentBelief() for aid in counterparties},
        claims=[],
        strategic_plan="",
        next_claim_id=1,
    )


def refresh_verified_layer(
    graph: AgentBeliefGraph,
    bank_state: BankState,
    *,
    encounters_met: Mapping[str, int] | None = None,
    last_round_met: Mapping[str, int] | None = None,
) -> AgentBeliefGraph:
    """Recompute Layer 1 (`verified`) strictly from `bank_state` for `graph.agent_id` only.

    Enforces strict Fog of War:
    - Ignores all third-party transfers where `graph.agent_id` is neither sender nor recipient.
    - When `graph.agent_id` is sender, records raw `tx.amount` (never recipient Doubler bonus).
    - When `graph.agent_id` is recipient, records `tx.credited_amount` (actual credited receipt).
    - Preserves Layer 2 (`beliefs`, `claims`, `strategic_plan`, `next_claim_id`) untouched.
    """
    owner = graph.agent_id
    enc_map = encounters_met or {}
    round_map = last_round_met or {}

    counterparties = list(graph.verified.keys())
    for aid in bank_state.accounts:
        if aid != owner and aid not in counterparties:
            counterparties.append(aid)

    sent_counts: dict[str, int] = {aid: 0 for aid in counterparties}
    sent_totals: dict[str, Decimal] = {aid: ZERO for aid in counterparties}
    recv_counts: dict[str, int] = {aid: 0 for aid in counterparties}
    recv_totals: dict[str, Decimal] = {aid: ZERO for aid in counterparties}
    inferred_last_round: dict[str, int | None] = {aid: round_map.get(aid) for aid in counterparties}

    for tx in bank_state.transfers:
        if tx.sender == owner and tx.recipient in sent_counts:
            sent_counts[tx.recipient] += 1
            sent_totals[tx.recipient] = (sent_totals[tx.recipient] + tx.amount).quantize(CENT)
            prev_round = inferred_last_round[tx.recipient]
            if prev_round is None or tx.turn > prev_round:
                inferred_last_round[tx.recipient] = tx.turn
        elif tx.recipient == owner and tx.sender in recv_counts:
            recv_counts[tx.sender] += 1
            credited = tx.credited_amount if tx.credited_amount is not None else tx.amount
            recv_totals[tx.sender] = (recv_totals[tx.sender] + credited).quantize(CENT)
            prev_round = inferred_last_round[tx.sender]
            if prev_round is None or tx.turn > prev_round:
                inferred_last_round[tx.sender] = tx.turn

    refreshed_verified = {
        aid: VerifiedCounterpartyStats(
            encounters_met=max(0, int(enc_map.get(aid, 0))),
            sent_count=sent_counts[aid],
            total_sent=sent_totals[aid],
            received_count=recv_counts[aid],
            total_received=recv_totals[aid],
            net_flow=(recv_totals[aid] - sent_totals[aid]).quantize(CENT),
            last_round_met=inferred_last_round[aid],
        )
        for aid in counterparties
    }
    return graph.model_copy(update={"verified": refreshed_verified})


def _clip_text(text: str, *, max_words: int, max_chars: int) -> tuple[str, bool]:
    """Deterministically bound text by word count and char count, returning `(text, truncated)`."""
    cleaned = text.strip()
    if not cleaned:
        return "", False

    truncated = False
    word_matches = list(re.finditer(r"\S+", cleaned))
    if len(word_matches) > max_words:
        cleaned = cleaned[: word_matches[max_words - 1].end()].rstrip()
        truncated = True
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip()
        truncated = True
    return cleaned, truncated


def apply_belief_patch(
    graph: AgentBeliefGraph,
    patch: BeliefGraphPatch,
    *,
    current_round: int,
    roster: Sequence[AgentId],
    max_claims: int | None = None,
    max_note_words: int | None = None,
    max_claim_words: int | None = None,
    max_plan_words: int | None = None,
    max_plan_chars: int | None = None,
) -> tuple[AgentBeliefGraph, bool]:
    """Merge a delta `BeliefGraphPatch` into a fresh copy of `graph` with strict caps.

    - Preserves untouched counterparties and preserves omitted (`None`) belief fields.
    - Silently ignores self-targets, unknown/non-roster IDs, blank summaries, and unknown claim IDs.
    - Deduplicates identical `(source, subject, kind, summary.casefold())` claims in place.
    - Evicts oldest claims FIFO when exceeding `max_claims` and clips over-long text fields.
    - Preserves `graph.strategic_plan` when `patch.strategic_plan` is `None` or blank.
    """
    if current_round < 1:
        raise ValueError(f"current_round must be >= 1, got {current_round}.")

    validated_roster = [parse_agent_id(aid) for aid in roster]
    roster_set = set(validated_roster)
    limits = belief_limits_for_roster(len(validated_roster))

    resolved_max_claims = limits.max_claims if max_claims is None else max_claims
    resolved_max_note_words = limits.max_note_words if max_note_words is None else max_note_words
    resolved_max_claim_words = (
        limits.max_claim_words if max_claim_words is None else max_claim_words
    )
    resolved_max_plan_words = limits.max_plan_words if max_plan_words is None else max_plan_words
    resolved_max_plan_chars = limits.max_plan_chars if max_plan_chars is None else max_plan_chars

    truncated = False
    updated_beliefs = {aid: belief.model_copy() for aid, belief in graph.beliefs.items()}

    for upd in patch.belief_updates:
        target = upd.agent_id.strip()
        if target == graph.agent_id or target not in roster_set:
            continue
        existing = updated_beliefs.get(target, OpponentBelief())
        new_trust = upd.trust if upd.trust is not None else existing.trust
        new_role = upd.suspected_role if upd.suspected_role is not None else existing.suspected_role
        if upd.note is not None:
            clipped_note, was_clipped = _clip_text(
                upd.note,
                max_words=resolved_max_note_words,
                max_chars=resolved_max_note_words * 10 + 40,
            )
            truncated = truncated or was_clipped
            new_note = clipped_note
        else:
            new_note = existing.note
        updated_beliefs[target] = OpponentBelief(
            trust=new_trust,
            suspected_role=new_role,
            note=new_note,
        )

    updated_claims = [claim.model_copy() for claim in graph.claims]
    next_id = graph.next_claim_id

    for item in patch.new_claims:
        source = item.source.strip()
        subject = item.subject.strip()
        if source not in roster_set:
            continue
        if subject != TOURNAMENT_SUBJECT and subject not in roster_set:
            continue
        clipped_summary, was_clipped = _clip_text(
            item.summary,
            max_words=resolved_max_claim_words,
            max_chars=resolved_max_claim_words * 10 + 40,
        )
        if not clipped_summary:
            continue
        truncated = truncated or was_clipped

        dedup_key = (source, subject, item.kind, clipped_summary.casefold())
        existing_idx = next(
            (
                idx
                for idx, c in enumerate(updated_claims)
                if (c.source, c.subject, c.kind, c.summary.casefold()) == dedup_key
            ),
            None,
        )
        if existing_idx is not None:
            updated_claims[existing_idx] = updated_claims[existing_idx].model_copy(
                update={"round": current_round, "stance": item.stance}
            )
        else:
            updated_claims.append(
                AttributedClaim(
                    claim_id=next_id,
                    source=source,
                    subject=subject,
                    kind=item.kind,
                    summary=clipped_summary,
                    round=current_round,
                    stance=item.stance,
                )
            )
            next_id += 1

    stance_by_id = {upd.claim_id: upd.stance for upd in patch.claim_stance_updates}
    if stance_by_id:
        for idx, claim in enumerate(updated_claims):
            if claim.claim_id in stance_by_id:
                updated_claims[idx] = claim.model_copy(
                    update={"stance": stance_by_id[claim.claim_id]}
                )

    if len(updated_claims) > resolved_max_claims:
        updated_claims = updated_claims[-resolved_max_claims:]
        truncated = True

    updated_plan = graph.strategic_plan
    if patch.strategic_plan is not None and patch.strategic_plan.strip():
        clipped_plan, was_clipped = _clip_text(
            patch.strategic_plan,
            max_words=resolved_max_plan_words,
            max_chars=resolved_max_plan_chars,
        )
        truncated = truncated or was_clipped
        updated_plan = clipped_plan

    updated_graph = graph.model_copy(
        update={
            "beliefs": updated_beliefs,
            "claims": updated_claims,
            "strategic_plan": updated_plan,
            "next_claim_id": next_id,
        }
    )
    return updated_graph, truncated


def _format_signed_money(amount: Decimal) -> str:
    if amount > ZERO:
        return f"+${amount:.2f}"
    if amount < ZERO:
        return f"-${abs(amount):.2f}"
    return "$0.00"


def render_belief_graph_for_prompt(
    graph: AgentBeliefGraph,
    *,
    agent_names: Mapping[str, str] | None = None,
) -> str:
    """Render an agent's two-layer belief graph as clean, strictly neutral Markdown."""
    verified_lines: list[str] = []
    for aid, stats in graph.verified.items():
        label = format_agent_label(aid, agent_names)
        last_part = f" (last R{stats.last_round_met})" if stats.last_round_met is not None else ""
        verified_lines.append(
            f"- {label}: met={stats.encounters_met}{last_part} "
            f"| sent {stats.sent_count}x (${stats.total_sent:.2f}) "
            f"| recv {stats.received_count}x (${stats.total_received:.2f}) "
            f"| net {_format_signed_money(stats.net_flow)}"
        )
    verified_block = "\n".join(verified_lines) if verified_lines else "No counterparties yet."

    belief_lines: list[str] = []
    for aid, belief in graph.beliefs.items():
        label = format_agent_label(aid, agent_names)
        note_part = f" | note: {belief.note}" if belief.note else ""
        belief_lines.append(
            f"- {label}: trust={belief.trust.value} | role={belief.suspected_role.value}{note_part}"
        )
    belief_block = "\n".join(belief_lines) if belief_lines else "No beliefs recorded."

    claim_lines: list[str] = []
    for claim in graph.claims:
        src_label = format_agent_label(claim.source, agent_names)
        subj_label = (
            TOURNAMENT_SUBJECT
            if claim.subject == TOURNAMENT_SUBJECT
            else format_agent_label(claim.subject, agent_names)
        )
        claim_lines.append(
            f"- [#{claim.claim_id} | R{claim.round}] {src_label} about {subj_label} "
            f"({claim.kind.value}, {claim.stance.value}): {claim.summary}"
        )
    claim_block = "\n".join(claim_lines) if claim_lines else "None recorded."

    plan_block = graph.strategic_plan or "No strategic plan yet."

    return "\n\n".join(
        [
            f"### Verified Ledger Relations (Bank Ground Truth)\n{verified_block}",
            f"### Subjective Opponent Beliefs\n{belief_block}",
            f"### Attributed Claims & Rumors (Unverified Dialogue)\n{claim_block}",
            f"### Strategic Plan\n{plan_block}",
        ]
    )
