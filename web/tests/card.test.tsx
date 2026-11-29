import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { I18nextProvider } from "react-i18next";
import { describe, expect, it, vi } from "vitest";

import { initI18n } from "../src/shared/i18n";
import { Card, type CardProps } from "../src/shared/ui/Card";

function renderCard(props: Partial<CardProps> = {}) {
  return render(
    <I18nextProvider i18n={initI18n()}>
      <Card title="Your pace" {...props}>
        <span>content</span>
      </Card>
    </I18nextProvider>,
  );
}

describe("Card", () => {
  it("renders children when ready", () => {
    renderCard();
    expect(screen.getByRole("region", { name: "Your pace" })).toHaveTextContent("content");
  });

  it("shows a static skeleton while loading", () => {
    renderCard({ status: "loading" });
    expect(screen.getByRole("status")).toHaveTextContent("Loading…");
    expect(screen.getByRole("region")).toHaveAttribute("aria-busy", "true");
    expect(screen.queryByText("content")).not.toBeInTheDocument();
  });

  it("shows the empty message", () => {
    renderCard({ status: "empty", message: "Nothing yet" });
    expect(screen.getByText("Nothing yet")).toBeInTheDocument();
  });

  it("shows an error with a retry button", async () => {
    const onRetry = vi.fn();
    renderCard({ status: "error", onRetry });
    expect(screen.getByRole("alert")).toHaveTextContent("This card could not be loaded.");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("supports highlight, grid area, compact hiding and an action", () => {
    renderCard({ highlight: true, area: "live", compactHide: true, action: <button>More</button> });
    const region = screen.getByRole("region");
    expect(region.className).toContain("border-accent");
    expect(region.style.gridArea).toBe("live");
    expect(region).toHaveAttribute("data-compact-hide");
    expect(screen.getByRole("button", { name: "More" })).toBeInTheDocument();
  });
});
