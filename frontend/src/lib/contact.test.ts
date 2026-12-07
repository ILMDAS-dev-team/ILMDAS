import { isMaskedContact, isMissingContact } from "./contact"

describe("isMaskedContact", () => {
  test("detects a backend-masked value", () => {
    expect(isMaskedContact("ch****@example.org")).toBe(true)
    expect(isMaskedContact("********45")).toBe(true)
  })

  test("a full value is not masked", () => {
    expect(isMaskedContact("chaltu@example.org")).toBe(false)
  })

  test("missing values are not masked", () => {
    expect(isMaskedContact(null)).toBe(false)
    expect(isMaskedContact(undefined)).toBe(false)
    expect(isMaskedContact("")).toBe(false)
  })
})

describe("isMissingContact", () => {
  test("treats null, undefined and blank as missing", () => {
    expect(isMissingContact(null)).toBe(true)
    expect(isMissingContact(undefined)).toBe(true)
    expect(isMissingContact("")).toBe(true)
    expect(isMissingContact("   ")).toBe(true)
  })

  test("a present value is not missing", () => {
    expect(isMissingContact("chaltu@example.org")).toBe(false)
    expect(isMissingContact("ch****@example.org")).toBe(false)
  })
})
