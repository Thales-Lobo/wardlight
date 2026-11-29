import { clsx } from "clsx";
import { useTranslation } from "react-i18next";

export type GamePhase = "idle" | "champSelect" | "loading" | "inGame" | "postGame";

const dotColor: Record<GamePhase, string> = {
  idle: "bg-muted",
  champSelect: "bg-accent",
  loading: "bg-accent",
  inGame: "bg-accent",
  postGame: "bg-good",
};

/** Current game phase: a colored dot plus text, never color alone. */
export function StateChip({ phase }: { phase: GamePhase }) {
  const { t } = useTranslation();
  return (
    <span
      role="status"
      className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-2.5 py-1 text-[13px] whitespace-nowrap text-muted"
    >
      <span aria-hidden="true" className={clsx("size-2 flex-none rounded-full", dotColor[phase])} />
      <b className="font-semibold text-text">{t(`state.${phase}`)}</b>
    </span>
  );
}
