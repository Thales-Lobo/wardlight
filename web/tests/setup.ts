import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import fc from "fast-check";
import { afterEach } from "vitest";

// Property tests are deterministic in CI (a fixed seed) and explore new cases locally (docs/TESTING.md).
if (import.meta.env.CI) fc.configureGlobal({ seed: 20261206 });

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  delete document.documentElement.dataset.compact;
});
