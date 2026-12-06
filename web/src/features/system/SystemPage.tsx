import { useTranslation } from "react-i18next";

import { useHealth } from "../../shared/api/queries";
import { Card, type CardStatus } from "../../shared/ui/Card";
import { ChecksCard } from "./ChecksCard";
import { ProbeCard } from "./ProbeCard";
import { RiotKeyCard } from "./RiotKeyCard";
import { RuntimeCard } from "./RuntimeCard";

/** System page: the doctor's checks, the Riot key, the live probe and runtime figures. */
export function SystemPage() {
  const { t } = useTranslation();
  const health = useHealth();
  const status: CardStatus = health.isPending ? "loading" : health.isError ? "error" : "ready";
  return (
    <div className="grid max-w-3xl gap-3">
      <h1 className="text-lg font-semibold">{t("system.title")}</h1>
      <Card
        title={t("system.backend")}
        status={status}
        message={health.isError ? t("system.unreachable") : undefined}
        onRetry={() => void health.refetch()}
      >
        {health.data !== undefined && (
          <dl className="num grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
            <dt className="text-muted">{t("system.backend")}</dt>
            <dd className="text-good">{t("system.running")}</dd>
            <dt className="text-muted">{t("system.version")}</dt>
            <dd>{health.data.version}</dd>
            <dt className="text-muted">{t("system.runtime")}</dt>
            <dd>{health.data.runtime}</dd>
          </dl>
        )}
      </Card>
      <ChecksCard />
      <RiotKeyCard />
      <ProbeCard />
      <RuntimeCard />
    </div>
  );
}
