import { useTranslation } from "react-i18next";

import { Card } from "../../shared/ui/Card";

export function SettingsPage() {
  const { t } = useTranslation();
  return <Card title={t("tabs.settings")} status="empty" message={t("pages.settings")} />;
}
