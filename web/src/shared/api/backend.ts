/** Where the API lives and how to authenticate (docs/ARCHITECTURE.md §7). */
export interface Backend {
  readonly baseUrl: string;
  readonly token: string | null;
}

/** Browser and Docker mode: the API is on the page's own origin and needs no token. */
export function sameOriginBackend(location: Pick<Location, "origin"> = window.location): Backend {
  return { baseUrl: location.origin, token: null };
}
