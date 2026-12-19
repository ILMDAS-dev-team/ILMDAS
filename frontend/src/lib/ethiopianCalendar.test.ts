import { gregorianToEthiopian } from "@/lib/ethiopianCalendar"

describe("gregorianToEthiopian", () => {
  test("converts full Gregorian dates (YYYY-MM-DD) to Ethiopian Calendar", () => {
    expect(gregorianToEthiopian("2020-01-03")).toBe("2012-04-24 EC")
    expect(gregorianToEthiopian("2024-09-11")).toBe("2017-01-01 EC")
    expect(gregorianToEthiopian("2023-09-11")).toBe("2015-13-06 EC")
    expect(gregorianToEthiopian("2023-09-12")).toBe("2016-01-01 EC")
  })

  test("converts year-month (YYYY-MM) and year-only (YYYY) dates", () => {
    expect(gregorianToEthiopian("2024-05")).toBe("2016-08 EC")
    expect(gregorianToEthiopian("2024")).toBe("2016 EC")
  })

  test("returns null for empty, partial-in-progress, or invalid dates", () => {
    expect(gregorianToEthiopian("")).toBeNull()
    expect(gregorianToEthiopian("May 2024")).toBeNull()
    expect(gregorianToEthiopian("2024-02-30")).toBeNull()
    expect(gregorianToEthiopian("2024-13-01")).toBeNull()
  })
})
