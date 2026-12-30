import type {
  AgentDeleteResponse,
  AgentDetail,
  AgentPromptPreviewResponse,
  AgentStatus,
  AgentSummary,
  AgentTier,
  ArenaInfoResponse,
  AuthResponse,
  IconInfo,
  LeaderboardResponse,
  SchedulerStatus,
  SchedulerTriggerResponse,
  TournamentDetail,
  TournamentListItem,
  TournamentOmniscientReplay,
  TournamentPovReplay,
  TournamentStatus,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      const first = body.detail[0] as { msg?: unknown };
      if (typeof first.msg === "string") {
        return first.msg;
      }
    }
  } catch {
    // Fall through to status text
  }
  return response.statusText || `HTTP ${response.status}`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(path, {
    ...init,
    credentials: "include",
    headers,
  });

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export interface ListAgentsParams {
  tier?: AgentTier | undefined;
  status?: AgentStatus | undefined;
  mine?: boolean | undefined;
  search?: string | undefined;
}

export const arenaApi = {
  getArenaInfo(): Promise<ArenaInfoResponse> {
    return requestJson<ArenaInfoResponse>("/api/arena/info");
  },

  getPromptPreview(): Promise<AgentPromptPreviewResponse> {
    return requestJson<AgentPromptPreviewResponse>("/api/arena/prompt-preview");
  },

  listIcons(): Promise<IconInfo[]> {
    return requestJson<IconInfo[]>("/api/icons");
  },

  getLeaderboard(limit = 10, activeOnly = false): Promise<LeaderboardResponse> {
    const params = new URLSearchParams({ limit: String(limit) });
    if (activeOnly) {
      params.set("active_only", "true");
    }
    return requestJson<LeaderboardResponse>(`/api/leaderboard?${params.toString()}`);
  },

  getMe(): Promise<AuthResponse> {
    return requestJson<AuthResponse>("/api/auth/me");
  },

  register(username: string, password: string): Promise<AuthResponse> {
    return requestJson<AuthResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
  },

  login(username: string, password: string): Promise<AuthResponse> {
    return requestJson<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
  },

  logout(): Promise<{ ok: boolean }> {
    return requestJson<{ ok: boolean }>("/api/auth/logout", {
      method: "POST",
    });
  },

  listAgents(params?: ListAgentsParams): Promise<AgentSummary[]> {
    const query = new URLSearchParams();
    if (params?.tier) {
      query.set("tier", params.tier);
    }
    if (params?.status) {
      query.set("status", params.status);
    }
    if (params?.mine) {
      query.set("mine", "true");
    }
    if (params?.search && params.search.trim()) {
      query.set("search", params.search.trim());
    }
    const qs = query.toString();
    return requestJson<AgentSummary[]>(qs ? `/api/agents?${qs}` : "/api/agents");
  },

  getAgent(agentId: string): Promise<AgentDetail> {
    return requestJson<AgentDetail>(`/api/agents/${encodeURIComponent(agentId)}`);
  },

  createAgent(payload: {
    name: string;
    icon_id: string;
    strategy_prompt: string;
  }): Promise<AgentDetail> {
    return requestJson<AgentDetail>("/api/agents", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  createAgentVersion(agentId: string, strategyPrompt: string): Promise<AgentDetail> {
    return requestJson<AgentDetail>(`/api/agents/${encodeURIComponent(agentId)}/versions`, {
      method: "POST",
      body: JSON.stringify({ strategy_prompt: strategyPrompt }),
    });
  },

  updateAgentStatus(agentId: string, status: AgentStatus): Promise<AgentDetail> {
    return requestJson<AgentDetail>(`/api/agents/${encodeURIComponent(agentId)}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
  },

  listTournaments(limit = 30, status?: TournamentStatus): Promise<TournamentListItem[]> {
    const query = new URLSearchParams({ limit: String(limit) });
    if (status) {
      query.set("status", status);
    }
    return requestJson<TournamentListItem[]>(`/api/tournaments?${query.toString()}`);
  },

  getTournament(tournamentId: string): Promise<TournamentDetail> {
    return requestJson<TournamentDetail>(`/api/tournaments/${encodeURIComponent(tournamentId)}`);
  },

  getTournamentPov(tournamentId: string, agentId: string): Promise<TournamentPovReplay> {
    return requestJson<TournamentPovReplay>(
      `/api/tournaments/${encodeURIComponent(tournamentId)}/pov/${encodeURIComponent(agentId)}`,
    );
  },

  getTournamentOmniscient(tournamentId: string): Promise<TournamentOmniscientReplay> {
    return requestJson<TournamentOmniscientReplay>(
      `/api/tournaments/${encodeURIComponent(tournamentId)}/omniscient`,
    );
  },

  pauseScheduler(reason?: string): Promise<SchedulerStatus> {
    return requestJson<SchedulerStatus>("/api/dev/scheduler/pause", {
      method: "POST",
      body: JSON.stringify(reason ? { reason } : {}),
    });
  },

  resumeScheduler(): Promise<SchedulerStatus> {
    return requestJson<SchedulerStatus>("/api/dev/scheduler/resume", {
      method: "POST",
    });
  },

  triggerScheduler(seed?: number): Promise<SchedulerTriggerResponse> {
    return requestJson<SchedulerTriggerResponse>("/api/dev/scheduler/trigger", {
      method: "POST",
      body: JSON.stringify(seed !== undefined ? { seed } : {}),
    });
  },

  deleteDevAgent(agentId: string): Promise<AgentDeleteResponse> {
    return requestJson<AgentDeleteResponse>(
      `/api/dev/agents/${encodeURIComponent(agentId)}`,
      { method: "DELETE" },
    );
  },
};
