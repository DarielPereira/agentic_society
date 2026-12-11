export type ArenaTab = "tournaments" | "agents";

export interface ArenaUrlState {
  tab: ArenaTab;
  agentId: string | null;
  matchId: string | null;
  povAgentId: string | null;
}

function cleanParam(value: string | null): string | null {
  if (!value) {
    return null;
  }
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

export function parseArenaUrlState(search: string): ArenaUrlState {
  const params = new URLSearchParams(search);
  const rawTab = params.get("tab");
  const tab: ArenaTab = rawTab === "tournaments" ? "tournaments" : "agents";
  return {
    tab,
    agentId: cleanParam(params.get("agent")),
    matchId: cleanParam(params.get("match")),
    povAgentId: cleanParam(params.get("pov")),
  };
}

export function serializeArenaUrlState(state: ArenaUrlState): string {
  const params = new URLSearchParams();
  params.set("tab", state.tab);
  if (state.agentId) {
    params.set("agent", state.agentId);
  }
  if (state.matchId) {
    params.set("match", state.matchId);
  }
  if (state.povAgentId) {
    params.set("pov", state.povAgentId);
  }
  return `?${params.toString()}`;
}

export function syncArenaUrlState(state: ArenaUrlState): void {
  if (typeof window === "undefined") {
    return;
  }
  const nextQuery = serializeArenaUrlState(state);
  if (window.location.search !== nextQuery) {
    window.history.replaceState(null, "", `${window.location.pathname}${nextQuery}`);
  }
}
