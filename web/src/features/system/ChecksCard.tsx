import { clsx } from "clsx";
import { useTranslation } from "react-i18next";

import { type Check, type CheckStatus, useChecks } from "../../shared/api/queries";
import { Card, type CardStatus } from "../../shared/ui/Card";

const dotColor: Record<CheckStatus, string> = {
  ok: "bg-good",
  info: "bg-muted",
  warn: "bg-warn",
  fail: "bg-bad",
};

/** The doctor's checks, each with what to do when it is not ok. */
export function ChecksCard() {
  const { t } = useTranslation();
  const checks = useChecks();
  const status: CardStatus = checks.isPending ? "loading" : checks.isError ? "error" : "ready";
  return (
    <Card
      title={t("system.checks.title")}
      status={status}
      onRetry={() => void checks.refetch()}
      action={
        <button
          type="button"
          disabled={checks.isFetching}
          onClick={() => void checks.refetch()}
          className="rounded-full border border-border px-3 py-1 text-[13px] disabled:opacity-50"
        >
          {checks.isFetching ? t("system.checks.running") : t("system.checks.again")}
        </button>
      }
    >
      <ul className="grid gap-3">
        {checks.data?.map((check) => (
          <CheckRow key={check.id} check={check} />
        ))}
      </ul>
    </Card>
  );
}

function CheckRow({ check }: { check: Check }) {
  const { t } = useTranslation();
  return (
    <li className="grid grid-cols-[auto_1fr] gap-x-2.5">
      <span
        aria-hidden="true"
        className={clsx("mt-1.5 size-2 rounded-full", dotColor[check.status])}
      />
      <div className="min-w-0">
        <p className="text-sm">
          <b className="font-semibold">{check.title}</b>{" "}
          <span className="text-xs text-muted">{t(`system.checks.status.${check.status}`)}</span>
        </p>
        <p className="text-sm text-muted">{check.summary}</p>
        {check.fix !== null && <p className="text-xs break-words">{check.fix}</p>}
      </div>
    </li>
  );
}
