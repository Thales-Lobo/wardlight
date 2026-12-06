import { useTranslation } from "react-i18next";
import { Outlet, useNavigate } from "react-router";

import { RiotKeyBanner } from "../../features/system/RiotKeyBanner";
import { useCompactMode } from "../compactMode";
import { useShortcuts } from "../useShortcuts";
import { Footer } from "./Footer";
import { TabNav } from "./TabNav";
import { TopBar } from "./TopBar";

export function Layout() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { toggle } = useCompactMode();
  useShortcuts((path) => void navigate(path), toggle);
  return (
    <div className="mx-auto max-w-[1880px] px-5 pt-4 pb-6">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:absolute focus:rounded focus:bg-surface focus:p-2"
      >
        {t("app.skipToContent")}
      </a>
      <TopBar />
      <TabNav />
      <RiotKeyBanner />
      <main id="content">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}
