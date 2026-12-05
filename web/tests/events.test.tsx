import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { phaseOf, readServerEvents } from "../src/shared/api/events";
import { fakeFetch, HEALTH, jsonResponse, renderApp } from "./utils";

function streamOf(...chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

async function collect(body: ReadableStream<Uint8Array>) {
  const events = [];
  for await (const event of readServerEvents(body)) events.push(event);
  return events;
}

describe("server-sent events", () => {
  it("parses events split across chunks and skips pings", async () => {
    const events = await collect(
      streamOf(': ping\r\n\r\nevent: phase\r\ndata: {"phase":', ' "in_game"}\r\n\r\ndata: x\n\n'),
    );
    expect(events).toEqual([
      { event: "phase", data: '{"phase": "in_game"}' },
      { event: "message", data: "x" },
    ]);
  });

  it("maps phase events to UI phases and ignores the rest", () => {
    expect(phaseOf({ event: "phase", data: '{"phase":"champ_select"}' })).toBe("champSelect");
    expect(phaseOf({ event: "phase", data: '{"phase":"unknown"}' })).toBeNull();
    expect(phaseOf({ event: "other", data: '{"phase":"in_game"}' })).toBeNull();
    expect(phaseOf({ event: "phase", data: "[]" })).toBeNull();
  });

  it("shows the phase from the event stream in the top bar", async () => {
    const { fetchImpl, requests } = fakeFetch((request) =>
      new URL(request.url).pathname === "/api/events"
        ? new Response(streamOf('event: phase\ndata: {"phase": "in_game"}\n\n'), {
            headers: { "Content-Type": "text/event-stream" },
          })
        : jsonResponse(HEALTH),
    );
    renderApp("/game", fetchImpl);
    expect(await screen.findByText("In game")).toBeInTheDocument();
    expect(requests.some((request) => new URL(request.url).pathname === "/api/events")).toBe(true);
  });
});
