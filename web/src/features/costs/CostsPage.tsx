import { useTranslation } from "react-i18next";

import { Card } from "../../shared/ui/Card";

export function CostsPage() {
  const { t } = useTranslation();
  return <Card title={t("tabs.costs")} status="empty" message={t("pages.costs")} />;
}
