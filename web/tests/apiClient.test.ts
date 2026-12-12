import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, arenaApi } from "../src/api/client";

describe("arenaApi", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sends credentials include and query params for listAgents", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const agents = await arenaApi.listAgents({
      tier: "registered",
      status: "active",
      mine: true,
      search: "viper",
    });

    expect(agents).toEqual([]);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/agents?tier=registered&status=active&mine=true&search=viper",
      expect.objectContaining({
        credentials: "include",
      }),
    );
  });

  it("extracts server detail message into typed ApiError on 409/429", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Agent name 'Viper' is already taken." }), {
        status: 409,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      arenaApi.createAgent({
        name: "Viper",
        icon_id: "byte_viper",
        strategy_prompt: "Test prompt",
      }),
    ).rejects.toMatchObject({
      name: "ApiError",
      status: 409,
      detail: "Agent name 'Viper' is already taken.",
    });

    try {
      await arenaApi.createAgent({
        name: "Viper",
        icon_id: "byte_viper",
        strategy_prompt: "Test prompt",
      });
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
    }
  });

  it("fetches POV and developer omniscient tournament replays with credentials include", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ ok: true }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await arenaApi.getTournamentPov("trn_42", "agent_1");
    await arenaApi.getTournamentOmniscient("trn_42");

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "/api/tournaments/trn_42/pov/agent_1",
      expect.objectContaining({ credentials: "include" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "/api/tournaments/trn_42/omniscient",
      expect.objectContaining({ credentials: "include" }),
    );
  });
});
