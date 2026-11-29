import { useTranslation } from "react-i18next";

import { Card } from "../../shared/ui/Card";

/** Game tab. Out of game every card shows its empty state; data arrives with M1–M5. */
export function GamePage() {
  const { t } = useTranslation();
  return (
    <div className="game-grid">
      <Card title={t("game.header")} area="header" status="empty" message={t("game.waiting")} />
      <Card
        title={t("game.live")}
        area="live"
        highlight
        status="empty"
        message={t("game.liveEmpty")}
      />
      <Card
        title={t("game.build")}
        area="build"
        compactHide
        status="empty"
        message={t("game.buildEmpty")}
      />
      <Card
        title={t("game.focus")}
        area="focus"
        compactHide
        status="empty"
        message={t("game.focusEmpty")}
      />
      <Card
        title={t("game.matchup")}
        area="matchup"
        compactHide
        status="empty"
        message={t("game.matchupEmpty")}
      />
      <Card
        title={t("game.plan")}
        area="plan"
        compactHide
        status="empty"
        message={t("game.planEmpty")}
      />
      <Card title={t("game.pace")} area="pace" status="empty" message={t("game.paceEmpty")} />
    </div>
  );
}
