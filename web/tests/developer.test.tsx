import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { formatDuration, formatSize } from "../src/shared/lib/format";
import { emptyBackend, fakeFetch, jsonResponse, renderApp } from "./utils";

const RECORDING = {
  file_name: "wardlight-20261206-200000.jsonl.gz",
  created_at: "2026-12-06T20:00:00Z",
  duration_s: 1865,
  size_bytes: 3_250_000,
  anonymized: false,
};
const IDLE_REPLAY = {
  active: false,
  file_name: null,
  speed: null,
  position_s: 0,
  duration_s: 0,
  finished: false,
};

function backend(recordings: unknown[] = [RECORDING]) {
  let recorder = { enabled: false, forced: false, file_name: null, since: null };
  let replay: Record<string, unknown> = IDLE_REPLAY;
  let list = recordings;
  return (request: Request): Response | Promise<Response> => {
    const { pathname } = new URL(request.url);
    const method = request.method;
    if (pathname === "/api/recorder" && method === "PUT") {
      return request.json().then((body: { enabled: boolean }) => {
        recorder = { ...recorder, enabled: body.enabled };
        return jsonResponse(recorder);
      });
    }
    if (pathname === "/api/recorder") return jsonResponse(recorder);
    if (pathname === "/api/recordings") return jsonResponse(list);
    if (pathname === "/api/replay" && method === "POST") {
      return request.json().then((body: { file_name: string; speed: string }) => {
        replay = { ...IDLE_REPLAY, active: true, ...body, position_s: 65, duration_s: 1865 };
        return jsonResponse(replay);
      });
    }
    if (pathname === "/api/replay" && method === "DELETE") {
      replay = IDLE_REPLAY;
      return jsonResponse(replay);
    }
    if (pathname === "/api/replay") return jsonResponse(replay);
    if (pathname.startsWith("/api/recordings/") && method === "DELETE") {
      list = [];
      return new Response(null, { status: 204 });
    }
    return emptyBackend(request);
  };
}

function asyncFetch(handler: (request: Request) => Response | Promise<Response>) {
  const requests: Request[] = [];
  const fetchImpl = (request: Request) => {
    requests.push(request.clone());
    return Promise.resolve(handler(request));
  };
  return { fetchImpl, requests };
}

function paths(requests: Request[]): string[] {
  return requests.map((request) => `${request.method} ${new URL(request.url).pathname}`);
}

async function openDeveloper() {
  const user = userEvent.setup();
  await user.click(await screen.findByText(/Record games, replay them/));
  return user;
}

describe("Settings > Developer", () => {
  it("is collapsed and asks nothing until opened, then turns recording on", async () => {
    const { fetchImpl, requests } = asyncFetch(backend());
    renderApp("/settings", fetchImpl);
    await screen.findByText(/Record games, replay them/);
    expect(paths(requests)).not.toContain("GET /api/recorder");
    const user = await openDeveloper();
    const toggle = await screen.findByRole("checkbox", { name: "Record games" });
    expect(await screen.findByText(/^Off\./)).toBeInTheDocument();
    await user.click(toggle);
    expect(await screen.findByText(/^On: the next game is recorded/)).toBeInTheDocument();
    expect(toggle).toBeChecked();
  });

  it("lists recordings and replays one at the chosen speed, then stops", async () => {
    const { fetchImpl, requests } = asyncFetch(backend());
    renderApp("/settings", fetchImpl);
    const user = await openDeveloper();
    const row = (await screen.findByText(RECORDING.file_name)).closest("li");
    if (row === null) throw new Error("no row");
    expect(row).toHaveTextContent("31:05 · 3.1 MB");
    await user.selectOptions(screen.getByLabelText("Replay speed"), "instant");
    await user.click(within(row).getByRole("button", { name: "Replay" }));
    expect(await screen.findByText(/^Replaying wardlight-/)).toBeInTheDocument();
    expect(screen.getByText(/^at Instant/)).toBeInTheDocument();
    expect(screen.getByText(/1:05 \/ 31:05/)).toBeInTheDocument();
    const posted = requests.find((r) => r.method === "POST" && r.url.endsWith("/api/replay"));
    expect(await posted?.json()).toEqual({ file_name: RECORDING.file_name, speed: "instant" });
    await user.click(screen.getByRole("button", { name: "Stop replay" }));
    expect(paths(requests)).toContain("DELETE /api/replay");
  });

  it("deletes only after a second click", async () => {
    const { fetchImpl, requests } = asyncFetch(backend());
    renderApp("/settings", fetchImpl);
    const user = await openDeveloper();
    const row = (await screen.findByText(RECORDING.file_name)).closest("li");
    if (row === null) throw new Error("no row");
    await user.click(within(row).getByRole("button", { name: "Delete" }));
    expect(paths(requests).some((path) => path.startsWith("DELETE /api/recordings/"))).toBe(false);
    await user.click(within(row).getByRole("button", { name: "Delete for good?" }));
    expect(await screen.findByText(/No recordings yet/)).toBeInTheDocument();
  });

  it("says when there is nothing recorded yet", async () => {
    renderApp("/settings", fakeFetch(backend([]) as (request: Request) => Response).fetchImpl);
    await openDeveloper();
    expect(await screen.findByText(/No recordings yet/)).toBeInTheDocument();
  });
});

describe("formatting", () => {
  it("formats durations and sizes", () => {
    expect([formatDuration(0), formatDuration(65.9), formatDuration(3725)]).toEqual([
      "0:00",
      "1:05",
      "1:02:05",
    ]);
    expect([formatSize(2048), formatSize(3_250_000)]).toEqual(["2.0 KB", "3.1 MB"]);
  });
});
