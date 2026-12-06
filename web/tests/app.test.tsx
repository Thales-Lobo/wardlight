import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { fakeFetch, jsonResponse, renderApp } from "./utils";

describe("app shell", () => {
  it("redirects to the Game tab and shows every tab with its shortcut", async () => {
    const { router } = renderApp("/");
    expect(await screen.findByRole("heading", { name: "Live now" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/game");
    const nav = screen.getByRole("navigation", { name: "Sections" });
    for (const label of ["Game", "Post-game", "Progress", "Models & Costs", "Settings"]) {
      expect(nav).toHaveTextContent(label);
    }
  });

  it("shows the Riot legal boilerplate and the backend version in the footer", async () => {
    renderApp("/game");
    expect(screen.getByText(/isn't endorsed by Riot Games/)).toBeInTheDocument();
    expect(await screen.findByText("Version 1.2.3")).toBeInTheDocument();
  });

  it("switches tabs with number keys", async () => {
    const user = userEvent.setup();
    const { router } = renderApp("/game");
    await user.keyboard("4");
    expect(router.state.location.pathname).toBe("/costs");
    await user.keyboard("2");
    expect(router.state.location.pathname).toBe("/post-game");
  });

  it("toggles compact mode with C and the button, and remembers it", async () => {
    const user = userEvent.setup();
    renderApp("/game");
    const button = screen.getByRole("button", { name: "Compact" });
    expect(button).toHaveAttribute("aria-pressed", "false");
    await user.keyboard("c");
    expect(button).toHaveAttribute("aria-pressed", "true");
    expect(document.documentElement.dataset.compact).toBe("true");
    expect(window.localStorage.getItem("wardlight.compact")).toBe("true");
    await user.click(button);
    expect(button).toHaveAttribute("aria-pressed", "false");
  });

  it("ignores shortcuts while typing in a field", async () => {
    const user = userEvent.setup();
    const { router } = renderApp("/game");
    const input = document.createElement("input");
    document.body.append(input);
    await user.type(input, "4c");
    expect(router.state.location.pathname).toBe("/game");
    expect(screen.getByRole("button", { name: "Compact" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    input.remove();
  });

  it("shows a placeholder for unbuilt tabs", () => {
    renderApp("/progress");
    expect(screen.getByText(/arrive in milestone M6/)).toBeInTheDocument();
  });

  it("falls back to Game for unknown paths", async () => {
    const { router } = renderApp("/does-not-exist");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/game");
    });
  });

  it("System page shows backend health", async () => {
    renderApp("/system");
    expect(await screen.findByText("Running")).toBeInTheDocument();
    expect(screen.getByText("native")).toBeInTheDocument();
  });

  it("System page shows an error with retry when the backend fails", async () => {
    const user = userEvent.setup();
    let healthy = false;
    const { fetchImpl, requests } = fakeFetch(() =>
      healthy
        ? jsonResponse({ status: "ok", version: "1.2.3", runtime: "native" })
        : jsonResponse({}, 500),
    );
    renderApp("/system", fetchImpl);
    const message = await screen.findByText(/The backend is not answering/);
    const backendCard = message.closest("section");
    if (backendCard === null) throw new Error("the message is not inside a card");
    healthy = true;
    await user.click(within(backendCard).getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Running")).toBeInTheDocument();
    expect(requests.length).toBeGreaterThanOrEqual(2);
  });
});
