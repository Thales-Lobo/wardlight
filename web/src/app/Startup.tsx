import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import type { Backend } from "../shared/api/backend";
import { Card } from "../shared/ui/Card";

type StartupState =
  | { status: "starting" }
  | { status: "ready"; backend: Backend }
  | { status: "failed"; message: string };

interface StartupProps {
  resolve: () => Promise<Backend>;
  children: (backend: Backend) => React.ReactNode;
  onOpenLogs?: (() => void) | undefined;
}

/** Waits for the backend (the desktop sidecar can take a few seconds). Never a blank page. */
export function Startup({ resolve, children, onOpenLogs }: StartupProps) {
  const { t } = useTranslation();
  const [state, setState] = useState<StartupState>({ status: "starting" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    resolve().then(
      (backend) => {
        if (!cancelled) setState({ status: "ready", backend });
      },
      (error: unknown) => {
        if (!cancelled) setState({ status: "failed", message: String(error) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [resolve, attempt]);

  const start = useCallback(() => {
    setState({ status: "starting" });
    setAttempt((value) => value + 1);
  }, []);

  if (state.status === "ready") {
    return <>{children(state.backend)}</>;
  }
  return (
    <div className="mx-auto grid max-w-md gap-3 px-5 pt-16">
      <Card
        title={t("app.name")}
        status={state.status === "starting" ? "loading" : "error"}
        message={state.status === "failed" ? t("startup.failed") : undefined}
        onRetry={start}
        action={
          state.status === "failed" && onOpenLogs !== undefined ? (
            <button type="button" onClick={onOpenLogs} className="text-[13px] text-accent">
              {t("startup.openLogs")}
            </button>
          ) : undefined
        }
      />
      {state.status === "starting" && <p className="text-sm text-muted">{t("startup.starting")}</p>}
    </div>
  );
}
