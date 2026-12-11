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
});
