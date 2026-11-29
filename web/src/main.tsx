import "./styles/index.css";

import { invoke } from "@tauri-apps/api/core";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { I18nextProvider } from "react-i18next";
import { createBrowserRouter, createHashRouter } from "react-router";

import { App } from "./app/App";
import { routes } from "./app/routes";
import { Startup } from "./app/Startup";
import { inDesktopApp, resolveBackend } from "./shared/api/backend";
import { createApiClient } from "./shared/api/client";
import { initI18n } from "./shared/i18n";

const container = document.getElementById("root");
if (container === null) {
  throw new Error("Missing #root element");
}

const desktop = inDesktopApp();
const i18n = initI18n();
// The desktop webview serves files from the app bundle, so routes live in the URL hash there.
const router = desktop ? createHashRouter(routes) : createBrowserRouter(routes);
const openLogs = desktop ? () => void invoke("open_logs_folder") : undefined;

createRoot(container).render(
  <StrictMode>
    <I18nextProvider i18n={i18n}>
      <Startup resolve={resolveBackend} onOpenLogs={openLogs}>
        {(backend) => <App api={createApiClient(backend)} i18n={i18n} router={router} />}
      </Startup>
    </I18nextProvider>
  </StrictMode>,
);
