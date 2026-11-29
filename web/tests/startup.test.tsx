import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { I18nextProvider } from "react-i18next";
import { describe, expect, it, vi } from "vitest";

import { Startup } from "../src/app/Startup";
import { type Backend, desktopBackend } from "../src/shared/api/backend";
import { initI18n } from "../src/shared/i18n";

const BACKEND: Backend = { baseUrl: "http://127.0.0.1:50000", token: "t".repeat(64) };

function renderStartup(resolve: () => Promise<Backend>, onOpenLogs?: () => void) {
  return render(
    <I18nextProvider i18n={initI18n()}>
      <Startup resolve={resolve} onOpenLogs={onOpenLogs}>
        {(backend) => <p>connected to {backend.baseUrl}</p>}
      </Startup>
    </I18nextProvider>,
  );
}

describe("Startup", () => {
  it("shows a quiet loading state, then the app", async () => {
    renderStartup(() => Promise.resolve(BACKEND));
    expect(screen.getByText("Starting Wardlight…")).toBeInTheDocument();
    expect(await screen.findByText("connected to http://127.0.0.1:50000")).toBeInTheDocument();
  });

  it("shows an error with retry and the logs folder when the backend fails", async () => {
    const user = userEvent.setup();
    const resolve = vi
      .fn<() => Promise<Backend>>()
      .mockRejectedValueOnce(new Error("did not start"))
      .mockResolvedValueOnce(BACKEND);
    const onOpenLogs = vi.fn();
    renderStartup(resolve, onOpenLogs);
    expect(await screen.findByRole("alert")).toHaveTextContent("could not start");
    await user.click(screen.getByRole("button", { name: "Open logs folder" }));
    expect(onOpenLogs).toHaveBeenCalledOnce();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText(/connected to/)).toBeInTheDocument();
  });
});

describe("desktopBackend", () => {
  it("asks the shell for the sidecar address and token", async () => {
    const call = vi.fn().mockResolvedValue({ baseUrl: BACKEND.baseUrl, token: BACKEND.token });
    await expect(desktopBackend(call)).resolves.toEqual(BACKEND);
    expect(call).toHaveBeenCalledWith("backend_info");
  });
});
