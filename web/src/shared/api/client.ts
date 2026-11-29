import createClient, { type Client } from "openapi-fetch";

import type { Backend } from "./backend";
import type { paths } from "./schema";

export type ApiClient = Client<paths>;
export type FetchLike = (request: Request) => Promise<Response>;

/** Typed client for the Wardlight API; adds the bearer token when the backend requires one. */
export function createApiClient(
  backend: Backend,
  fetchImpl: FetchLike = (request) => globalThis.fetch(request),
): ApiClient {
  const client = createClient<paths>({ baseUrl: backend.baseUrl, fetch: fetchImpl });
  const { token } = backend;
  if (token !== null) {
    client.use({
      onRequest({ request }) {
        request.headers.set("Authorization", `Bearer ${token}`);
        return request;
      },
    });
  }
  return client;
}

/** Error raised by query functions when the API answers with a non-success status. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}
