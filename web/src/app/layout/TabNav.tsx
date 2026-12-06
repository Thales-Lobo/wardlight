import { clsx } from "clsx";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, useLocation } from "react-router";

import { TABS } from "../tabs";
import { revealActiveTab } from "./revealActiveTab";

/**
 * Tab bar. It never shows a scrollbar: the underline is drawn inside the bar (an inset shadow, not
 * tabs hanging 1 px below it), and on narrow windows the bar scrolls sideways with its scrollbar
 * hidden while the active tab is kept in view.
 */
export function TabNav() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const bar = useRef<HTMLElement>(null);
  useEffect(() => {
    if (bar.current !== null) revealActiveTab(bar.current);
  }, [pathname]);
  return (
    <nav
      ref={bar}
      aria-label={t("tabs.label")}
      className="mb-3 flex gap-1 overflow-x-auto overflow-y-hidden shadow-[inset_0_-1px_0_var(--color-border)] [scrollbar-width:none]"
    >
      {TABS.map((tab) => (
        <NavLink
          key={tab.path}
          to={tab.path}
          className={({ isActive }) =>
            clsx(
              "shrink-0 border-b-2 px-2.5 py-2 whitespace-nowrap sm:px-3.5",
              isActive ? "border-accent text-text" : "border-transparent text-muted",
            )
          }
        >
          {t(tab.labelKey)}
          <kbd className="ml-1.5 hidden rounded border border-border px-1 text-[11px] text-muted sm:inline">
            {tab.shortcut}
          </kbd>
        </NavLink>
      ))}
    </nav>
  );
}
