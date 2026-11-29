import { clsx } from "clsx";
import { CircleAlert, Inbox } from "lucide-react";
import { type ReactNode, useId } from "react";
import { useTranslation } from "react-i18next";

export type CardStatus = "ready" | "loading" | "empty" | "error";

export interface CardProps {
  title: string;
  /** Which state to show. Every card supports all four (docs/DESIGN.md). */
  status?: CardStatus;
  /** Text for the empty or error state. */
  message?: string | undefined;
  onRetry?: (() => void) | undefined;
  action?: ReactNode;
  /** Accent border for the primary card (Live now). */
  highlight?: boolean;
  /** CSS grid area, for page grids such as the Game tab. */
  area?: string;
  /** Hidden in compact mode. */
  compactHide?: boolean;
  className?: string;
  children?: ReactNode;
}

export function Card({
  title,
  status = "ready",
  message,
  onRetry,
  action,
  highlight = false,
  area,
  compactHide = false,
  className,
  children,
}: CardProps) {
  const titleId = useId();
  return (
    <section
      aria-labelledby={titleId}
      aria-busy={status === "loading"}
      data-compact-hide={compactHide ? "" : undefined}
      style={area === undefined ? undefined : { gridArea: area }}
      className={clsx(
        "min-w-0 rounded-card border bg-surface p-4",
        highlight ? "border-accent" : "border-border",
        className,
      )}
    >
      <header className="mb-2.5 flex items-center gap-2">
        <h2 id={titleId} className="text-xs font-semibold tracking-[0.08em] text-muted uppercase">
          {title}
        </h2>
        {action !== undefined && <div className="ml-auto">{action}</div>}
      </header>
      <CardBody status={status} message={message} onRetry={onRetry}>
        {children}
      </CardBody>
    </section>
  );
}

function CardBody({
  status,
  message,
  onRetry,
  children,
}: Pick<CardProps, "message" | "onRetry" | "children"> & { status: CardStatus }) {
  const { t } = useTranslation();
  switch (status) {
    case "loading":
      return (
        <div role="status" className="grid gap-2">
          <span className="sr-only">{t("card.loading")}</span>
          <div className="h-3 w-3/4 rounded bg-surface-2" />
          <div className="h-3 w-1/2 rounded bg-surface-2" />
          <div className="h-3 w-2/3 rounded bg-surface-2" />
        </div>
      );
    case "empty":
      return (
        <p className="flex items-start gap-2 text-sm text-muted">
          <Inbox aria-hidden="true" className="mt-0.5 size-4 flex-none" />
          <span>{message}</span>
        </p>
      );
    case "error":
      return (
        <div role="alert" className="grid justify-items-start gap-2 text-sm">
          <p className="flex items-start gap-2 text-bad">
            <CircleAlert aria-hidden="true" className="mt-0.5 size-4 flex-none" />
            <span>{message ?? t("card.error")}</span>
          </p>
          {onRetry !== undefined && (
            <button
              type="button"
              onClick={onRetry}
              className="rounded-full border border-border bg-surface-2 px-3 py-1 text-[13px]"
            >
              {t("card.retry")}
            </button>
          )}
        </div>
      );
    case "ready":
      return <>{children}</>;
  }
}
