import { useTranslation } from "react-i18next";

import { Card } from "../../shared/ui/Card";

export function PostGamePage() {
  const { t } = useTranslation();
  return <Card title={t("tabs.postgame")} status="empty" message={t("pages.postgame")} />;
}
