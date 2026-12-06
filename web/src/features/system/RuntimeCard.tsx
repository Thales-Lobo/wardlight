import { useTranslation } from "react-i18next";

import { useRuntime } from "../../shared/api/queries";
import { formatDuration, formatSize } from "../../shared/lib/format";
import { Card, type CardStatus } from "../../shared/ui/Card";

/** Poll latency and errors per source, CPU, memory, database size and uptime. */
export function RuntimeCard() {
  const { t } = useTranslation();
  const runtime = useRuntime();
  const status: CardStatus = runtime.isPending ? "loading" : runtime.isError ? "error" : "ready";
  const figures = runtime.data;
  return (
    <Card title={t("system.metrics.title")} status={status} onRetry={() => void runtime.refetch()}>
      {figures !== undefined && (
        <div className="grid gap-3">
          <dl className="num grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
            <dt className="text-muted">{t("system.metrics.cpu")}</dt>
            <dd>{figures.cpu_percent.toFixed(1)} %</dd>
            <dt className="text-muted">{t("system.metrics.memory")}</dt>
            <dd>{formatSize(figures.rss_bytes)}</dd>
            <dt className="text-muted">{t("system.metrics.database")}</dt>
            <dd>{formatSize(figures.database_bytes)}</dd>
            <dt className="text-muted">{t("system.metrics.uptime")}</dt>
            <dd>{formatDuration(figures.uptime_s)}</dd>
          </dl>
          {figures.sources.length === 0 ? (
            <p className="text-xs text-muted">{t("system.metrics.noPolls")}</p>
          ) : (
            <ul className="grid gap-1.5 text-sm">
              {figures.sources.map((source) => (
                <li key={source.source} className="num">
                  <b className="font-semibold">{source.source}</b>{" "}
                  <span className="text-muted">
                    {t("system.metrics.polls", {
                      polls: source.polls,
                      errors: (source.error_rate * 100).toFixed(1),
                      latency: source.average_latency_ms?.toFixed(1) ?? "–",
                    })}
                  </span>
                  {source.last_error !== null && (
                    <span className="block text-xs break-words text-warn">{source.last_error}</span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}
