"""Pydantic v2 request and response schemas for the v0.4 Arena API."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from agentic_society.arena.config import ScoringMode
from agentic_society.models import AgentBeliefGraph

AgentTier = Literal["system", "free", "registered"]
AgentStatus = Literal["active", "retired"]
AgentDeleteMode = Literal["hard_deleted", "scrubbed_and_retired"]
ParticipantRole = Literal["regular", "doubler"]
TournamentStatus = Literal["running", "completed", "failed"]
TransferStatus = Literal["none", "succeeded", "rejected"]


class RegisterRequest(BaseModel):
    """Request body for POST /api/auth/register."""

    model_config = ConfigDict(extra="forbid")

    username: str
    password: str


class LoginRequest(BaseModel):
    """Request body for POST /api/auth/login."""

    model_config = ConfigDict(extra="forbid")

    username: str
    password: str


class UserPublic(BaseModel):
    """Authenticated user metadata safe for API responses."""

    id: str
    username: str
    is_developer: bool
    active_agent_count: int
    max_active_agents: int


class AuthResponse(BaseModel):
    """Response wrapper for auth endpoints."""

    user: UserPublic | None


class IconInfo(BaseModel):
    """Curated Matrix-bit icon catalogue entry."""

    id: str
    label: str
    category: str


class AgentCreateRequest(BaseModel):
    """Request body for POST /api/agents."""

    model_config = ConfigDict(extra="forbid")

    name: str
    icon_id: str
    strategy_prompt: str


class AgentVersionCreateRequest(BaseModel):
    """Request body for POST /api/agents/{agent_id}/versions."""

    model_config = ConfigDict(extra="forbid")

    strategy_prompt: str


class AgentStatusUpdateRequest(BaseModel):
    """Request body for PATCH /api/agents/{agent_id}/status."""

    model_config = ConfigDict(extra="forbid")

    status: AgentStatus


class AgentStats(BaseModel):
    """Public rolling-window and all-time performance summary for an agent."""

    window_size: int
    matches_in_window: int
    all_time_matches: int
    rolling_avg_balance: str | None
    all_time_avg_balance: str | None
    rolling_win_rate: float
    rolling_survival_rate: float
    all_time_wins: int


class AgentVersionSummary(BaseModel):
    """Immutable prompt version snapshot with per-version tournament stats."""

    id: str
    version_number: int
    strategy_prompt: str
    created_at: str
    matches_played: int
    avg_balance: str | None
    win_rate: float


class AgentTournamentHistoryItem(BaseModel):
    """Public completed tournament result row for an agent."""

    tournament_id: str
    mode: ScoringMode
    completed_at: str
    final_rank: int
    final_balance: str
    eliminated: bool
    role: ParticipantRole
    version_number: int


class AgentSummary(BaseModel):
    """Public agent summary returned by GET /api/agents (never contains prompts)."""

    id: str
    name: str
    icon_id: str
    tier: AgentTier
    owner_username: str | None
    status: AgentStatus
    current_version_number: int
    created_at: str
    updated_at: str
    stats: AgentStats


class AgentDetail(AgentSummary):
    """Full agent detail returned by GET /api/agents/{agent_id} with visibility gating."""

    global_rank: int | None = None
    total_ranked_agents: int = 0
    prompt_visible: bool
    can_edit: bool
    can_toggle_status: bool
    strategy_prompt: str | None
    versions: list[AgentVersionSummary]
    tournaments: list[AgentTournamentHistoryItem]


class AgentDeleteResponse(BaseModel):
    """Response payload for DELETE /api/dev/agents/{agent_id}."""

    agent_id: str
    mode: AgentDeleteMode


class LeaderboardEntry(BaseModel):
    """Single ranked row in the rolling-window leaderboard."""

    rank: int
    agent_id: str
    name: str
    icon_id: str
    tier: AgentTier
    owner_username: str | None
    status: AgentStatus
    rolling_avg_balance: str
    all_time_avg_balance: str
    rolling_win_rate: float
    rolling_survival_rate: float
    matches_in_window: int
    all_time_matches: int


class LeaderboardResponse(BaseModel):
    """Response payload for GET /api/leaderboard."""

    scoring_mode: ScoringMode
    window_size: int
    min_matches: int
    entries: list[LeaderboardEntry]


class ArenaPoolCounts(BaseModel):
    """Live agent pool and tournament counts for the Top Block header."""

    total_active: int
    system_active: int
    free_active: int
    registered_active: int
    completed_tournaments: int


class TournamentProgress(BaseModel):
    """Live persisted step/encounter progress for an actively running tournament."""

    completed_steps: int
    total_steps: int
    completed_encounters: int
    total_encounters: int
    started_at: str


class SchedulerStatus(BaseModel):
    """Public live status of the periodic server-side tournament scheduler."""

    enabled: bool
    paused: bool
    pause_reason: str | None
    running_tournament_id: str | None
    running_progress: TournamentProgress | None = None
    next_run_at: str | None
    last_run_at: str | None
    interval_minutes: int
    live_matches_today: int
    max_live_matches_per_day: int


class ArenaInfoResponse(BaseModel):
    """Single-source-of-truth arena configuration, economy rules, and pool stats."""

    name: str
    scoring_mode: ScoringMode
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.5-flash-lite"
    agents_per_tournament: int
    num_rounds: int
    interactions_per_encounter: int
    initial_balance: str
    doubler_initial_balance: str
    num_doublers: int
    uncertain_doubler: bool
    doubler_probability_label: str
    transfer_fee_rate: str
    idle_decay_rate: str
    loser_redistribution: bool
    leaderboard_window: int
    leaderboard_min_matches: int
    max_prompt_chars: int
    max_active_registered_agents: int
    pool: ArenaPoolCounts
    scheduler: SchedulerStatus | None = None


class AgentPromptPreviewResponse(BaseModel):
    """Verbatim prompt templates and exact tool schemas sent to an agent during a tournament."""

    interaction_system_regular: str
    interaction_system_doubler: str
    interaction_user_template: str
    reflection_system_template: str
    reflection_user_template: str
    tools: dict[str, dict[str, object]]


class TournamentParticipantSummary(BaseModel):
    """Per-participant standing and visibility-gated role/POV metadata."""

    seat_index: int
    agent_id: str
    name: str
    icon_id: str
    tier: AgentTier
    owner_username: str | None
    version_number: int
    initial_balance: str
    current_balance: str | None = None
    final_balance: str | None
    pre_elimination_balance: str | None = None
    total_sent: str | None = None
    total_received: str | None = None
    final_rank: int | None
    eliminated: bool
    idle_decay_amount: str | None
    role: ParticipantRole | None
    pov_accessible: bool


class TournamentListItem(BaseModel):
    """Compact tournament feed row returned by GET /api/tournaments."""

    id: str
    mode: ScoringMode
    status: TournamentStatus
    seed: int | None
    started_at: str
    completed_at: str | None
    total_encounters: int = 0
    completed_encounters: int = 0
    total_steps: int = 0
    completed_steps: int = 0
    doubler_agent_id: str | None
    winner_agent_id: str | None
    winner_name: str | None
    winner_balance: str | None
    participants: list[TournamentParticipantSummary]


class AgentBalanceSeries(BaseModel):
    """Per-agent balance trajectory across that agent's encounters plus final settlement."""

    agent_id: str
    encounter_count: int
    balances: list[str]


class TournamentDetail(BaseModel):
    """Public tournament summary returned by GET /api/tournaments/{id}."""

    id: str
    mode: ScoringMode
    status: TournamentStatus
    seed: int | None
    started_at: str
    completed_at: str | None
    num_rounds: int
    interactions_per_encounter: int
    total_encounters: int
    completed_encounters: int
    total_steps: int = 0
    completed_steps: int = 0
    doubler_agent_id: str | None
    error_message: str | None
    participants: list[TournamentParticipantSummary]
    balance_history: list[AgentBalanceSeries] = Field(default_factory=list)


class ReplayStep(BaseModel):
    """Single interaction step inside a POV or omniscient tournament replay."""

    step: int
    speaker_agent_id: str
    speaker_name: str
    counterparty_agent_id: str
    counterparty_name: str
    private_thought: str | None
    public_message: str
    transfer_status: TransferStatus
    transfer_amount: str | None
    fee_amount: str | None
    minted_bonus: str | None
    credited_amount: str | None
    rejection_reason: str | None
    fallback_reason: str | None
    created_at: str


class BeliefSnapshotRecord(BaseModel):
    """Persisted post-encounter subjective belief graph snapshot for one agent."""

    round_num: int
    encounter_num: int
    agent_id: str
    belief_graph: AgentBeliefGraph
    truncated: bool
    fallback_reason: str | None
    created_at: str


class ReplayEncounter(BaseModel):
    """Single 1-on-1 encounter inside an agent's Fog-of-War POV replay."""

    round_num: int
    encounter_num: int
    opener_agent_id: str
    opener_name: str
    responder_agent_id: str
    responder_name: str
    started_at: str
    completed_at: str | None
    steps: list[ReplayStep]
    belief_snapshot: BeliefSnapshotRecord | None = None


class TournamentPovReplay(BaseModel):
    """Strict server-side Fog-of-War POV replay for a single participant."""

    tournament_id: str
    status: TournamentStatus
    agent_id: str
    agent_name: str
    agent_icon_id: str
    agent_tier: AgentTier
    version_number: int
    role: ParticipantRole
    initial_balance: str
    final_balance: str | None
    final_rank: int | None
    eliminated: bool
    participants: list[TournamentParticipantSummary]
    encounters: list[ReplayEncounter]


class OmniscientEncounter(BaseModel):
    """Unredacted encounter payload for developer omniscient inspection."""

    round_num: int
    encounter_num: int
    opener_agent_id: str
    opener_name: str
    responder_agent_id: str
    responder_name: str
    started_at: str
    completed_at: str | None
    steps: list[ReplayStep]
    belief_snapshots: dict[str, BeliefSnapshotRecord]


class TournamentOmniscientReplay(BaseModel):
    """Developer-only unredacted full tournament replay."""

    tournament: TournamentDetail
    encounters: list[OmniscientEncounter]


class SchedulerPauseRequest(BaseModel):
    """Optional pause reason for POST /api/dev/scheduler/pause."""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = None


class SchedulerTriggerRequest(BaseModel):
    """Optional seed override for POST /api/dev/scheduler/trigger."""

    model_config = ConfigDict(extra="forbid")

    seed: int | None = None


class SchedulerTriggerResponse(BaseModel):
    """Outcome of a developer-triggered tournament run."""

    tournament_id: str
    status: Literal["completed", "failed"]
    seed: int | None
    error_message: str | None
    is_spending_cap: bool
    scheduler: SchedulerStatus
