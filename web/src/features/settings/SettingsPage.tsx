import { useTranslation } from "react-i18next";

import { Card } from "../../shared/ui/Card";
import { DeveloperCard } from "./DeveloperCard";
import { KeysCard } from "./KeysCard";

export function SettingsPage() {
  const { t } = useTranslation();
  return (
    <div className="grid max-w-3xl gap-3">
      <KeysCard />
      <Card title={t("tabs.settings")} status="empty" message={t("pages.settings")} />
      <DeveloperCard />
    </div>
  );
}
