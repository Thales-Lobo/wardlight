import { invoke, isTauri } from "@tauri-apps/api/core";

/** Where the API lives and how to authenticate (docs/ARCHITECTURE.md §7). */
export interface Backend {
  readonly baseUrl: string;
  readonly token: string | null;
}

/** Browser and Docker mode: the API is on the page's own origin and needs no token. */
export function sameOriginBackend(location: Pick<Location, "origin"> = window.location): Backend {
  return { baseUrl: location.origin, token: null };
}

interface DesktopBackendInfo {
  baseUrl: string;
  token: string;
}

/** Desktop app: ask the shell for the sidecar's address and per-launch token. */
export async function desktopBackend(
  call: (command: string) => Promise<DesktopBackendInfo> = (command) => invoke(command),
): Promise<Backend> {
  const info = await call("backend_info");
  return { baseUrl: info.baseUrl, token: info.token };
}

/** True inside the desktop app's webview. */
export function inDesktopApp(): boolean {
  return isTauri();
}

/** Resolve the backend for the current host. */
export function resolveBackend(): Promise<Backend> {
  return inDesktopApp() ? desktopBackend() : Promise.resolve(sameOriginBackend());
}
