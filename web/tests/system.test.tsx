import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { emptyBackend, fakeFetch, jsonResponse, renderApp, RUNTIME } from "./utils";

const CHECKS = [
  {
    id: "league_client",
    title: "League client",
    status: "ok",
    summary: "Connected. Client phase: the home screen.",
    fix: null,
  },
  {
    id: "riot_key",
    title: "Riot API key",
    status: "fail",
    summary: "Refused by Riot.",
    fix: "Development keys expire every 24 hours.",
  },
];
const ROUTES = [
  { source: "Live Client", host: "127.0.0.1", port: 2999, result: "timeout", configured: true },
  { source: "LCU", host: "127.0.0.1", port: 54321, result: "connects", configured: true },
  {
    source: "LCU",
    host: "host.docker.internal",
    port: 54321,
    result: "unresolved",
    configured: false,
  },
];
const POLLED = {
  ...RUNTIME,
  sources: [
    {
      source: "LCU",
      polls: 120,
      errors: 3,
      error_rate: 0.025,
      last_latency_ms: 3.2,
      average_latency_ms: 4.25,
      last_error: "LCU unavailable: no answer in time",
    },
  ],
};

function backend(request: Request): Response {
  const path = new URL(request.url).pathname;
  if (path === "/api/system/checks") return jsonResponse(CHECKS);
  if (path === "/api/system/probe") return jsonResponse(ROUTES);
  if (path === "/api/system/runtime") return jsonResponse(POLLED);
  return emptyBackend(request);
}

function card(heading: HTMLElement): HTMLElement {
  const section = heading.closest("section");
  if (section === null) throw new Error("not in a card");
  return section;
}

describe("System page", () => {
  it("runs the checks on open and shows each fix, then runs them again on request", async () => {
    const user = userEvent.setup();
    const { fetchImpl, requests } = fakeFetch(backend);
    renderApp("/system", fetchImpl);
    const checks = card(await screen.findByRole("heading", { name: "Checks" }));
    expect(await within(checks).findByText("Refused by Riot.")).toBeInTheDocument();
    expect(within(checks).getByText("Failed")).toBeInTheDocument();
    expect(within(checks).getByText("Development keys expire every 24 hours.")).toBeInTheDocument();
    expect(within(checks).getByText("OK")).toBeInTheDocument();
    const runs = () => requests.filter((r) => r.url.endsWith("/api/system/checks")).length;
    expect(runs()).toBe(1);
    await user.click(within(checks).getByRole("button", { name: "Run again" }));
    await waitFor(() => {
      expect(runs()).toBe(2);
    });
  });

  it("probes the routes on request", async () => {
    const user = userEvent.setup();
    const { fetchImpl, requests } = fakeFetch(backend);
    renderApp("/system", fetchImpl);
    const probe = card(await screen.findByRole("heading", { name: "Live probe" }));
    expect(requests.some((r) => r.url.endsWith("/api/system/probe"))).toBe(false);
    await user.click(within(probe).getByRole("button", { name: "Probe routes" }));
    const rows = await within(probe).findAllByRole("row");
    expect(rows.map((row) => row.textContent)).toEqual([
      "SourceRouteResult",
      "Live Client127.0.0.1:2999 · in useNo answer",
      "LCU127.0.0.1:54321 · in useConnects",
      "LCUhost.docker.internal:54321Unknown host",
    ]);
  });

  it("shows runtime figures and the last error of each source", async () => {
    renderApp("/system", fakeFetch(backend).fetchImpl);
    const runtime = card(await screen.findByRole("heading", { name: "Runtime" }));
    expect(
      await within(runtime).findByText(/120 polls · 2.5 % errors · 4.3 ms/),
    ).toBeInTheDocument();
    expect(within(runtime).getByText("LCU unavailable: no answer in time")).toBeInTheDocument();
    expect(within(runtime).getByText("100.0 MB")).toBeInTheDocument();
    expect(within(runtime).getByText("0:30")).toBeInTheDocument();
  });

  it("says when nothing was polled yet", async () => {
    renderApp("/system", fakeFetch().fetchImpl);
    const runtime = card(await screen.findByRole("heading", { name: "Runtime" }));
    expect(await within(runtime).findByText("No polls yet.")).toBeInTheDocument();
  });
});
