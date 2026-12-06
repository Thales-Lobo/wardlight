import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { emptyBackend, fakeFetch, jsonResponse, renderApp } from "./utils";

const VALUE = "RGAPI-00000000-0000-0000-0000-000000000000"; // gitleaks-allowlisted placeholder
const CHECKED_AT = "2026-12-06T12:00:00Z";

type State = "missing" | "unchecked" | "valid" | "rejected";

/** A backend whose Riot key starts in `state`; a pasted key is accepted by the next check. */
function backend(initial: State, { editable = true } = {}) {
  let state: State = initial;
  let stored = false;
  const handler = (request: Request): Response => {
    const path = new URL(request.url).pathname;
    if (path === "/api/riot/key") {
      return jsonResponse({
        state,
        checked_at: state === "unchecked" ? null : CHECKED_AT,
        detail: null,
      });
    }
    if (path === "/api/riot/key/check") {
      if (stored) state = "valid";
      return jsonResponse({ state, checked_at: CHECKED_AT, detail: null });
    }
    if (path === "/api/secrets") {
      return jsonResponse([
        {
          name: "riot_api_key",
          configured: state !== "missing",
          source: editable ? "file" : "environment",
          masked: "••••0000",
          editable,
        },
      ]);
    }
    if (path === "/api/secrets/riot_api_key" && request.method === "PUT") {
      stored = true;
      state = "unchecked";
      return jsonResponse({
        name: "riot_api_key",
        configured: true,
        source: "file",
        masked: "••••0000",
        editable: true,
      });
    }
    return emptyBackend(request);
  };
  return handler;
}

function sectionOf(element: HTMLElement): HTMLElement {
  const section = element.closest("section");
  if (section === null) throw new Error("element is not inside a section");
  return section;
}

describe("Riot API key", () => {
  it("System page: a refused key shows the fix, and a pasted key is checked at once", async () => {
    const user = userEvent.setup();
    const { fetchImpl, requests } = fakeFetch(backend("rejected"));
    renderApp("/system", fetchImpl);
    const card = sectionOf(await screen.findByRole("heading", { name: "Riot API key" }));
    expect(await within(card).findByText("Refused by Riot")).toBeInTheDocument();
    expect(card).toHaveTextContent("Development keys expire every 24 hours");
    await user.type(within(card).getByLabelText("New value for Riot API key"), VALUE);
    await user.click(within(card).getByRole("button", { name: "Save" }));
    expect(await within(card).findByText("Accepted by Riot")).toBeInTheDocument();
    const paths = requests.map((request) => `${request.method} ${new URL(request.url).pathname}`);
    expect(paths).toContain("PUT /api/secrets/riot_api_key");
    expect(paths.indexOf("POST /api/riot/key/check")).toBeGreaterThan(
      paths.indexOf("PUT /api/secrets/riot_api_key"),
    );
    expect(document.body.textContent).not.toContain(VALUE);
  });

  it("System page: Check now asks Riot", async () => {
    const user = userEvent.setup();
    const { fetchImpl, requests } = fakeFetch(backend("unchecked"));
    renderApp("/system", fetchImpl);
    const card = sectionOf(await screen.findByRole("heading", { name: "Riot API key" }));
    expect(await within(card).findByText("Not checked yet")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Check now" }));
    expect(
      requests.some((request) => new URL(request.url).pathname === "/api/riot/key/check"),
    ).toBe(true);
  });

  it("a missing key offers the field and no check", async () => {
    renderApp("/system", fakeFetch(backend("missing")).fetchImpl);
    const card = sectionOf(await screen.findByRole("heading", { name: "Riot API key" }));
    expect(await within(card).findByText("Not set")).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Check now" })).not.toBeInTheDocument();
    expect(within(card).getByLabelText("New value for Riot API key")).toBeInTheDocument();
  });

  it("banner: shown on every page while the key is refused, gone once a new key works", async () => {
    const user = userEvent.setup();
    renderApp("/game", fakeFetch(backend("rejected")).fetchImpl);
    const banner = sectionOf(
      await screen.findByRole("heading", { name: "Riot refused your API key" }),
    );
    await user.type(within(banner).getByLabelText("New value for Riot API key"), VALUE);
    await user.click(within(banner).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: "Riot refused your API key" })).toBeNull();
    });
  });

  it("banner: can be hidden, and never shows for a working or missing key", async () => {
    const user = userEvent.setup();
    const { unmount } = renderApp("/game", fakeFetch(backend("rejected")).fetchImpl);
    const banner = sectionOf(
      await screen.findByRole("heading", { name: "Riot refused your API key" }),
    );
    await user.click(within(banner).getByRole("button", { name: "Hide" }));
    expect(screen.queryByRole("heading", { name: "Riot refused your API key" })).toBeNull();
    unmount();
    for (const state of ["valid", "missing"] as const) {
      const view = renderApp("/game", fakeFetch(backend(state)).fetchImpl);
      await screen.findByText("Match");
      expect(screen.queryByRole("heading", { name: "Riot refused your API key" })).toBeNull();
      view.unmount();
    }
  });

  it("banner: a key from the environment is changed there, not pasted", async () => {
    renderApp("/game", fakeFetch(backend("rejected", { editable: false })).fetchImpl);
    const banner = sectionOf(
      await screen.findByRole("heading", { name: "Riot refused your API key" }),
    );
    expect(await within(banner).findByText(/set by an environment variable/)).toBeInTheDocument();
    expect(within(banner).queryByLabelText("New value for Riot API key")).toBeNull();
  });
});
