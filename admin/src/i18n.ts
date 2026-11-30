// i18n foundation — react-i18next with JSON locales (the React analog of
// Rails' config/locales/*.yml). HARD RULE: no hardcoded UI strings — every
// user-visible literal goes through t().
//
// Locale resolution: localStorage (the Settings selector) → VITE_DEFAULT_LOCALE
// (.env, wizard-able in Sprint 6) → "en".
import i18n from "i18next"
import { initReactI18next } from "react-i18next"
import LanguageDetector from "i18next-browser-languagedetector"

import en from "./locales/en.json"
import es from "./locales/es.json"
import ar from "./locales/ar.json"

export const SUPPORTED_LOCALES = ["en", "es", "ar"] as const

function syncDocumentLanguage(language: string) {
  if (typeof document === "undefined") return

  const locale = language.split("-")[0]
  document.documentElement.lang = locale
  document.documentElement.dir = locale === "ar" ? "rtl" : "ltr"
}

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: {
      en: { translation: en },
      es: { translation: es },
      ar: { translation: ar },
    },
    fallbackLng: import.meta.env.VITE_DEFAULT_LOCALE || "en",
    supportedLngs: [...SUPPORTED_LOCALES],
    interpolation: {
      escapeValue: false, // React already escapes
    },
    detection: {
      // The Settings selector persists to localStorage; no navigator sniffing —
      // the deployment's default locale is an explicit operator choice.
      order: ["localStorage"],
      caches: ["localStorage"],
      lookupLocalStorage: "admin_locale",
    },
  })

i18n.on("languageChanged", syncDocumentLanguage)
syncDocumentLanguage(i18n.resolvedLanguage ?? i18n.language)

export default i18n
