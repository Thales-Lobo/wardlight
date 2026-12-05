import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  type SecretName,
  type SecretStatus,
  useDeleteSecret,
  useSecrets,
  useSetSecret,
} from "../../shared/api/queries";
import { Card } from "../../shared/ui/Card";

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
  const inputId = useId();
  const [value, setValue] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const save = useSetSecret();
  const remove = useDeleteSecret();
  const label = t(`settings.keys.names.${secret.name}`);

  const fail = (error: Error) => {
    setNotice(t("settings.keys.failed", { reason: error.message }));
  };
  const submit = () => {
    save.mutate(
      { name: secret.name, value },
      {
        onSuccess: () => {
          setValue("");
          setNotice(t("settings.keys.saved"));
        },
        onError: fail,
      },
    );
  };
  const onRemove = (name: SecretName) => {
    remove.mutate(name, {
      onSuccess: () => {
        setNotice(t("settings.keys.removed"));
      },
      onError: fail,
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
        <form
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
          className="flex flex-wrap gap-2"
        >
          <label htmlFor={inputId} className="sr-only">
            {t("settings.keys.newValue", { name: label })}
          </label>
          <input
            id={inputId}
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={value}
            onChange={(event) => {
              setValue(event.target.value);
            }}
            placeholder={t("settings.keys.placeholder")}
            className="min-w-0 flex-1 rounded-md border border-border bg-surface-2 px-2 py-1 text-sm"
          />
          <button
            type="submit"
            disabled={value.trim() === "" || save.isPending}
            className="rounded-full border border-accent px-3 py-1 text-[13px] disabled:opacity-50"
          >
            {t("settings.keys.save")}
          </button>
          {secret.configured && (
            <button
              type="button"
              disabled={remove.isPending}
              onClick={() => {
                onRemove(secret.name);
              }}
              className="rounded-full border border-border px-3 py-1 text-[13px] disabled:opacity-50"
            >
              {t("settings.keys.remove")}
            </button>
          )}
        </form>
      )}
      {notice !== null && (
        <p role="status" className="text-xs text-muted">
          {notice}
        </p>
      )}
    </li>
  );
}
