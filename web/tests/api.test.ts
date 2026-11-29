import { describe, expect, it } from "vitest";
import { z } from "zod";

import { sameOriginBackend } from "../src/shared/api/backend";
import { ApiError, createApiClient } from "../src/shared/api/client";
import { readStored, writeStored } from "../src/shared/lib/storage";
import { fakeFetch, HEALTH } from "./utils";

describe("API client", () => {
  it("adds the bearer token when the backend has one", async () => {
    const { fetchImpl, requests } = fakeFetch();
    const api = createApiClient(
      { baseUrl: "http://127.0.0.1:4321", token: "secret-token" },
      fetchImpl,
    );
    const { data } = await api.GET("/api/health");
    expect(data).toEqual(HEALTH);
    expect(requests[0]?.url).toBe("http://127.0.0.1:4321/api/health");
    expect(requests[0]?.headers.get("Authorization")).toBe("Bearer secret-token");
  });

  it("sends no Authorization header without a token", async () => {
    const { fetchImpl, requests } = fakeFetch();
    await createApiClient({ baseUrl: "http://127.0.0.1:8765", token: null }, fetchImpl).GET(
      "/api/health",
    );
    expect(requests[0]?.headers.has("Authorization")).toBe(false);
  });

  it("uses the page origin in browser mode", () => {
    expect(sameOriginBackend({ origin: "http://127.0.0.1:8765" })).toEqual({
      baseUrl: "http://127.0.0.1:8765",
      token: null,
    });
  });

  it("ApiError keeps the status", () => {
    const error = new ApiError(503, "down");
    expect(error.status).toBe(503);
    expect(error.name).toBe("ApiError");
  });
});

describe("stored preferences", () => {
  it("round-trips valid values and falls back on missing, invalid or wrongly typed data", () => {
    const schema = z.boolean();
    expect(readStored("k", schema, false)).toBe(false);
    writeStored("k", true);
    expect(readStored("k", schema, false)).toBe(true);
    window.localStorage.setItem("k", "{not json");
    expect(readStored("k", schema, false)).toBe(false);
    window.localStorage.setItem("k", '"yes"');
    expect(readStored("k", schema, false)).toBe(false);
  });
});
