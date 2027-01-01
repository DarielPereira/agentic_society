export type ScoringMode = "live" | "mock";
export type AgentTier = "system" | "free" | "registered";
export type AgentStatus = "active" | "retired";
export type AgentDeleteMode = "hard_deleted" | "scrubbed_and_retired";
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

export interface AgentDeleteResponse {
  agent_id: string;
  mode: AgentDeleteMode;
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
  global_rank?: number | null;
  total_ranked_agents?: number;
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

export interface TournamentProgress {
  completed_steps: number;
  total_steps: number;
  completed_encounters: number;
  total_encounters: number;
  started_at: string;
}

export interface SchedulerStatus {
  enabled: boolean;
  paused: boolean;
  pause_reason: string | null;
  running_tournament_id: string | null;
  running_progress?: TournamentProgress | null;
  next_run_at: string | null;
  last_run_at: string | null;
  interval_minutes: number;
  live_matches_today: number;
  max_live_matches_per_day: number;
}

export interface ArenaInfoResponse {
  name: string;
  scoring_mode: ScoringMode;
  llm_provider?: string;
  llm_model?: string;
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
  current_balance?: string | null;
  final_balance: string | null;
  pre_elimination_balance?: string | null;
  total_sent?: string | null;
  total_received?: string | null;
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
  total_encounters?: number;
  completed_encounters?: number;
  total_steps?: number;
  completed_steps?: number;
  doubler_agent_id: string | null;
  winner_agent_id: string | null;
  winner_name: string | null;
  winner_balance: string | null;
  participants: TournamentParticipantSummary[];
}

export interface AgentBalanceSeries {
  agent_id: string;
  encounter_count: number;
  balances: string[];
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
  total_steps?: number;
  completed_steps?: number;
  doubler_agent_id: string | null;
  error_message: string | null;
  participants: TournamentParticipantSummary[];
  balance_history?: AgentBalanceSeries[];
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

export type TransferStatus = "none" | "succeeded" | "rejected";
export type TrustLevel = "unknown" | "hostile" | "low" | "medium" | "high";
export type SuspectedRole =
  | "unknown"
  | "regular"
  | "possible_doubler"
  | "likely_doubler"
  | "doubler";
export type ClaimKind =
  | "claimed_doubler"
  | "accused_defector"
  | "reported_payout"
  | "alliance_offer"
  | "future_promise"
  | "role_claim"
  | "deal"
  | "rumor"
  | "betrayal"
  | "other";
export type ClaimStance =
  | "unverified"
  | "believed"
  | "doubted"
  | "contradicted"
  | "plausible"
  | "verified"
  | "disputed"
  | "false";

export interface VerifiedCounterpartyStats {
  encounters_met: number;
  sent_count: number;
  total_sent: string;
  received_count: number;
  total_received: string;
  net_flow: string;
  last_round_met: number | null;
}

export interface OpponentBelief {
  trust: TrustLevel;
  suspected_role: SuspectedRole;
  note: string;
}

export interface AttributedClaim {
  claim_id: number;
  source: string;
  subject: string;
  kind: ClaimKind;
  summary: string;
  round: number;
  stance: ClaimStance;
}

export interface AgentBeliefGraph {
  agent_id: string;
  verified: Record<string, VerifiedCounterpartyStats>;
  beliefs: Record<string, OpponentBelief>;
  claims: AttributedClaim[];
  strategic_plan: string;
  next_claim_id: number;
}

export interface BeliefSnapshotRecord {
  round_num: number;
  encounter_num: number;
  agent_id: string;
  belief_graph: AgentBeliefGraph;
  truncated: boolean;
  fallback_reason: string | null;
  created_at: string;
}

export interface ReplayStep {
  step: number;
  speaker_agent_id: string;
  speaker_name: string;
  counterparty_agent_id: string;
  counterparty_name: string;
  private_thought: string | null;
  public_message: string;
  transfer_status: TransferStatus;
  transfer_amount: string | null;
  fee_amount: string | null;
  minted_bonus: string | null;
  credited_amount: string | null;
  rejection_reason: string | null;
  fallback_reason: string | null;
  created_at: string;
}

export interface ReplayEncounter {
  round_num: number;
  encounter_num: number;
  opener_agent_id: string;
  opener_name: string;
  responder_agent_id: string;
  responder_name: string;
  started_at: string;
  completed_at: string | null;
  steps: ReplayStep[];
  belief_snapshot: BeliefSnapshotRecord | null;
}

export interface TournamentPovReplay {
  tournament_id: string;
  status: TournamentStatus;
  agent_id: string;
  agent_name: string;
  agent_icon_id: string;
  agent_tier: AgentTier;
  version_number: number;
  role: ParticipantRole;
  initial_balance: string;
  final_balance: string | null;
  final_rank: number | null;
  eliminated: boolean;
  participants: TournamentParticipantSummary[];
  encounters: ReplayEncounter[];
}

export interface OmniscientEncounter {
  round_num: number;
  encounter_num: number;
  opener_agent_id: string;
  opener_name: string;
  responder_agent_id: string;
  responder_name: string;
  started_at: string;
  completed_at: string | null;
  steps: ReplayStep[];
  belief_snapshots: Record<string, BeliefSnapshotRecord>;
}

export interface TournamentOmniscientReplay {
  tournament: TournamentDetail;
  encounters: OmniscientEncounter[];
}
