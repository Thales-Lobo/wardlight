import { useEffect } from "react";

import { TABS } from "./tabs";

function isEditable(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/** Keys 1–5 switch tabs and C toggles compact mode, except while typing in a field. */
export function useShortcuts(navigate: (path: string) => void, toggleCompact: () => void): void {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) {
        return;
      }
      if (isEditable(event.target)) {
        return;
      }
      const tab = TABS.find((candidate) => candidate.shortcut === event.key);
      if (tab !== undefined) {
        event.preventDefault();
        navigate(tab.path);
      } else if (event.key.toLowerCase() === "c") {
        event.preventDefault();
        toggleCompact();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [navigate, toggleCompact]);
}
