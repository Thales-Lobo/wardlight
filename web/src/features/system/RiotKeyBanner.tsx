import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { useCheckRiotKey, useRiotKey } from "../../shared/api/queries";
import { SecretForm } from "../../shared/ui/SecretForm";
import { useRiotKeyEditable } from "./useRiotKeyEditable";

/** On every page while Riot refuses the key (development keys expire every 24 hours). */
export function RiotKeyBanner() {
  const key = useRiotKey();
  const [hidden, setHidden] = useState(false);
  if (key.data?.state !== "rejected" || hidden) return null;
  return (
    <RejectedKey
      onHide={() => {
        setHidden(true);
      }}
    />
  );
}

function RejectedKey({ onHide }: { onHide: () => void }) {
  const { t } = useTranslation();
  const titleId = useId();
  const check = useCheckRiotKey();
  const editable = useRiotKeyEditable();
  const hide = (
    <button
      type="button"
      onClick={onHide}
      className="rounded-full border border-border px-3 py-1 text-[13px]"
    >
      {t("riotKeyBanner.hide")}
    </button>
  );
  return (
    <section
      aria-labelledby={titleId}
      className="mb-3 grid gap-2 rounded-card border border-warn bg-surface p-4"
    >
      <h2 id={titleId} className="font-semibold">
        {t("riotKeyBanner.title")}
      </h2>
      <p className="text-sm text-muted">
        {editable ? t("riotKeyBanner.body") : t("riotKeyBanner.bodyEnvironment")}
      </p>
      {editable ? (
        <SecretForm
          name="riot_api_key"
          label={t("settings.keys.names.riot_api_key")}
          onSaved={() => {
            check.mutate();
          }}
        >
          {hide}
        </SecretForm>
      ) : (
        <div>{hide}</div>
      )}
    </section>
  );
}
