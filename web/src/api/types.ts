export type ScoringMode = "live" | "mock";
export type AgentTier = "system" | "free" | "registered";
export type AgentStatus = "active" | "retired";
export type ParticipantRole = "regular" | "doubler";
export type TournamentStatus = "running" | "completed" | "failed";

export interface UserPublic {
  id: string;
  username: string;
  is_developer: boolean;
  active_agent_count: number;
  max_active_agents: number;
}

export interface AuthResponse {
  user: UserPublic | null;
}

export interface IconInfo {
  id: string;
  label: string;
  category: string;
}

export interface AgentStats {
  window_size: number;
  matches_in_window: number;
  all_time_matches: number;
  rolling_avg_balance: string | null;
  all_time_avg_balance: string | null;
  rolling_win_rate: number;
  rolling_survival_rate: number;
  all_time_wins: number;
}

export interface AgentVersionSummary {
  id: string;
  version_number: number;
  strategy_prompt: string;
  created_at: string;
  matches_played: number;
  avg_balance: string | null;
  win_rate: number;
}

export interface AgentTournamentHistoryItem {
  tournament_id: string;
  mode: ScoringMode;
  completed_at: string;
  final_rank: number;
  final_balance: string;
  eliminated: boolean;
  role: ParticipantRole;
  version_number: number;
}

export interface AgentSummary {
  id: string;
  name: string;
  icon_id: string;
  tier: AgentTier;
  owner_username: string | null;
  status: AgentStatus;
  current_version_number: number;
  created_at: string;
  updated_at: string;
  stats: AgentStats;
}

export interface AgentDetail extends AgentSummary {
  prompt_visible: boolean;
  can_edit: boolean;
  can_toggle_status: boolean;
  strategy_prompt: string | null;
  versions: AgentVersionSummary[];
  tournaments: AgentTournamentHistoryItem[];
}

export interface LeaderboardEntry {
  rank: number;
  agent_id: string;
  name: string;
  icon_id: string;
  tier: AgentTier;
  owner_username: string | null;
  status: AgentStatus;
  rolling_avg_balance: string;
  all_time_avg_balance: string;
  rolling_win_rate: number;
  rolling_survival_rate: number;
  matches_in_window: number;
  all_time_matches: number;
}

export interface LeaderboardResponse {
  scoring_mode: ScoringMode;
  window_size: number;
  min_matches: number;
  entries: LeaderboardEntry[];
}

export interface ArenaPoolCounts {
  total_active: number;
  system_active: number;
  free_active: number;
  registered_active: number;
  completed_tournaments: number;
}

export interface SchedulerStatus {
  enabled: boolean;
  paused: boolean;
  pause_reason: string | null;
  running_tournament_id: string | null;
  next_run_at: string | null;
  last_run_at: string | null;
  interval_minutes: number;
  live_matches_today: number;
  max_live_matches_per_day: number;
}

export interface ArenaInfoResponse {
  name: string;
  scoring_mode: ScoringMode;
  agents_per_tournament: number;
  num_rounds: number;
  interactions_per_encounter: number;
  initial_balance: string;
  doubler_initial_balance: string;
  num_doublers: number;
  uncertain_doubler: boolean;
  doubler_probability_label: string;
  transfer_fee_rate: string;
  idle_decay_rate: string;
  loser_redistribution: boolean;
  leaderboard_window: number;
  leaderboard_min_matches: number;
  max_prompt_chars: number;
  max_active_registered_agents: number;
  pool: ArenaPoolCounts;
  scheduler: SchedulerStatus | null;
}

export interface TournamentParticipantSummary {
  seat_index: number;
  agent_id: string;
  name: string;
  icon_id: string;
  tier: AgentTier;
  owner_username: string | null;
  version_number: number;
  initial_balance: string;
  final_balance: string | null;
  final_rank: number | null;
  eliminated: boolean;
  idle_decay_amount: string | null;
  role: ParticipantRole | null;
  pov_accessible: boolean;
}

export interface TournamentListItem {
  id: string;
  mode: ScoringMode;
  status: TournamentStatus;
  seed: number | null;
  started_at: string;
  completed_at: string | null;
  doubler_agent_id: string | null;
  winner_agent_id: string | null;
  winner_name: string | null;
  winner_balance: string | null;
  participants: TournamentParticipantSummary[];
}

export interface TournamentDetail {
  id: string;
  mode: ScoringMode;
  status: TournamentStatus;
  seed: number | null;
  started_at: string;
  completed_at: string | null;
  num_rounds: number;
  interactions_per_encounter: number;
  total_encounters: number;
  completed_encounters: number;
  doubler_agent_id: string | null;
  error_message: string | null;
  participants: TournamentParticipantSummary[];
}

export interface SchedulerTriggerResponse {
  tournament_id: string;
  status: "completed" | "failed";
  seed: number | null;
  error_message: string | null;
  is_spending_cap: boolean;
  scheduler: SchedulerStatus;
}

export interface AgentPromptPreviewResponse {
  interaction_system_regular: string;
  interaction_system_doubler: string;
  interaction_user_template: string;
  reflection_system_template: string;
  reflection_user_template: string;
  tools: Record<string, Record<string, unknown>>;
}
