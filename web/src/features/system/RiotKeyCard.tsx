import { clsx } from "clsx";
import { useTranslation } from "react-i18next";

import { type RiotKeyState, useCheckRiotKey, useRiotKey } from "../../shared/api/queries";
import { Card, type CardStatus } from "../../shared/ui/Card";
import { SecretForm } from "../../shared/ui/SecretForm";
import { useRiotKeyEditable } from "./useRiotKeyEditable";

const dotColor: Record<RiotKeyState, string> = {
  missing: "bg-warn",
  unchecked: "bg-muted",
  valid: "bg-good",
  rejected: "bg-bad",
};

/** Riot API key: whether Riot accepts it, a check on demand and a field for a new key. */
export function RiotKeyCard() {
  const { t } = useTranslation();
  const key = useRiotKey();
  const check = useCheckRiotKey();
  const editable = useRiotKeyEditable();
  const status: CardStatus = key.isPending ? "loading" : key.isError ? "error" : "ready";
  const state = key.data?.state;
  const checkedAt = key.data?.checked_at;
  const detail = check.error?.message ?? key.data?.detail;
  return (
    <Card
      title={t("system.riotKey.title")}
      status={status}
      onRetry={() => void key.refetch()}
      action={
        state !== undefined &&
        state !== "missing" && (
          <button
            type="button"
            disabled={check.isPending}
            onClick={() => {
              check.mutate();
            }}
            className="rounded-full border border-border px-3 py-1 text-[13px] disabled:opacity-50"
          >
            {check.isPending ? t("system.riotKey.checking") : t("system.riotKey.check")}
          </button>
        )
      }
    >
      {state !== undefined && (
        <div className="grid gap-2">
          <p className="flex flex-wrap items-center gap-x-2 text-sm">
            <span aria-hidden="true" className={clsx("size-2 rounded-full", dotColor[state])} />
            <b className="font-semibold">{t(`system.riotKey.states.${state}`)}</b>
            {checkedAt !== null && checkedAt !== undefined && (
              <span className="num text-muted">
                {t("system.riotKey.checkedAt", { time: new Date(checkedAt).toLocaleString() })}
              </span>
            )}
          </p>
          <p className="text-xs text-muted">{t(`system.riotKey.fixes.${state}`)}</p>
          {detail !== null && detail !== undefined && <p className="text-xs text-warn">{detail}</p>}
          {editable ? (
            <SecretForm
              name="riot_api_key"
              label={t("settings.keys.names.riot_api_key")}
              onSaved={() => {
                check.mutate();
              }}
            />
          ) : (
            <p className="text-xs text-muted">{t("system.riotKey.fromEnvironment")}</p>
          )}
        </div>
      )}
    </Card>
  );
}
