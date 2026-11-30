// Locale key-parity guard: every key must exist in every language.
// A key missing in one locale would silently render its raw path in the UI —
// this test makes that a build failure instead.
import { describe, expect, it } from "vitest"
import en from "./en.json"
import es from "./es.json"
import ar from "./ar.json"

function flattenKeys(obj: Record<string, unknown>, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key
    if (value !== null && typeof value === "object") {
      return flattenKeys(value as Record<string, unknown>, path)
    }
    return [path]
  })
}

describe("locales", () => {
  it("all locales have identical key sets", () => {
    const enKeys = flattenKeys(en).sort()
    const esKeys = flattenKeys(es).sort()
    const arKeys = flattenKeys(ar).sort()
    expect(enKeys).toEqual(esKeys)
    expect(enKeys).toEqual(arKeys)
  })

  it("no value is empty", () => {
    for (const locale of [en, es, ar]) {
      for (const key of flattenKeys(locale)) {
        const value = key
          .split(".")
          .reduce<unknown>((acc, part) => (acc as Record<string, unknown>)[part], locale)
        expect(value, `empty value for ${key}`).not.toBe("")
      }
    }
  })

  it("interpolation placeholders match between locales", () => {
    const placeholders = (value: string) =>
      [...value.matchAll(/\{\{(\w+)\}\}/g)].map((m) => m[1]).sort()

    const lookup = (locale: Record<string, unknown>, key: string) =>
      key
        .split(".")
        .reduce<unknown>((acc, part) => (acc as Record<string, unknown>)[part], locale)

    for (const key of flattenKeys(en)) {
      const enValue = lookup(en, key)
      const esValue = lookup(es, key)
      const arValue = lookup(ar, key)
      if (typeof enValue === "string") {
        expect(placeholders(esValue as string), `placeholders differ for ${key} in es`).toEqual(
          placeholders(enValue)
        )
        expect(placeholders(arValue as string), `placeholders differ for ${key} in ar`).toEqual(
          placeholders(enValue)
        )
      }
    }
  })
})
