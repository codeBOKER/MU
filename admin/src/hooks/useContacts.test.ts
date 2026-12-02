import { describe, expect, it } from "vitest"
import {
  INBOX_BADGE_POLL_MS,
  INBOX_POLL_MS,
  resolvePollInterval,
} from "./useContacts"

describe("resolvePollInterval", () => {
  it("uses INBOX_POLL_MS (2000ms) when poll is true", () => {
    expect(INBOX_POLL_MS).toBe(2000)
    expect(resolvePollInterval(true)).toBe(2000)
  })

  it("uses INBOX_BADGE_POLL_MS (10000ms) for badge counters", () => {
    expect(INBOX_BADGE_POLL_MS).toBe(10000)
    expect(resolvePollInterval("badge")).toBe(10000)
  })

  it("supports explicit positive numbers and disables polling otherwise", () => {
    expect(resolvePollInterval(5000)).toBe(5000)
    expect(resolvePollInterval(0)).toBeUndefined()
    expect(resolvePollInterval(-100)).toBeUndefined()
    expect(resolvePollInterval(false)).toBeUndefined()
    expect(resolvePollInterval(undefined)).toBeUndefined()
  })
})
