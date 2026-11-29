import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { useHealth } from "../../shared/api/queries";

/** Riot legal boilerplate (required, docs/RIOT_POLICY.md), version and System link. */
export function Footer() {
  const { t } = useTranslation();
  const health = useHealth();
  return (
    <footer className="mt-6 grid gap-2 border-t border-border pt-3 text-xs text-muted">
      <p>{t("footer.legal")}</p>
      <p className="flex flex-wrap gap-x-4 gap-y-1">
        <span className="num">
          {health.data === undefined
            ? t("footer.versionUnknown")
            : t("footer.version", { version: health.data.version })}
        </span>
        <Link to="/system" className="text-accent underline-offset-2 hover:underline">
          {t("footer.system")}
        </Link>
      </p>
    </footer>
  );
}
