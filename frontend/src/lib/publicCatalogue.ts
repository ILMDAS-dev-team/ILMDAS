/**
 * The public catalogue: browse, search and open published resources by format.
 *
 * These types match the public catalogue API (`/api/v1/catalogue/items/`). The fetchers
 * read that API. With NEXT_PUBLIC_CATALOGUE_SOURCE=sample they read the sample adapter
 * in `catalogueSample.ts` instead, which answers with the same shapes: for tests, and
 * for demos without a backend. Components only use this module.
 */

import type { AccessReason, ResourceAccess } from "@/lib/access"
import { apiBaseUrl } from "@/lib/api"
import { getJson } from "@/lib/apiErrors"
import * as sample from "@/lib/catalogueSample"

// ---- Vocabularies (the same codes as the backend) ----

export const FORMATS = ["all", "books", "journals", "video", "audio", "archives"] as const
export type CatalogueFormat = (typeof FORMATS)[number]

export type ItemType =
  | "ebook"
  | "book"
  | "audiobook"
  | "journal"
  | "article"
  | "thesis"
  | "report"
  | "manuscript"
  | "map"
  | "video"
  | "audio"
  | "digital_object"
  | "other"

export type PublicTypeOption = {
  value: string
  label: string
  code?: string
  name?: string
  is_physical?: boolean
  is_digital?: boolean
  allowed_formats?: string[]
  default_access_level?: string
  active?: boolean
  sort_order?: number
}

export type PublicCategoryOption = {
  value: string
  label: string
  code?: string
  name?: string
  ddc_reference?: string
  parent?: number | null
  active?: boolean
  sort_order?: number
}

/** Legacy type flags, used by the sample adapter and when the API is unavailable. */
export const TYPE_CAPABILITIES: Record<string, { physical: boolean; digital: boolean }> = {
  ebook: { physical: false, digital: true },
  book: { physical: true, digital: false },
  audiobook: { physical: false, digital: true },
  journal: { physical: true, digital: true },
  article: { physical: false, digital: true },
  thesis: { physical: false, digital: true },
  report: { physical: false, digital: true },
  manuscript: { physical: true, digital: true },
  map: { physical: true, digital: true },
  video: { physical: false, digital: true },
  audio: { physical: false, digital: true },
  digital_object: { physical: false, digital: true },
  other: { physical: true, digital: true },
}

export const FALLBACK_TYPE_OPTIONS: PublicTypeOption[] = (
  Object.keys(TYPE_CAPABILITIES) as ItemType[]
).map((code) => ({
  value: code,
  label: code.replace(/_/g, " ").replace(/^./, (ch) => ch.toUpperCase()),
  code,
  name: code,
  is_physical: TYPE_CAPABILITIES[code].physical,
  is_digital: TYPE_CAPABILITIES[code].digital,
  active: true,
  sort_order: 0,
}))

export function typeCapabilities(type: string): { physical: boolean; digital: boolean } {
  return TYPE_CAPABILITIES[type] ?? { physical: false, digital: false }
}

/** Which resource types each tab shows. `other` appears only under All items. */
export const FORMAT_TYPES: Record<Exclude<CatalogueFormat, "all">, ItemType[]> = {
  books: ["ebook", "book"],
  journals: ["journal", "article", "thesis", "report"],
  video: ["video"],
  audio: ["audio", "audiobook"],
  archives: ["manuscript", "map", "digital_object"],
}

export const CATEGORIES = [
  "computer_science",
  "history",
  "literature",
  "science",
  "social_sciences",
  "reference",
  "other",
] as const
export type Category = (typeof CATEGORIES)[number]

export const ITEM_LANGUAGES = ["om", "en", "am"] as const
export type ItemLanguage = (typeof ITEM_LANGUAGES)[number]

/** `member` also matches restricted items: both need a plan. */
export const ACCESS_FILTERS = ["public", "member"] as const
export type AccessFilter = (typeof ACCESS_FILTERS)[number]

export const SORTS = ["recent", "title"] as const
export type CatalogueSort = (typeof SORTS)[number]

export const PAGE_SIZE = 24

export function formatOf(type: ItemType): Exclude<CatalogueFormat, "all"> | null {
  for (const [format, types] of Object.entries(FORMAT_TYPES)) {
    if (types.includes(type)) return format as Exclude<CatalogueFormat, "all">
  }
  return null
}

// ---- API shapes ----

export type ItemAccessSummary = { can_read: boolean; reason: AccessReason }

export type CatalogueItem = {
  id: number
  identifier: string
  title: string
  creator: string
  resource_type: ItemType
  format: Exclude<CatalogueFormat, "all"> | null
  publication_date: string
  publication_year: string
  language: ItemLanguage
  category: Category
  access_level: "public" | "member" | "restricted"
  published_at: string | null
  has_file: boolean
  has_cover: boolean
  access: ItemAccessSummary
}

/** A file the reader may play or read: a complete access copy (ILMDAS-40, ILMDAS-61). */
export type ItemMedia = {
  id: number
  kind: "pdf" | "epub" | "image" | "audio" | "video"
  label: string
  mime: string
  size: number
  duration_seconds: number | null
  pages: number | null
  rights_statement: string
  attribution: string
  source_url: string
  /** Draw the on-screen mark over this file (FR-ARC-004). */
  watermark_required?: boolean
  /** Approved text only, and only for readers who may open the file (ILMDAS-180). */
  transcript?: string
  /** Decided by the server for this reader; the stream is checked again on every request. */
  can_open: boolean
}

/** A physical copy (ILMDAS-43). `location` is empty when the reader may not see the record. */
export type ItemCopy = {
  call_number: string
  location: string
  status: "available" | "on_loan" | "reserved" | "in_maintenance" | "missing" | "restricted"
  status_label: string
  loanable: boolean
}

export type PublicAcquisitionModel = "purchased" | "subscription" | "open_access" | "dda"
export type PublicAccessScope = "public" | "registered_members" | "on_campus_only" | "staff_only"
export type PublicWcagLevel = "A" | "AA" | "AAA"

export type CatalogueItemDetail = Omit<CatalogueItem, "access"> & {
  description: string
  access: ResourceAccess
  media: ItemMedia[]
  copies: ItemCopy[]
  /** Approved public e-book metadata; optional for legacy records and older payloads. */
  subtitle?: string
  publisher?: string
  place_of_publication?: string
  series_name?: string
  series_volume?: string
  tags?: string[]
  target_audience?: string
  reading_level?: string
  acquisition_model?: PublicAcquisitionModel | ""
  access_scope?: PublicAccessScope | ""
  edition_statement?: string
  e_isbn?: string
  doi?: string
  oclc_number?: string
  lcsh_headings?: string[]
  mesh_headings?: string[]
  ddc_classification?: string
  lc_call_number?: string
  summary?: string
  table_of_contents?: string
  license_statement?: string
  creative_commons_uri?: string
  screen_reader_ready?: boolean | null
  has_alt_text?: boolean | null
  tagged_pdf?: boolean | null
  wcag_level?: PublicWcagLevel | ""
}

export type CataloguePage = {
  count: number
  page: number
  total_pages: number
  page_size: number
  next: number | null
  previous: number | null
  results: CatalogueItem[]
}

export type CatalogueFacets = {
  formats: Record<CatalogueFormat, number>
  categories: Record<Category, number>
  /** Configured vocabularies and capability facets (from `/items/facets/`). */
  types?: Record<string, number>
  physical?: Record<string, number>
  digital?: Record<string, number>
  resource_types?: PublicTypeOption[]
  category_options?: PublicCategoryOption[]
}

// ---- Filters in the URL ----

export type CatalogueFilters = {
  format: CatalogueFormat
  q: string
  /** Configured resource type code, or blank for every type. */
  type: string
  /** Filter to physical-capable types (`physical=1`). */
  physical: "" | "1"
  /** Filter to digital-capable types (`digital=1`). */
  digital: "" | "1"
  category: Category | ""
  language: ItemLanguage | ""
  access: AccessFilter | ""
  sort: CatalogueSort
  page: number
}

export const DEFAULT_FILTERS: CatalogueFilters = {
  format: "all",
  q: "",
  type: "",
  physical: "",
  digital: "",
  category: "",
  language: "",
  access: "",
  sort: "recent",
  page: 1,
}

type SearchParams = Record<string, string | string[] | undefined>

function first(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value)?.trim() ?? ""
}

function pick<T extends string>(value: string, allowed: readonly T[], fallback: T | ""): T | "" {
  return (allowed as readonly string[]).includes(value) ? (value as T) : fallback
}

/**
 * Homepage category links are managed in the CMS and may use their own slugs. Accept a
 * backend code (`social-sciences` → `social_sciences`) or a few common aliases.
 */
const CATEGORY_ALIASES: Record<string, Category> = {
  computer: "computer_science",
  computing: "computer_science",
  social: "social_sciences",
  research: "reference",
  culture: "social_sciences",
  language: "literature",
}

export function normaliseCategory(slug: string): Category | null {
  const value = slug.trim().toLowerCase().replace(/-/g, "_")
  if ((CATEGORIES as readonly string[]).includes(value)) return value as Category
  return CATEGORY_ALIASES[value] ?? null
}

function flag(value: string): "" | "1" {
  return ["1", "true", "yes"].includes(value.trim().toLowerCase()) ? "1" : ""
}

export type ParsedFilters = { filters: CatalogueFilters; droppedCategory: string | null }

/** Read the filters from the URL, dropping anything the catalogue doesn't know. */
export function parseCatalogueFilters(params: SearchParams): ParsedFilters {
  const rawCategory = first(params.category)
  const category = rawCategory ? normaliseCategory(rawCategory) : null
  const page = Number.parseInt(first(params.page), 10)
  return {
    filters: {
      format: (pick(first(params.format), FORMATS, "all") || "all") as CatalogueFormat,
      q: first(params.q).replace(/\s+/g, " ").slice(0, 200),
      type: first(params.type).slice(0, 64),
      physical: flag(first(params.physical)),
      digital: flag(first(params.digital)),
      category: category ?? "",
      language: pick(first(params.language), ITEM_LANGUAGES, ""),
      access: pick(first(params.access), ACCESS_FILTERS, ""),
      sort: (pick(first(params.sort), SORTS, "recent") || "recent") as CatalogueSort,
      page: Number.isFinite(page) && page > 1 ? page : 1,
    },
    droppedCategory: rawCategory && !category ? rawCategory : null,
  }
}

/**
 * The query string for a set of filters. Changing any filter goes back to page 1 unless
 * a page is given. Defaults are left out, so URLs stay short.
 */
export function catalogueQueryString(
  filters: CatalogueFilters,
  overrides: Partial<CatalogueFilters> = {}
): string {
  const next = { ...filters, ...overrides }
  if (!("page" in overrides)) next.page = 1
  const query = new URLSearchParams()
  if (next.format !== "all") query.set("format", next.format)
  if (next.q) query.set("q", next.q)
  if (next.type) query.set("type", next.type)
  if (next.physical) query.set("physical", "1")
  if (next.digital) query.set("digital", "1")
  if (next.category) query.set("category", next.category)
  if (next.language) query.set("language", next.language)
  if (next.access) query.set("access", next.access)
  if (next.sort !== "recent") query.set("sort", next.sort)
  if (next.page > 1) query.set("page", String(next.page))
  return query.toString()
}

export function catalogueHref(
  filters: CatalogueFilters,
  overrides: Partial<CatalogueFilters> = {}
) {
  const query = catalogueQueryString(filters, overrides)
  return query ? `/catalogue?${query}` : "/catalogue"
}

/** Whether a search or filter is active (so results show instead of the landing view). */
export function hasActiveFilters(filters: CatalogueFilters): boolean {
  return Boolean(
    filters.q ||
    filters.type ||
    filters.physical ||
    filters.digital ||
    filters.category ||
    filters.language ||
    filters.access
  )
}

/** The label for a configured code, falling back to its configured name. */
export function configuredLabel(
  t: (key: string) => string,
  prefix: string,
  code: string,
  fallback: string
): string {
  const translated = t(`${prefix}.${code}`)
  return translated === `${prefix}.${code}` ? fallback : translated
}

/** Fill `{name}` placeholders in a translated string. */
export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in values ? String(values[name]) : match
  )
}

// ---- Fetchers ----

export const CATALOGUE_SOURCE: "api" | "sample" =
  process.env.NEXT_PUBLIC_CATALOGUE_SOURCE === "sample" ? "sample" : "api"

function apiQuery(filters: CatalogueFilters): string {
  const query = new URLSearchParams(catalogueQueryString(filters, { page: filters.page }))
  if (filters.format === "all") query.delete("format")
  return query.toString()
}

export function fetchItems(filters: CatalogueFilters): Promise<CataloguePage> {
  if (CATALOGUE_SOURCE === "sample") return sample.queryItems(filters)
  return getJson(
    `/api/v1/catalogue/items/?${apiQuery(filters)}`,
    "The catalogue could not be loaded."
  )
}

export function fetchItem(id: number): Promise<CatalogueItemDetail> {
  if (CATALOGUE_SOURCE === "sample") return sample.getItem(id)
  return getJson(`/api/v1/catalogue/items/${id}/`, "This item could not be loaded.")
}

/** Item counts per tab, and per category within `format`. */
/** The cover image, or null when there is none to show (sample data has no images). */
export function itemCoverUrl(item: { id: number; has_cover: boolean }): string | null {
  if (!item.has_cover || CATALOGUE_SOURCE === "sample") return null
  return `${apiBaseUrl()}/api/v1/catalogue/items/${item.id}/cover/`
}

/**
 * The e-book file for the reader. The API checks access again on every open. Sample
 * data opens one bundled PDF (public/catalogue-sample.pdf) for every book.
 */
export function itemReadUrl(id: number): string {
  if (CATALOGUE_SOURCE === "sample") return "/catalogue-sample.pdf"
  return `${apiBaseUrl()}/api/v1/catalogue/items/${id}/read/`
}

/** A video, audio or image file. Players request byte ranges, so seeking works. */
export function itemMediaUrl(id: number, objectId: number): string {
  return `${apiBaseUrl()}/api/v1/catalogue/items/${id}/media/${objectId}/`
}

/** Files shown in the player band: video, audio and scans. PDFs open in the reader. */
export function playableMedia(item: CatalogueItemDetail): ItemMedia[] {
  return item.media.filter((m) => m.kind === "video" || m.kind === "audio" || m.kind === "image")
}

/**
 * Whether the reader can open a PDF online. Sample data lists no files, so there an
 * e-book with a file counts.
 */
export function canReadPdf(item: CatalogueItemDetail): boolean {
  if (item.media.length > 0) return item.media.some((m) => m.kind === "pdf" && m.can_open)
  return item.resource_type === "ebook" && item.has_file && item.access.can_read
}

/** Item counts per tab, and per subject within `format`. */
export function fetchFacets(format: CatalogueFormat = "all"): Promise<CatalogueFacets> {
  if (CATALOGUE_SOURCE === "sample") return sample.facets(format)
  const query = format === "all" ? "" : `?format=${format}`
  return getJson(`/api/v1/catalogue/items/facets/${query}`, "The catalogue could not be loaded.")
}
