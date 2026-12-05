import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { fakeFetch, HEALTH, jsonResponse, renderApp } from "./utils";

const VALUE = "RGAPI-00000000-0000-0000-0000-000000000000"; // gitleaks-allowlisted placeholder

interface Status {
  name: "riot_api_key" | "anthropic_api_key" | "openai_api_key";
  configured: boolean;
  source: string | null;
  masked: string | null;
  editable: boolean;
}

const unset = (name: Status["name"]): Status => ({
  name,
  configured: false,
  source: null,
  masked: null,
  editable: true,
});
const RIOT_IN_FILE: Status = {
  ...unset("riot_api_key"),
  configured: true,
  source: "file",
  masked: "••••0000",
};
const NOT_SET = [unset("riot_api_key"), unset("anthropic_api_key"), unset("openai_api_key")];

/** The list item that holds an element (each key is one item). */
function rowOf(element: HTMLElement): HTMLElement {
  const row = element.closest("li");
  if (row === null) throw new Error("element is not inside a key row");
  return row;
}

function backend(initial: Status[]) {
  const statuses = new Map(initial.map((status) => [status.name, status]));
  const handler = (request: Request): Response => {
    const url = new URL(request.url);
    if (url.pathname === "/api/health") return jsonResponse(HEALTH);
    if (url.pathname === "/api/secrets") return jsonResponse([...statuses.values()]);
    const name = url.pathname.split("/").pop() as Status["name"];
    if (request.method === "PUT") {
      statuses.set(name, { ...RIOT_IN_FILE, name });
      return jsonResponse(statuses.get(name));
    }
    if (request.method === "DELETE") {
      statuses.set(name, unset(name));
      return jsonResponse(statuses.get(name));
    }
    return jsonResponse({ detail: "not handled" }, 500);
  };
  return { handler };
}

describe("Settings: API keys", () => {
  it("lists every key with its masked status and source", async () => {
    const fake = backend([
      RIOT_IN_FILE,
      {
        ...unset("anthropic_api_key"),
        configured: true,
        source: "environment",
        masked: "••••",
        editable: false,
      },
      unset("openai_api_key"),
    ]);
    renderApp("/settings", fakeFetch(fake.handler).fetchImpl);
    const riot = rowOf(await screen.findByText("Riot API key"));
    expect(riot).toHaveTextContent("Set ••••0000");
    expect(riot).toHaveTextContent("stored in the data folder");
    const anthropic = rowOf(screen.getByText("Anthropic (Claude) API key"));
    expect(anthropic).toHaveTextContent("from an environment variable");
    expect(within(anthropic).queryByLabelText(/New value/)).not.toBeInTheDocument();
    expect(rowOf(screen.getByText("OpenAI-compatible API key"))).toHaveTextContent("Not set");
  });

  it("saves a pasted key, clears the field and never shows the value", async () => {
    const user = userEvent.setup();
    const { fetchImpl, requests } = fakeFetch(backend(NOT_SET).handler);
    renderApp("/settings", fetchImpl);
    const input = await screen.findByLabelText("New value for Riot API key");
    expect(input).toHaveAttribute("type", "password");
    await user.type(input, VALUE);
    const row = rowOf(input);
    await user.click(within(row).getByRole("button", { name: "Save" }));
    expect(await within(row).findByText("Saved.")).toBeInTheDocument();
    expect(input).toHaveValue("");
    expect(await within(row).findByText(/Set ••••0000/)).toBeInTheDocument();
    const puts = requests.filter((request) => request.method === "PUT");
    expect(puts.map((request) => new URL(request.url).pathname)).toEqual([
      "/api/secrets/riot_api_key",
    ]);
    expect(await Promise.all(puts.map((request) => request.clone().json()))).toEqual([
      { value: VALUE },
    ]);
    expect(document.body.textContent).not.toContain(VALUE);
  });

  it("shows the API's reason when a key is refused", async () => {
    const user = userEvent.setup();
    const fake = backend(NOT_SET);
    const { fetchImpl } = fakeFetch((request) =>
      request.method === "PUT"
        ? jsonResponse({ detail: "expected RGAPI- followed by a UUID" }, 422)
        : fake.handler(request),
    );
    renderApp("/settings", fetchImpl);
    const input = await screen.findByLabelText("New value for Riot API key");
    await user.type(input, "not-a-key");
    await user.click(within(rowOf(input)).getByRole("button", { name: "Save" }));
    expect(
      await screen.findByText("Not saved: expected RGAPI- followed by a UUID"),
    ).toBeInTheDocument();
  });

  it("removes a stored key", async () => {
    const user = userEvent.setup();
    const fake = backend([RIOT_IN_FILE, unset("anthropic_api_key"), unset("openai_api_key")]);
    renderApp("/settings", fakeFetch(fake.handler).fetchImpl);
    const row = rowOf(await screen.findByText("Riot API key"));
    await user.click(within(row).getByRole("button", { name: "Remove" }));
    expect(await within(row).findByText("Removed.")).toBeInTheDocument();
    expect(await within(row).findByText("Not set")).toBeInTheDocument();
  });

  it("shows an error with retry when the keys cannot be loaded", async () => {
    const { fetchImpl } = fakeFetch((request) =>
      new URL(request.url).pathname === "/api/secrets"
        ? jsonResponse({ detail: "credential store unavailable" }, 503)
        : jsonResponse(HEALTH),
    );
    renderApp("/settings", fetchImpl);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});
