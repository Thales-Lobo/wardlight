import { QueryClient } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter } from "react-router";

import { App } from "../src/app/App";
import { routes } from "../src/app/routes";
import { createApiClient, type FetchLike } from "../src/shared/api/client";
import { initI18n } from "../src/shared/i18n";

export const HEALTH = { status: "ok", version: "1.2.3", runtime: "native" } as const;

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export const RIOT_KEY_MISSING = { state: "missing", checked_at: null, detail: null } as const;

export const RUNTIME = {
  sources: [],
  cpu_percent: 0.5,
  rss_bytes: 100 * 1024 * 1024,
  database_bytes: 4096,
  uptime_s: 30,
};

/** A healthy backend with nothing configured (no keys, so no Riot key either). */
export function emptyBackend(request: Request): Response {
  const path = new URL(request.url).pathname;
  if (path === "/api/secrets") return jsonResponse([]);
  if (path === "/api/riot/key") return jsonResponse(RIOT_KEY_MISSING);
  if (path === "/api/system/checks" || path === "/api/system/probe") return jsonResponse([]);
  if (path === "/api/system/runtime") return jsonResponse(RUNTIME);
  return jsonResponse(HEALTH);
}

/** Fake backend: answers like `emptyBackend` unless given a handler, records requests. */
export function fakeFetch(handler: (request: Request) => Response = emptyBackend) {
  const requests: Request[] = [];
  const fetchImpl: FetchLike = (request) => {
    requests.push(request);
    return Promise.resolve(handler(request));
  };
  return { fetchImpl, requests };
}

export function renderApp(path = "/", fetchImpl: FetchLike = fakeFetch().fetchImpl) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const api = createApiClient({ baseUrl: "http://127.0.0.1:8765", token: null }, fetchImpl);
  const view = render(
    <App api={api} i18n={initI18n()} router={router} queryClient={queryClient} />,
  );
  return { ...view, router };
}
