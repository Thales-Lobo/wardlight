import "./styles/index.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter } from "react-router";

import { App } from "./app/App";
import { routes } from "./app/routes";
import { sameOriginBackend } from "./shared/api/backend";
import { createApiClient } from "./shared/api/client";
import { initI18n } from "./shared/i18n";

const container = document.getElementById("root");
if (container === null) {
  throw new Error("Missing #root element");
}

createRoot(container).render(
  <StrictMode>
    <App
      api={createApiClient(sameOriginBackend())}
      i18n={initI18n()}
      router={createBrowserRouter(routes)}
    />
  </StrictMode>,
);
