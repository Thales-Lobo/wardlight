import { clsx } from "clsx";
import { useTranslation } from "react-i18next";
import { NavLink } from "react-router";

import { TABS } from "../tabs";

export function TabNav() {
  const { t } = useTranslation();
  return (
    <nav
      aria-label={t("tabs.label")}
      className="mb-3 flex gap-1 overflow-x-auto border-b border-border"
    >
      {TABS.map((tab) => (
        <NavLink
          key={tab.path}
          to={tab.path}
          className={({ isActive }) =>
            clsx(
              "-mb-px border-b-2 px-3.5 py-2 whitespace-nowrap",
              isActive ? "border-accent text-text" : "border-transparent text-muted",
            )
          }
        >
          {t(tab.labelKey)}
          <kbd className="ml-1.5 rounded border border-border px-1 text-[11px] text-muted">
            {tab.shortcut}
          </kbd>
        </NavLink>
      ))}
    </nav>
  );
}
