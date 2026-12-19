/**
 * Gregorian (GC) to Ethiopian Calendar (EC) conversion helpers.
 *
 * Uses the standard Julian Day Number (JDN) algorithm with the Ethiopian
 * Amete Mihret epoch (JDN 1723856).
 */

const ETHIOPIAN_EPOCH_JDN = 1723856

function pad2(value: number): string {
  return String(value).padStart(2, "0")
}

function isValidGregorianDate(year: number, month: number, day: number): boolean {
  if (month < 1 || month > 12 || day < 1 || day > 31) return false
  const date = new Date(Date.UTC(year, month - 1, day))
  return (
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month - 1 &&
    date.getUTCDate() === day
  )
}

function gregorianToJdn(year: number, month: number, day: number): number {
  const a = Math.floor((14 - month) / 12)
  const y = year + 4800 - a
  const m = month + 12 * a - 3
  return (
    day +
    Math.floor((153 * m + 2) / 5) +
    365 * y +
    Math.floor(y / 4) -
    Math.floor(y / 100) +
    Math.floor(y / 400) -
    32045
  )
}

function jdnToEthiopian(jdn: number): { year: number; month: number; day: number } {
  const r = (jdn - ETHIOPIAN_EPOCH_JDN) % 1461
  const n = (r % 365) + 365 * Math.floor(r / 1460)
  const year =
    4 * Math.floor((jdn - ETHIOPIAN_EPOCH_JDN) / 1461) +
    Math.floor(r / 365) -
    Math.floor(r / 1460)
  const month = Math.floor(n / 30) + 1
  const day = (n % 30) + 1
  return { year, month, day }
}

/**
 * Convert a Gregorian partial or full date string (`YYYY`, `YYYY-MM`, or `YYYY-MM-DD`)
 * into an Ethiopian Calendar label (`YYYY EC`, `YYYY-MM EC`, or `YYYY-MM-DD EC`).
 * Returns `null` for empty or invalid inputs.
 */
export function gregorianToEthiopian(input: string): string | null {
  const trimmed = input.trim()
  if (!trimmed) return null

  const fullMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(trimmed)
  if (fullMatch) {
    const year = Number(fullMatch[1])
    const month = Number(fullMatch[2])
    const day = Number(fullMatch[3])
    if (!isValidGregorianDate(year, month, day)) return null
    const ec = jdnToEthiopian(gregorianToJdn(year, month, day))
    return `${ec.year}-${pad2(ec.month)}-${pad2(ec.day)} EC`
  }

  const monthMatch = /^(\d{4})-(\d{2})$/.exec(trimmed)
  if (monthMatch) {
    const year = Number(monthMatch[1])
    const month = Number(monthMatch[2])
    if (!isValidGregorianDate(year, month, 1)) return null
    const ec = jdnToEthiopian(gregorianToJdn(year, month, 1))
    return `${ec.year}-${pad2(ec.month)} EC`
  }

  const yearMatch = /^(\d{4})$/.exec(trimmed)
  if (yearMatch) {
    const year = Number(yearMatch[1])
    if (year < 1) return null
    const ec = jdnToEthiopian(gregorianToJdn(year, 1, 1))
    return `${ec.year} EC`
  }

  return null
}
