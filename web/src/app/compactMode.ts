import { createContext, use } from "react";

export interface CompactMode {
  readonly compact: boolean;
  readonly toggle: () => void;
}

export const CompactModeContext = createContext<CompactMode | null>(null);

export const COMPACT_STORAGE_KEY = "wardlight.compact";

/** Compact mode state: live card, pace strip and phase only, for small corner windows. */
export function useCompactMode(): CompactMode {
  const value = use(CompactModeContext);
  if (value === null) {
    throw new Error("useCompactMode must be used inside <CompactModeProvider>");
  }
  return value;
}
