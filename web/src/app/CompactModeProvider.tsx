import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { z } from "zod";

import { readStored, writeStored } from "../shared/lib/storage";
import { COMPACT_STORAGE_KEY, CompactModeContext } from "./compactMode";

export function CompactModeProvider({ children }: { children: ReactNode }) {
  const [compact, setCompact] = useState(() => readStored(COMPACT_STORAGE_KEY, z.boolean(), false));

  useEffect(() => {
    document.documentElement.dataset.compact = String(compact);
    writeStored(COMPACT_STORAGE_KEY, compact);
  }, [compact]);

  const toggle = useCallback(() => {
    setCompact((value) => !value);
  }, []);
  const value = useMemo(() => ({ compact, toggle }), [compact, toggle]);
  return <CompactModeContext value={value}>{children}</CompactModeContext>;
}
