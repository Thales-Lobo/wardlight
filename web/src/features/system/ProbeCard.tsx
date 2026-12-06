import { useTranslation } from "react-i18next";

import { useProbe } from "../../shared/api/queries";
import { Card } from "../../shared/ui/Card";

/** Which network route reaches the game and the client (for Docker and WSL setups). */
export function ProbeCard() {
  const { t } = useTranslation();
  const probe = useProbe();
  return (
    <Card
      title={t("system.probe.title")}
      action={
        <button
          type="button"
          disabled={probe.isPending}
          onClick={() => {
            probe.mutate();
          }}
          className="rounded-full border border-border px-3 py-1 text-[13px] disabled:opacity-50"
        >
          {probe.isPending ? t("system.probe.running") : t("system.probe.run")}
        </button>
      }
    >
      <p className="text-xs text-muted">{t("system.probe.intro")}</p>
      {probe.isError && (
        <p role="status" className="mt-2 text-xs text-warn">
          {probe.error.message}
        </p>
      )}
      {probe.data !== undefined && (
        <table className="num mt-3 w-full text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pr-3 font-normal">{t("system.probe.source")}</th>
              <th className="pr-3 font-normal">{t("system.probe.route")}</th>
              <th className="font-normal">{t("system.probe.result")}</th>
            </tr>
          </thead>
          <tbody>
            {probe.data.map((route) => (
              <tr key={`${route.source}-${route.host}`}>
                <td className="pr-3">{route.source}</td>
                <td className="pr-3 break-all">
                  {route.host}:{route.port}
                  {route.configured && (
                    <span className="text-xs text-muted"> · {t("system.probe.configured")}</span>
                  )}
                </td>
                <td className={route.result === "connects" ? "text-good" : "text-muted"}>
                  {t(`system.probe.results.${route.result}`)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}
