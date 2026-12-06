import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { phaseOf, readServerEvents, type ServerEvent } from "../src/shared/api/events";

/** One field value: any text without line breaks (multi-byte characters included). */
const value = fc.string({ unit: "binary", maxLength: 24 }).filter((text) => !/[\r\n]/.test(text));
interface GeneratedEvent {
  event: string;
  lines: string[];
  pingBefore: boolean;
}

const serverEvent: fc.Arbitrary<GeneratedEvent> = fc.record({
  event: fc.oneof(fc.constant("message"), fc.stringMatching(/^[a-z_]{1,12}$/)),
  lines: fc.array(value, { minLength: 1, maxLength: 3 }),
  pingBefore: fc.boolean(),
});

/** Write events the way sse-starlette does, with the given line ending and optional pings. */
function serialize(events: readonly GeneratedEvent[], eol: string): string {
  return events
    .map(({ event, lines, pingBefore }) => {
      const ping = pingBefore ? `: ping${eol}${eol}` : "";
      const name = event === "message" ? "" : `event: ${event}${eol}`;
      return `${ping}${name}${lines.map((line) => `data: ${line}${eol}`).join("")}${eol}`;
    })
    .join("");
}

/** Cut the bytes at arbitrary offsets, including inside multi-byte characters. */
function chunked(bytes: Uint8Array, cuts: readonly number[]): ReadableStream<Uint8Array> {
  const offsets = [...new Set(cuts.map((cut) => cut % (bytes.length + 1)))].sort((a, b) => a - b);
  const bounds = [0, ...offsets, bytes.length];
  return new ReadableStream({
    start(controller) {
      for (let i = 1; i < bounds.length; i++) {
        controller.enqueue(bytes.slice(bounds[i - 1], bounds[i]));
      }
      controller.close();
    },
  });
}

async function collect(body: ReadableStream<Uint8Array>): Promise<ServerEvent[]> {
  const events: ServerEvent[] = [];
  for await (const event of readServerEvents(body)) events.push(event);
  return events;
}

describe("server-sent events (properties)", () => {
  it("yields the same events however the stream is chunked", async () => {
    await fc.assert(
      fc.asyncProperty(
        fc.array(serverEvent, { maxLength: 5 }),
        fc.constantFrom("\n", "\r\n"),
        fc.array(fc.nat(), { maxLength: 12 }),
        async (events, eol, cuts) => {
          const bytes = new TextEncoder().encode(serialize(events, eol));
          const parsed = await collect(chunked(bytes, cuts));
          expect(parsed).toEqual(
            events.map(({ event, lines }) => ({ event, data: lines.join("\n") })),
          );
        },
      ),
    );
  });

  it("never throws on any event and only returns known phases", () => {
    const known = new Set(["idle", "champSelect", "loading", "inGame", "postGame", null]);
    fc.assert(
      fc.property(
        fc.oneof(fc.constant("phase"), fc.string()),
        fc.oneof(fc.string(), fc.json(), fc.constant('{"phase":"in_game"}')),
        (event, data) => {
          expect(known.has(phaseOf({ event, data }))).toBe(true);
        },
      ),
    );
  });
});
