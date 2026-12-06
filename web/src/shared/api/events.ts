import { useEffect, useState } from "react";

import type { GamePhase } from "../ui/StateChip";
import { useApi } from "./apiContext";

/** One server-sent event. */
export interface ServerEvent {
  event: string;
  data: string;
}

/** Value of an SSE field line: everything after the colon, minus one leading space (the spec). */
function fieldValue(line: string, name: string): string {
  const value = line.slice(name.length + 1);
  return value.startsWith(" ") ? value.slice(1) : value;
}

/** Parse a server-sent event stream (comments and pings are skipped). */
export async function* readServerEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<ServerEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let event = "message";
  let data: string[] = [];
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      if (line === "") {
        if (data.length > 0) yield { event, data: data.join("\n") };
        event = "message";
        data = [];
      } else if (line.startsWith("event:")) {
        event = fieldValue(line, "event");
      } else if (line.startsWith("data:")) {
        data.push(fieldValue(line, "data"));
      }
    }
  }
}

const PHASES: Record<string, GamePhase> = {
  idle: "idle",
  champ_select: "champSelect",
  loading: "loading",
  in_game: "inGame",
  post_game: "postGame",
};
const RETRY_MIN_MS = 1_000;
const RETRY_MAX_MS = 30_000;

/** Phase carried by a `phase` event, if it is one the UI knows (malformed payloads are ignored). */
export function phaseOf(message: ServerEvent): GamePhase | null {
  if (message.event !== "phase") return null;
  let payload: unknown;
  try {
    payload = JSON.parse(message.data);
  } catch {
    return null;
  }
  if (typeof payload !== "object" || payload === null || !("phase" in payload)) return null;
  const { phase } = payload;
  return typeof phase === "string" ? (PHASES[phase] ?? null) : null;
}

/**
 * Current game phase from `GET /api/events`, read with fetch streaming so the token header is sent
 * (docs/SECURITY_MODEL.md). Reconnects with backoff; "idle" until the first event.
 */
export function useGamePhase(): GamePhase {
  const api = useApi();
  const [phase, setPhase] = useState<GamePhase>("idle");
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let retryMs = RETRY_MIN_MS;
    const connect = async () => {
      try {
        const { data } = await api.GET("/api/events", {
          parseAs: "stream",
          signal: controller.signal,
        });
        if (data) {
          for await (const message of readServerEvents(data)) {
            const next = phaseOf(message);
            if (next !== null) setPhase(next);
            retryMs = RETRY_MIN_MS;
          }
        }
      } catch {
        // Network errors and aborts end this attempt; the retry below handles both.
      }
      if (!controller.signal.aborted) {
        timer = setTimeout(() => void connect(), retryMs);
        retryMs = Math.min(retryMs * 2, RETRY_MAX_MS);
      }
    };
    void connect();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [api]);
  return phase;
}
