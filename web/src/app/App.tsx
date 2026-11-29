import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { i18n } from "i18next";
import { useState } from "react";
import { I18nextProvider } from "react-i18next";
import { RouterProvider, type createBrowserRouter } from "react-router";

import { ApiProvider } from "../shared/api/ApiProvider";
import type { ApiClient } from "../shared/api/client";
import { CompactModeProvider } from "./CompactModeProvider";

export interface AppProps {
  api: ApiClient;
  i18n: i18n;
  router: ReturnType<typeof createBrowserRouter>;
  queryClient?: QueryClient;
}

/** Root component. Everything external (API client, i18n, router) is injected. */
export function App({ api, i18n, router, queryClient }: AppProps) {
  const [client] = useState(
    () =>
      queryClient ??
      new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } }),
  );
  return (
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={client}>
        <ApiProvider client={api}>
          <CompactModeProvider>
            <RouterProvider router={router} />
          </CompactModeProvider>
        </ApiProvider>
      </QueryClientProvider>
    </I18nextProvider>
  );
}
