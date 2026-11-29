import { createContext, use } from "react";

import type { ApiClient } from "./client";

export const ApiContext = createContext<ApiClient | null>(null);

/** The API client provided by `ApiProvider` (injected, so tests can pass a fake). */
export function useApi(): ApiClient {
  const client = use(ApiContext);
  if (client === null) {
    throw new Error("useApi must be used inside <ApiProvider>");
  }
  return client;
}
