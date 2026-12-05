import { useTranslation } from "react-i18next";

import { useGamePhase } from "../../shared/api/events";
import { Chip } from "../../shared/ui/Chip";
import { StateChip } from "../../shared/ui/StateChip";
import { useCompactMode } from "../compactMode";

export function TopBar() {
  const { t } = useTranslation();
  const { compact, toggle } = useCompactMode();
  const phase = useGamePhase();
  return (
    <header className="mb-3 flex flex-wrap items-center gap-2.5">
      <span className="mr-1.5 flex items-center gap-2 text-[17px] font-semibold">
        <span
          aria-hidden="true"
          className="grid size-[26px] place-items-center rounded-lg border border-border bg-surface-2 text-[13px] text-accent"
        >
          W
        </span>
        {t("app.name")}
      </span>
      <StateChip phase={phase} />
      <Chip>{t("topbar.session")}</Chip>
      <span className="flex-1" />
      <button
        type="button"
        aria-pressed={compact}
        title={t("topbar.compactHint")}
        onClick={toggle}
        className="rounded-full border border-border bg-surface px-3 py-1 text-[13px] aria-pressed:border-accent aria-pressed:text-accent"
      >
        {t("topbar.compact")}
      </button>
    </header>
  );
}
