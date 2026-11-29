import i18next, { type i18n } from "i18next";
import { initReactI18next } from "react-i18next";

import en from "../../../locales/en/common.json";

export const defaultNS = "common";
export const resources = { en: { common: en } } as const;

declare module "i18next" {
  interface CustomTypeOptions {
    defaultNS: typeof defaultNS;
    resources: (typeof resources)["en"];
  }
}

/** Initialize i18next synchronously with the bundled locale files. */
export function initI18n(language = "en"): i18n {
  const instance = i18next.createInstance();
  void instance.use(initReactI18next).init({
    resources,
    lng: language,
    fallbackLng: "en",
    defaultNS,
    ns: [defaultNS],
    interpolation: { escapeValue: false },
    initAsync: false,
  });
  return instance;
}
