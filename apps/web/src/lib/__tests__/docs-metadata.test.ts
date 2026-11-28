import fs from "node:fs"
import path from "node:path"

import { docsTitleKeys } from "../docs-metadata"

const DOCS_DIR = path.join(__dirname, "../../app/[locale]/(docs)/docs")
const LOCALES = ["pt-BR", "en", "es"]

function pageDirs(dir: string): string[] {
  const here = fs.existsSync(path.join(dir, "page.tsx")) ? [dir] : []
  const children = fs
    .readdirSync(dir, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .flatMap((entry) => pageDirs(path.join(dir, entry.name)))
  return [...here, ...children]
}

function message(locale: string, key: string): unknown {
  const docs = JSON.parse(
    fs.readFileSync(path.join(__dirname, `../../../messages/${locale}/docs.json`), "utf8"),
  )
  return key.split(".").reduce((node, part) => node?.[part], docs)
}

const pages = pageDirs(DOCS_DIR).map((dir) => {
  const href = "/docs" + dir.slice(DOCS_DIR.length).split(path.sep).join("/")
  const layout = path.join(dir, "layout.tsx")
  const source = fs.existsSync(layout) ? fs.readFileSync(layout, "utf8") : ""
  const call = source.match(/docsMetadata\("([^"]+)"(?:, "([^"]+)")?\)/)
  return { href, call }
})

describe("docs page metadata", () => {
  it("gives every docs page a layout that titles and canonicalizes its own path", () => {
    expect(pages.length).toBeGreaterThan(30)
    for (const { href, call } of pages) {
      expect({ href, path: call?.[1] }).toEqual({ href, path: href })
    }
  })

  it("resolves every title key in every locale", () => {
    for (const { href, call } of pages) {
      const keys = call?.[2] ? [call[2]] : docsTitleKeys(href)
      for (const locale of LOCALES) {
        for (const key of keys) {
          expect({ locale, key, value: typeof message(locale, key) }).toEqual({
            locale,
            key,
            value: "string",
          })
        }
      }
    }
  })
})
