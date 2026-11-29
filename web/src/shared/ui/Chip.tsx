import type { ReactNode } from "react";

/** Small rounded label used in the top bar. */
export function Chip({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-2.5 py-1 text-[13px] whitespace-nowrap text-muted">
      {children}
    </span>
  );
}
