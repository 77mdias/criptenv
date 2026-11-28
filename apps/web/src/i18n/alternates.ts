import { routing, type Locale } from "./routing";

/** Open Graph wants `pt_BR`-style tags, not `pt-BR`. */
export const OG_LOCALES: Record<Locale, string> = {
  "pt-BR": "pt_BR",
  en: "en_US",
  es: "es_ES",
};

/**
 * Canonical + hreflang for a page that exists in every locale. `path` is the
 * unprefixed path ("" for home); pt-BR stays unprefixed (`as-needed`).
 */
export function localeAlternates(locale: Locale, path = "") {
  const href = (l: Locale) =>
    (l === routing.defaultLocale ? "" : `/${l}`) + path || "/";
  return {
    canonical: href(locale),
    languages: {
      ...Object.fromEntries(routing.locales.map((l) => [l, href(l)])),
      "x-default": href(routing.defaultLocale),
    },
  };
}
