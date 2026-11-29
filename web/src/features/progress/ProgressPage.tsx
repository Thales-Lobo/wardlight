import { useTranslation } from "react-i18next";

import { Card } from "../../shared/ui/Card";

export function ProgressPage() {
  const { t } = useTranslation();
  return <Card title={t("tabs.progress")} status="empty" message={t("pages.progress")} />;
}
