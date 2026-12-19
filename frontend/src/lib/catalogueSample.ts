/**
 * Sample data for the public catalogue, used until the catalogue API exists.
 *
 * It answers with the same shapes as `/api/v1/catalogue/items/`: filters, search, sort,
 * pagination and facets all run here, in the browser. Each item has a fixed access
 * state, so a demo can show every access message without signing in. Only
 * `publicCatalogue.ts` imports this module.
 */

import type { AccessReason, ResourceAccess, UnlockingPlan } from "@/lib/access"
import { ApiRequestError } from "@/lib/apiErrors"
import {
  CATEGORIES,
  FORMATS,
  FORMAT_TYPES,
  PAGE_SIZE,
  TYPE_CAPABILITIES,
  formatOf,
  type CatalogueFacets,
  type CatalogueFilters,
  type CatalogueItem,
  type CatalogueItemDetail,
  type CataloguePage,
  type Category,
  type ItemLanguage,
  type ItemType,
} from "@/lib/publicCatalogue"

const PLANS: Record<string, UnlockingPlan> = {
  history: { slug: "demo-history", name: "History reader", price_display: "Free", is_free: true },
  litsci: {
    slug: "demo-lit-sci",
    name: "Literature and science",
    price_display: "ETB 150 / month",
    is_free: false,
  },
  research: {
    slug: "demo-research",
    name: "Research",
    price_display: "ETB 400 / month",
    is_free: false,
  },
}

const PLANS_FOR: Partial<Record<Category, UnlockingPlan[]>> = {
  history: [PLANS.history, PLANS.research],
  literature: [PLANS.litsci, PLANS.research],
  science: [PLANS.litsci, PLANS.research],
  computer_science: [PLANS.research],
  social_sciences: [PLANS.research],
}

type Row = {
  title: string
  creator: string
  type: ItemType
  year: string
  language: ItemLanguage
  category: Category
  level: CatalogueItem["access_level"]
  /** What the (pretend) reader is told. Readable reasons: public, plan. */
  reason: AccessReason
  file?: boolean
  cover?: boolean
  description?: string
  ebook?: Partial<CatalogueItemDetail>
}

// prettier-ignore
const ROWS: Row[] = [
  {
    title: "Seenaa Oromoo: Jalqaba Hanga Har'aa",
    creator: "Mohammed Hassen",
    type: "ebook",
    year: "2019",
    language: "om",
    category: "history",
    level: "public",
    reason: "public",
    file: true,
    cover: true,
    description: "A short history of the Oromo people from early times to the present, written for general readers.",
    ebook: {
      subtitle: "Jalqaba Hanga Har'aa",
      publisher: "Finfinne University Press",
      place_of_publication: "Finfinne",
      series_name: "Oromo Studies",
      series_volume: "4",
      tags: ["Oromo history", "Gadaa"],
      target_audience: "General readers",
      reading_level: "Introductory",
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
      summary: "A concise survey of Oromo history from early times to the present day.",
      table_of_contents: "1. Early history\n2. The Gadaa period\n3. Modern times",
      license_statement: "Creative Commons Attribution 4.0 International",
      creative_commons_uri: "https://creativecommons.org/licenses/by/4.0/",
      screen_reader_ready: true,
      has_alt_text: true,
      tagged_pdf: false,
      wcag_level: "AA",
    },
  },
  { title: "The Gadaa System Explained", creator: "Asmarom Legesse", type: "ebook", year: "2006", language: "en", category: "history", level: "member", reason: "plan", file: true, cover: true, description: "How generation grades, assemblies and elections worked in the Gadaa system, with diagrams and a glossary." },
  { title: "ታሪክ ዘኢትዮጵያ", creator: "Tekle Tsadik Mekuria", type: "ebook", year: "1998", language: "am", category: "history", level: "member", reason: "sign_in", file: true, description: "A classic survey of Ethiopian history from the Aksumite period onwards." },
  { title: "Introduction to Programming with Python", creator: "Abebe Kebede", type: "ebook", year: "2022", language: "en", category: "computer_science", level: "public", reason: "public", file: true, cover: true, description: "A first course in programming: variables, loops, functions and small projects, with exercises after each chapter." },
  { title: "Database Systems for Libraries", creator: "Hana Tesfaye", type: "ebook", year: "2021", language: "en", category: "computer_science", level: "member", reason: "not_in_plan", file: true, description: "Designing catalogues and circulation records with relational databases." },
  { title: "Barnoota Saayinsii Kutaa 9", creator: "Ministry of Education", type: "ebook", year: "2020", language: "om", category: "science", level: "public", reason: "public", file: true, cover: true },
  { title: "Basic Chemistry for Secondary Schools", creator: "Tadesse Bekele", type: "ebook", year: "2017", language: "en", category: "science", level: "member", reason: "no_membership", file: true, cover: true },
  { title: "Oduu Durii: Collected Folk Tales", creator: "Gemechu Megerssa", type: "ebook", year: "2015", language: "om", category: "literature", level: "public", reason: "public", cover: true, description: "Folk tales told across Oromia, collected and written down with notes on where each was heard." },
  { title: "ፍቅር እስከ መቃብር", creator: "Haddis Alemayehu", type: "book", year: "1966", language: "am", category: "literature", level: "public", reason: "public", cover: true, description: "The much-loved Amharic novel of love and social change in early twentieth-century Gojjam." },
  { title: "Things Fall Apart", creator: "Chinua Achebe", type: "book", year: "1958", language: "en", category: "literature", level: "public", reason: "public" },
  { title: "Society and Change in Ethiopia", creator: "Bahru Zewde", type: "ebook", year: "2002", language: "en", category: "social_sciences", level: "member", reason: "sign_in", file: true },
  { title: "Galmee Jechootaa Afaan Oromoo", creator: "Oromia Language Bureau", type: "ebook", year: "2018", language: "om", category: "reference", level: "public", reason: "public", file: true, cover: true, description: "An Afaan Oromoo dictionary with English equivalents and example sentences." },
  { title: "Research Methods Handbook", creator: "Addis Ababa University", type: "ebook", year: "2016", language: "en", category: "reference", level: "restricted", reason: "sign_in", file: true },
  { title: "Networks and the Internet", creator: "Samuel Girma", type: "ebook", year: "2023", language: "en", category: "computer_science", level: "public", reason: "public" },
  { title: "Ethiopian Journal of Science", creator: "Ethiopian Academy of Sciences", type: "journal", year: "2024", language: "en", category: "science", level: "public", reason: "public" },
  { title: "Water Quality in the Awash Basin", creator: "Lensa Dinka", type: "article", year: "2023", language: "en", category: "science", level: "member", reason: "sign_in" },
  { title: "Afaan Oromoo in Primary Schools", creator: "Chaltu Gudina", type: "thesis", year: "2021", language: "om", category: "social_sciences", level: "member", reason: "not_in_plan" },
  { title: "Annual Library Statistics Report", creator: "ILMDAS Library", type: "report", year: "2025", language: "en", category: "reference", level: "public", reason: "public" },
  { title: "Journal of Oromo Studies", creator: "Oromo Studies Association", type: "journal", year: "2022", language: "en", category: "history", level: "member", reason: "plan" },
  { title: "Coffee Ceremony: A Documentary", creator: "Finfinne Films", type: "video", year: "2020", language: "om", category: "social_sciences", level: "public", reason: "public", description: "The coffee ceremony filmed in three households, with the families explaining each step." },
  { title: "Lectures on Ethiopian History, Part 1", creator: "Addis Ababa University", type: "video", year: "2019", language: "en", category: "history", level: "member", reason: "sign_in" },
  { title: "ሳይንስ ለልጆች", creator: "EBC", type: "video", year: "2021", language: "am", category: "science", level: "public", reason: "public" },
  { title: "Weedduu Oromoo: Traditional Songs", creator: "Oromia Culture Bureau", type: "audio", year: "2018", language: "om", category: "literature", level: "public", reason: "public", description: "Recordings of work songs, wedding songs and lullabies from across Oromia." },
  { title: "Fikir Eske Mekabir (Audiobook)", creator: "Haddis Alemayehu", type: "audiobook", year: "2020", language: "am", category: "literature", level: "member", reason: "no_membership" },
  { title: "Oral Histories of Jimma", creator: "Jimma University", type: "audio", year: "2017", language: "om", category: "history", level: "member", reason: "plan" },
  { title: "Letters of Abba Jifar II", creator: "Abba Jifar II", type: "manuscript", year: "1890", language: "om", category: "history", level: "restricted", reason: "sign_in", description: "Court letters from the Kingdom of Jimma, digitised from the originals." },
  { title: "Map of Oromia Regional State", creator: "Ethiopian Mapping Agency", type: "map", year: "2010", language: "en", category: "reference", level: "public", reason: "public" },
  { title: "Photographs of Finfinne, 1950s", creator: "Unknown", type: "digital_object", year: "1955", language: "en", category: "history", level: "public", reason: "public" },
  { title: "Old Ge'ez Prayer Book", creator: "Unknown", type: "manuscript", year: "1700", language: "am", category: "literature", level: "member", reason: "not_in_plan" },
  { title: "Library Volunteer Guide", creator: "ILMDAS Library", type: "other", year: "2024", language: "en", category: "other", level: "public", reason: "public" },
]

// Newest first in the list; published one day apart.
const ITEMS: CatalogueItemDetail[] = ROWS.map((row, index) => {
  const id = index + 1
  const published = new Date(Date.UTC(2026, 10, 30) - index * 86_400_000)
  const unlocking =
    row.reason === "public" || row.reason === "plan" ? [] : (PLANS_FOR[row.category] ?? [])
  const access: ResourceAccess = {
    can_read: row.reason === "public" || row.reason === "plan",
    reason: row.reason,
    access_level: row.level,
    category: row.category,
    unlocking_plans: unlocking,
  }
  return {
    id,
    identifier: `DEMO-${String(id).padStart(4, "0")}`,
    title: row.title,
    creator: row.creator,
    resource_type: row.type,
    format: null, // filled in on read, see withFormat()
    publication_date: `${row.year}-01-01`,
    publication_year: row.year,
    language: row.language,
    category: row.category,
    access_level: row.level,
    published_at: published.toISOString(),
    has_file: Boolean(row.file),
    has_cover: Boolean(row.cover),
    description: row.description ?? "",
    access,
    media: [], // sample data has no stored files
    copies: [],
    ...(row.ebook ?? {}),
  }
})

// Computed on read, because this module and publicCatalogue import each other.
function withFormat(item: CatalogueItemDetail): CatalogueItemDetail {
  return { ...item, format: formatOf(item.resource_type) }
}

function summary(item: CatalogueItemDetail): CatalogueItem {
  const withDetails = withFormat(item)
  // The list endpoint sends only the list fields; e-book detail metadata stays on detail.
  return {
    id: withDetails.id,
    identifier: withDetails.identifier,
    title: withDetails.title,
    creator: withDetails.creator,
    resource_type: withDetails.resource_type,
    format: withDetails.format,
    publication_date: withDetails.publication_date,
    publication_year: withDetails.publication_year,
    language: withDetails.language,
    category: withDetails.category,
    access_level: withDetails.access_level,
    published_at: withDetails.published_at,
    has_file: withDetails.has_file,
    has_cover: withDetails.has_cover,
    access: { can_read: withDetails.access.can_read, reason: withDetails.access.reason },
  }
}

function inFormat(item: CatalogueItemDetail, format: CatalogueFilters["format"]): boolean {
  if (format === "all") return true
  return FORMAT_TYPES[format].includes(item.resource_type)
}

function matches(item: CatalogueItemDetail, filters: CatalogueFilters): boolean {
  if (!inFormat(item, filters.format)) return false
  if (filters.type && item.resource_type !== filters.type) return false
  const capabilities = TYPE_CAPABILITIES[item.resource_type] ?? { physical: false, digital: false }
  if (filters.physical && !capabilities.physical) return false
  if (filters.digital && !capabilities.digital) return false
  if (filters.category && item.category !== filters.category) return false
  if (filters.language && item.language !== filters.language) return false
  if (filters.access === "public" && item.access_level !== "public") return false
  if (filters.access === "member" && item.access_level === "public") return false
  if (filters.q) {
    const needle = filters.q.toLowerCase()
    const haystack = `${item.title} ${item.creator} ${item.identifier}`.toLowerCase()
    if (!haystack.includes(needle)) return false
  }
  return true
}

/** A short pause, so loading states show as they will with the API. */
function later<T>(value: () => T): Promise<T> {
  return new Promise((resolve, reject) => {
    setTimeout(() => {
      try {
        resolve(value())
      } catch (error) {
        reject(error)
      }
    }, 150)
  })
}

export function queryItems(filters: CatalogueFilters): Promise<CataloguePage> {
  return later(() => {
    const found = ITEMS.filter((item) => matches(item, filters))
    if (filters.sort === "title") {
      found.sort((a, b) => a.title.localeCompare(b.title))
    }
    const totalPages = Math.max(1, Math.ceil(found.length / PAGE_SIZE))
    if (filters.page > totalPages) {
      throw new ApiRequestError("This page doesn't exist.", 404)
    }
    const start = (filters.page - 1) * PAGE_SIZE
    return {
      count: found.length,
      page: filters.page,
      total_pages: totalPages,
      page_size: PAGE_SIZE,
      next: filters.page < totalPages ? filters.page + 1 : null,
      previous: filters.page > 1 ? filters.page - 1 : null,
      results: found.slice(start, start + PAGE_SIZE).map(summary),
    }
  })
}

export function getItem(id: number): Promise<CatalogueItemDetail> {
  return later(() => {
    const item = ITEMS.find((candidate) => candidate.id === id)
    if (!item) throw new ApiRequestError("This item could not be found.", 404)
    return withFormat(item)
  })
}

export function facets(format: CatalogueFilters["format"] = "all"): Promise<CatalogueFacets> {
  return later(() => {
    const formats = Object.fromEntries(
      FORMATS.map((format) => [format, 0])
    ) as CatalogueFacets["formats"]
    const categories = Object.fromEntries(
      CATEGORIES.map((category) => [category, 0])
    ) as CatalogueFacets["categories"]
    const types: Record<string, number> = {}
    const physical: Record<string, number> = {}
    const digital: Record<string, number> = {}
    const typeCodes = new Set<string>()
    for (const item of ITEMS) {
      formats.all += 1
      const itemFormat = formatOf(item.resource_type)
      if (itemFormat) formats[itemFormat] += 1
      if (inFormat(item, format)) categories[item.category] += 1
      typeCodes.add(item.resource_type)
      types[item.resource_type] = (types[item.resource_type] ?? 0) + 1
      const capabilities = TYPE_CAPABILITIES[item.resource_type]
      if (capabilities?.physical) {
        physical[item.resource_type] = (physical[item.resource_type] ?? 0) + 1
      }
      if (capabilities?.digital) {
        digital[item.resource_type] = (digital[item.resource_type] ?? 0) + 1
      }
    }
    return {
      formats,
      categories,
      types,
      physical,
      digital,
      resource_types: [...typeCodes].map((code) => ({
        value: code,
        label: code.replace(/_/g, " ").replace(/^./, (ch) => ch.toUpperCase()),
        code,
        name: code,
        is_physical: TYPE_CAPABILITIES[code]?.physical ?? false,
        is_digital: TYPE_CAPABILITIES[code]?.digital ?? false,
        active: true,
        sort_order: 0,
      })),
      category_options: CATEGORIES.map((code) => ({
        value: code,
        label: code.replace(/_/g, " ").replace(/^./, (ch) => ch.toUpperCase()),
        code,
        name: code,
        active: true,
        sort_order: 0,
      })),
    }
  })
}
