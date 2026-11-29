import type { z } from "zod";

/** Read a JSON value from localStorage, validated; falls back on missing or invalid data. */
export function readStored<T>(key: string, schema: z.ZodType<T>, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    if (raw === null) {
      return fallback;
    }
    const parsed = schema.safeParse(JSON.parse(raw));
    return parsed.success ? parsed.data : fallback;
  } catch {
    return fallback;
  }
}

/** Write a JSON value to localStorage; storage errors (quota, privacy mode) are ignored. */
export function writeStored(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Not persisting a preference is acceptable; the app keeps working.
  }
}
