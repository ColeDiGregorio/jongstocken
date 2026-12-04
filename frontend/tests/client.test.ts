import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "../src/api/client";

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("a 204 (DELETE) gives null instead of failing on the empty body", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 204 })));
    await expect(api("/research/watchlist/AAPL", { method: "DELETE" })).resolves.toBeNull();
  });

  it("an error body becomes an ApiError with its code", async () => {
    const body = JSON.stringify({ code: "watchlist_full", message: "full" });
    vi.stubGlobal("fetch", vi.fn(async () => new Response(body, { status: 409 })));
    const err = await api("/research/watchlist/AAPL", { method: "PUT" }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).code).toBe("watchlist_full");
  });
});
