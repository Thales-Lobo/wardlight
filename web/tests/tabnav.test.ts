import { describe, expect, it } from "vitest";

import { revealActiveTab } from "../src/app/layout/revealActiveTab";

/** A 300 px wide bar showing x = 0–300 of its tabs, scrolled by `scrollLeft`. */
function bar(activeLeft: number, activeWidth: number, scrollLeft: number): HTMLElement {
  const nav = document.createElement("nav");
  const tab = document.createElement("a");
  tab.setAttribute("aria-current", "page");
  nav.append(tab);
  nav.scrollLeft = scrollLeft;
  const rect = (left: number, width: number) => () => new DOMRect(left, 0, width, 40);
  nav.getBoundingClientRect = rect(0, 300);
  tab.getBoundingClientRect = rect(activeLeft - scrollLeft, activeWidth);
  return nav;
}

describe("revealActiveTab", () => {
  it("scrolls right until a tab cut off at the end is fully visible", () => {
    const nav = bar(320, 80, 0);
    revealActiveTab(nav);
    expect(nav.scrollLeft).toBe(100);
  });

  it("scrolls left until a tab cut off at the start is fully visible", () => {
    const nav = bar(40, 80, 100);
    revealActiveTab(nav);
    expect(nav.scrollLeft).toBe(40);
  });

  it("leaves the bar alone when the active tab is visible or missing", () => {
    const nav = bar(100, 80, 20);
    revealActiveTab(nav);
    expect(nav.scrollLeft).toBe(20);
    const empty = document.createElement("nav");
    revealActiveTab(empty);
    expect(empty.scrollLeft).toBe(0);
  });
});
