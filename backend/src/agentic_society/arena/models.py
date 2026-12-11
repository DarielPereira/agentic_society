"""Pydantic v2 request and response schemas for the v0.4 Arena API."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from agentic_society.arena.config import ScoringMode

AgentTier = Literal["system", "free", "registered"]
AgentStatus = Literal["active", "retired"]
ParticipantRole = Literal["regular", "doubler"]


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

    prompt_visible: bool
    can_edit: bool
    can_toggle_status: bool
    strategy_prompt: str | None
    versions: list[AgentVersionSummary]
    tournaments: list[AgentTournamentHistoryItem]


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


class SchedulerStatus(BaseModel):
    """Public live status of the periodic server-side tournament scheduler."""

    enabled: bool
    paused: bool
    pause_reason: str | None
    running_tournament_id: str | None
    next_run_at: str | None
    last_run_at: str | None
    interval_minutes: int
    live_matches_today: int
    max_live_matches_per_day: int


class ArenaInfoResponse(BaseModel):
    """Single-source-of-truth arena configuration, economy rules, and pool stats."""

    name: str
    scoring_mode: ScoringMode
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
