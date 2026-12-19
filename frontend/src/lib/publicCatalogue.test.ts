import { ApiRequestError } from "@/lib/apiErrors"
import {
  DEFAULT_FILTERS,
  FORMAT_TYPES,
  PAGE_SIZE,
  catalogueHref,
  catalogueQueryString,
  fetchFacets,
  fetchItem,
  fetchItems,
  formatOf,
  hasActiveFilters,
  itemCoverUrl,
  itemReadUrl,
  normaliseCategory,
  parseCatalogueFilters,
} from "@/lib/publicCatalogue"

test("reads filters from the URL and drops unknown values", () => {
  const { filters, droppedCategory } = parseCatalogueFilters({
    format: "video",
    q: "  coffee   ceremony ",
    category: "history",
    language: "fr",
    access: "member",
    sort: "oldest",
    page: "-3",
  })
  expect(filters).toEqual({
    format: "video",
    q: "coffee ceremony",
    type: "",
    physical: "",
    digital: "",
    category: "history",
    language: "",
    access: "member",
    sort: "recent",
    page: 1,
  })
  expect(droppedCategory).toBeNull()

  expect(parseCatalogueFilters({ format: "podcasts", page: ["4", "5"] }).filters).toMatchObject({
    format: "all",
    page: 4,
  })
})

test("maps homepage category slugs to backend codes, and reports unknown ones", () => {
  expect(normaliseCategory("social-sciences")).toBe("social_sciences")
  expect(normaliseCategory("Computer")).toBe("computer_science")
  expect(normaliseCategory("ebooks")).toBeNull()

  const parsed = parseCatalogueFilters({ category: "ebooks", q: "oromo" })
  expect(parsed.filters.category).toBe("")
  expect(parsed.filters.q).toBe("oromo")
  expect(parsed.droppedCategory).toBe("ebooks")
})

test("builds short URLs and goes back to page 1 when a filter changes", () => {
  const filters = { ...DEFAULT_FILTERS, format: "books" as const, q: "gadaa", page: 3 }
  expect(catalogueQueryString(filters, { language: "om" })).toBe("format=books&q=gadaa&language=om")
  expect(catalogueHref(filters, { page: 2 })).toBe("/catalogue?format=books&q=gadaa&page=2")
  expect(catalogueHref(DEFAULT_FILTERS)).toBe("/catalogue")
  expect(hasActiveFilters(filters)).toBe(true)
  expect(hasActiveFilters({ ...DEFAULT_FILTERS, format: "audio", sort: "title" })).toBe(false)
})

test("each resource type belongs to at most one tab; other is only under All", () => {
  const all = Object.values(FORMAT_TYPES).flat()
  expect(new Set(all).size).toBe(all.length)
  expect(formatOf("ebook")).toBe("books")
  expect(formatOf("audiobook")).toBe("audio")
  expect(formatOf("other")).toBeNull()
})

describe("sample data (same answers as the API)", () => {
  test("lists a tab in pages of 24, newest first", async () => {
    const first = await fetchItems({ ...DEFAULT_FILTERS, format: "books" })
    expect(first.results).toHaveLength(Math.min(first.count, PAGE_SIZE))
    expect(first.results.every((item) => item.format === "books")).toBe(true)
    expect(first.page).toBe(1)
    expect(first.previous).toBeNull()
    const dates = first.results.map((item) => item.published_at ?? "")
    expect([...dates].sort().reverse()).toEqual(dates)
    expect(first.total_pages).toBe(1)
    // All formats together run to a second page, for the demo.
    const all = await fetchItems(DEFAULT_FILTERS)
    expect(all.results).toHaveLength(PAGE_SIZE)
    expect(all.total_pages).toBe(2)
    expect(all.next).toBe(2)
  })

  test("searches title, author and identifier, ignoring case", async () => {
    const byTitle = await fetchItems({ ...DEFAULT_FILTERS, q: "GADAA" })
    expect(byTitle.results.map((item) => item.title)).toEqual(["The Gadaa System Explained"])
    const byAuthor = await fetchItems({ ...DEFAULT_FILTERS, q: "achebe" })
    expect(byAuthor.count).toBe(1)
    const byIdentifier = await fetchItems({ ...DEFAULT_FILTERS, q: "demo-0001" })
    expect(byIdentifier.results[0].id).toBe(1)
  })

  test("filters by access, language and subject, and sorts by title", async () => {
    const open = await fetchItems({ ...DEFAULT_FILTERS, access: "public", language: "om" })
    expect(
      open.results.every((item) => item.access_level === "public" && item.language === "om")
    ).toBe(true)
    const members = await fetchItems({ ...DEFAULT_FILTERS, access: "member" })
    expect(members.results.every((item) => item.access_level !== "public")).toBe(true)
    const sorted = await fetchItems({ ...DEFAULT_FILTERS, category: "history", sort: "title" })
    const titles = sorted.results.map((item) => item.title)
    expect([...titles].sort((a, b) => a.localeCompare(b))).toEqual(titles)
  })

  test("a page past the end is a 404; a missing item is a 404", async () => {
    await expect(fetchItems({ ...DEFAULT_FILTERS, page: 9 })).rejects.toMatchObject({ status: 404 })
    await expect(fetchItem(999)).rejects.toBeInstanceOf(ApiRequestError)
  })

  test("details carry the description and the full access answer", async () => {
    const locked = await fetchItem(3)
    expect(locked.access.can_read).toBe(false)
    expect(locked.access.reason).toBe("sign_in")
    expect(locked.access.unlocking_plans.length).toBeGreaterThan(0)
    expect(locked.description).not.toBe("")
  })

  test("counts items per tab, and per subject within a tab", async () => {
    const facets = await fetchFacets("books")
    const total = Object.entries(facets.formats)
      .filter(([format]) => format !== "all")
      .reduce((sum, [, count]) => sum + count, 0)
    // `other` items count only towards All.
    expect(facets.formats.all).toBe(total + 1)
    const booksInSubjects = Object.values(facets.categories).reduce((sum, count) => sum + count, 0)
    expect(booksInSubjects).toBe(facets.formats.books)
    // One subject stays empty, to show "Coming soon".
    expect(facets.categories.other).toBe(0)
  })
})

test("cover and read links point at the API, which checks access on every open", () => {
  const previous = process.env.NEXT_PUBLIC_CATALOGUE_SOURCE
  process.env.NEXT_PUBLIC_CATALOGUE_SOURCE = "api"
  try {
    jest.isolateModules(() => {
      // eslint-disable-next-line @typescript-eslint/no-require-imports
      const api = require("@/lib/publicCatalogue") as typeof import("@/lib/publicCatalogue")
      expect(api.itemReadUrl(4)).toBe("http://localhost:8010/api/v1/catalogue/items/4/read/")
      expect(api.itemCoverUrl({ id: 4, has_cover: true })).toBe(
        "http://localhost:8010/api/v1/catalogue/items/4/cover/"
      )
      expect(api.itemCoverUrl({ id: 4, has_cover: false })).toBeNull()
    })
  } finally {
    process.env.NEXT_PUBLIC_CATALOGUE_SOURCE = previous
  }
})

test("sample data shows no cover images and opens the bundled PDF", () => {
  expect(itemCoverUrl({ id: 1, has_cover: true })).toBeNull()
  expect(itemReadUrl(1)).toBe("/catalogue-sample.pdf")
})

test("parses availability and type filters and carries them in URLs", () => {
  const parsed = parseCatalogueFilters({ physical: "true", digital: "0", type: "report" })
  expect(parsed.filters).toMatchObject({ physical: "1", digital: "", type: "report" })
  expect(hasActiveFilters(parsed.filters)).toBe(true)
  expect(
    catalogueQueryString({ ...DEFAULT_FILTERS, physical: "1", type: "report", category: "science" })
  ).toBe("type=report&physical=1&category=science")
  expect(catalogueHref({ ...DEFAULT_FILTERS, digital: "1" })).toBe("/catalogue?digital=1")
})

test("sample filters by physical, digital and configured type, and exposes facets", async () => {
  const physical = await fetchItems({ ...DEFAULT_FILTERS, physical: "1" })
  expect(physical.count).toBeGreaterThan(0)
  expect(
    physical.results.every((item) =>
      ["book", "journal", "manuscript", "map", "other"].includes(item.resource_type)
    )
  ).toBe(true)

  const digital = await fetchItems({ ...DEFAULT_FILTERS, digital: "1" })
  expect(digital.results.some((item) => item.resource_type === "ebook")).toBe(true)
  expect(digital.results.every((item) => item.resource_type !== "book")).toBe(true)

  const reports = await fetchItems({ ...DEFAULT_FILTERS, type: "report" })
  expect(reports.results.every((item) => item.resource_type === "report")).toBe(true)

  const facets = await fetchFacets()
  expect(Object.keys(facets.resource_types ?? {}).length).toBeGreaterThan(0)
  expect(Object.keys(facets.category_options ?? {}).length).toBeGreaterThan(0)
  expect(facets.physical?.book ?? 0).toBeGreaterThan(0)
  expect(facets.digital?.ebook ?? 0).toBeGreaterThan(0)
})

test("sample e-book detail carries approved public metadata and the list does not", async () => {
  const item = await fetchItem(1)
  expect(item).toMatchObject({
    subtitle: "Jalqaba Hanga Har'aa",
    publisher: "Finfinne University Press",
    acquisition_model: "open_access",
    access_scope: "public",
    edition_statement: "2nd ed.",
    e_isbn: "9789994412345",
    doi: "10.1000/ilmdas.ebook.001",
    oclc_number: "1234567890",
    lcsh_headings: ["Oromo (African people) -- History", "Ethiopia -- History"],
    mesh_headings: ["History, 20th Century"],
    ddc_classification: "963.2",
    lc_call_number: "DT390.O7 H37 2019",
    license_statement: "Creative Commons Attribution 4.0 International",
    creative_commons_uri: "https://creativecommons.org/licenses/by/4.0/",
    screen_reader_ready: true,
    has_alt_text: true,
    tagged_pdf: false,
    wcag_level: "AA",
  })
  // Staff-only fields never appear in public payloads.
  expect(item).not.toHaveProperty("vendor_contract_id")
  expect(item).not.toHaveProperty("storage_object_key")
  expect(item).not.toHaveProperty("created_by")
  expect(item).not.toHaveProperty("vendor_url")

  const page = await fetchItems({ ...DEFAULT_FILTERS, q: "Seenaa Oromoo" })
  expect(page.results[0].title).toBe("Seenaa Oromoo: Jalqaba Hanga Har'aa")
  expect(page.results[0]).not.toHaveProperty("subtitle")
  expect(page.results[0]).not.toHaveProperty("publisher")
  expect(page.results[0]).not.toHaveProperty("screen_reader_ready")
})
