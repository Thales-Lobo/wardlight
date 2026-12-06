import { useState } from "react";
import { useTranslation } from "react-i18next";

import { type SecretStatus, useDeleteSecret, useSecrets } from "../../shared/api/queries";
import { Card } from "../../shared/ui/Card";
import { SecretForm } from "../../shared/ui/SecretForm";

/** API keys: masked status, paste a new value, remove. Values are never displayed. */
export function KeysCard() {
  const { t } = useTranslation();
  const secrets = useSecrets();
  const status = secrets.isPending ? "loading" : secrets.isError ? "error" : "ready";
  return (
    <Card title={t("settings.keys.title")} status={status} onRetry={() => void secrets.refetch()}>
      <p className="mb-3 text-sm text-muted">{t("settings.keys.intro")}</p>
      <ul className="grid gap-4">
        {secrets.data?.map((secret) => (
          <SecretRow key={secret.name} secret={secret} />
        ))}
      </ul>
    </Card>
  );
}

function SecretRow({ secret }: { secret: SecretStatus }) {
  const { t } = useTranslation();
  const [removed, setRemoved] = useState<string | null>(null);
  const remove = useDeleteSecret();
  const label = t(`settings.keys.names.${secret.name}`);

  const onRemove = () => {
    remove.mutate(secret.name, {
      onSuccess: () => {
        setRemoved(t("settings.keys.removed"));
      },
      onError: (error: Error) => {
        setRemoved(t("settings.keys.failed", { reason: error.message }));
      },
    });
  };

  return (
    <li className="grid gap-1.5">
      <div className="flex flex-wrap items-baseline gap-x-2">
        <span className="font-semibold">{label}</span>
        <span className="num text-sm text-muted">
          {secret.configured && secret.masked !== null
            ? t("settings.keys.set", { masked: secret.masked })
            : t("settings.keys.notSet")}
          {secret.source !== null && ` · ${t(`settings.keys.sources.${secret.source}`)}`}
        </span>
      </div>
      <p className="text-xs text-muted">{t(`settings.keys.hints.${secret.name}`)}</p>
      {secret.editable && (
        <SecretForm name={secret.name} label={label}>
          {secret.configured && (
            <button
              type="button"
              disabled={remove.isPending}
              onClick={onRemove}
              className="rounded-full border border-border px-3 py-1 text-[13px] disabled:opacity-50"
            >
              {t("settings.keys.remove")}
            </button>
          )}
        </SecretForm>
      )}
      {removed !== null && (
        <p role="status" className="text-xs text-muted">
          {removed}
        </p>
      )}
    </li>
  );
}
