import { type ReactNode, useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { type SecretName, useSetSecret } from "../api/queries";

export interface SecretFormProps {
  name: SecretName;
  /** What the value is, for the field's label ("Riot API key"). */
  label: string;
  onSaved?: () => void;
  /** Extra buttons after Save. */
  children?: ReactNode;
}

/** Paste a new value for one secret. The field is a password field and is cleared once saved. */
export function SecretForm({ name, label, onSaved, children }: SecretFormProps) {
  const { t } = useTranslation();
  const inputId = useId();
  const [value, setValue] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const save = useSetSecret();

  const submit = () => {
    save.mutate(
      { name, value },
      {
        onSuccess: () => {
          setValue("");
          setNotice(t("settings.keys.saved"));
          onSaved?.();
        },
        onError: (error: Error) => {
          setNotice(t("settings.keys.failed", { reason: error.message }));
        },
      },
    );
  };

  return (
    <div className="grid gap-1.5">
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
        {children}
      </form>
      {notice !== null && (
        <p role="status" className="text-xs text-muted">
          {notice}
        </p>
      )}
    </div>
  );
}
