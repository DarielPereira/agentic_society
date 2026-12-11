import { describe, expect, it } from "vitest";
import { parseArenaUrlState, serializeArenaUrlState } from "../src/lib/urlState";

describe("urlState", () => {
  it("defaults to agents tab when query string is empty or invalid", () => {
    expect(parseArenaUrlState("")).toEqual({
      tab: "agents",
      agentId: null,
      matchId: null,
      povAgentId: null,
    });
    expect(parseArenaUrlState("?tab=invalid")).toEqual({
      tab: "agents",
      agentId: null,
      matchId: null,
      povAgentId: null,
    });
  });

  it("parses and round-trips tab, agent, match, and pov parameters", () => {
    const parsed = parseArenaUrlState("?tab=tournaments&match=trn_123&pov=agt_99&agent=agt_5");
    expect(parsed).toEqual({
      tab: "tournaments",
      agentId: "agt_5",
      matchId: "trn_123",
      povAgentId: "agt_99",
    });

    expect(serializeArenaUrlState(parsed)).toBe(
      "?tab=tournaments&agent=agt_5&match=trn_123&pov=agt_99",
    );
  });

  it("omits null/blank parameters on serialization", () => {
    expect(
      serializeArenaUrlState({
        tab: "agents",
        agentId: "agent_1",
        matchId: null,
        povAgentId: null,
      }),
    ).toBe("?tab=agents&agent=agent_1");
  });
});
