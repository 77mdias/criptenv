import { localeAlternates } from "../alternates"

describe("localeAlternates", () => {
  it("self-canonicalizes the home page per locale, pt-BR unprefixed", () => {
    expect(localeAlternates("pt-BR")).toEqual({
      canonical: "/",
      languages: { "pt-BR": "/", en: "/en", es: "/es", "x-default": "/" },
    })
    expect(localeAlternates("en").canonical).toBe("/en")
  })

  it("prefixes a nested path only for non-default locales", () => {
    expect(localeAlternates("es", "/docs").languages).toEqual({
      "pt-BR": "/docs",
      en: "/en/docs",
      es: "/es/docs",
      "x-default": "/docs",
    })
  })
})
