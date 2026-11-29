export interface TabDefinition {
  readonly path: string;
  readonly labelKey:
    "tabs.game" | "tabs.postgame" | "tabs.progress" | "tabs.costs" | "tabs.settings";
  readonly shortcut: string;
}

/** Tabs in display order; shortcut keys 1–5 (docs/DESIGN.md "Global structure"). */
export const TABS: readonly TabDefinition[] = [
  { path: "/game", labelKey: "tabs.game", shortcut: "1" },
  { path: "/post-game", labelKey: "tabs.postgame", shortcut: "2" },
  { path: "/progress", labelKey: "tabs.progress", shortcut: "3" },
  { path: "/costs", labelKey: "tabs.costs", shortcut: "4" },
  { path: "/settings", labelKey: "tabs.settings", shortcut: "5" },
];
