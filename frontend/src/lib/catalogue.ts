/**
 * Catalogue resource API (ILMDAS-37; FR-CAT-001..003, UC-01).
 *
 * Catalogue fields will be customised later; e-books are the current focus.
 * Authorized library and archive staff create, view and edit records. The server
 * assigns the stable identifier; clients never send it, so an edit keeps the same one.
 */

import { getJson, sendJson } from "@/lib/apiErrors"

export type ResourceType =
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

export const RESOURCE_TYPE_LABELS: Record<ResourceType, string> = {
  ebook: "E-book",
  book: "Book",
  audiobook: "Audiobook",
  journal: "Journal",
  article: "Article",
  thesis: "Thesis",
  report: "Report",
  manuscript: "Manuscript",
  map: "Map",
  video: "Video",
  audio: "Audio",
  digital_object: "Digital object",
  other: "Other",
}

export const RESOURCE_TYPES = Object.keys(RESOURCE_TYPE_LABELS) as ResourceType[]

export type AccessLevel = "public" | "member" | "staff" | "restricted"

export const ACCESS_LEVEL_LABELS: Record<AccessLevel, string> = {
  public: "Public",
  member: "Members only",
  staff: "Staff only",
  restricted: "Restricted",
}

export const ACCESS_LEVELS = Object.keys(ACCESS_LEVEL_LABELS) as AccessLevel[]

export type ResourceStatus = "draft" | "published"

export type IndexStatus = "not_indexed" | "indexed" | "failed"

export type CatalogueOption = {
  value: string
  label: string
}

export type CatalogueMetadata = {
  resource_types: CatalogueOption[]
  access_levels: CatalogueOption[]
  languages: CatalogueOption[]
  ownerships: CatalogueOption[]
  categories: CatalogueOption[]
  statuses: CatalogueOption[]
}

function options(labels: Record<string, string>): CatalogueOption[] {
  return Object.entries(labels).map(([value, label]) => ({ value, label }))
}

export const DEFAULT_METADATA: CatalogueMetadata = {
  resource_types: options(RESOURCE_TYPE_LABELS),
  access_levels: options(ACCESS_LEVEL_LABELS),
  languages: [
    { value: "om", label: "Afaan Oromoo" },
    { value: "en", label: "English" },
    { value: "am", label: "Amharic" },
  ],
  ownerships: [
    { value: "library", label: "Library owned" },
    { value: "external", label: "External" },
  ],
  categories: [
    { value: "computer_science", label: "Computer science" },
    { value: "history", label: "History" },
    { value: "literature", label: "Literature" },
    { value: "science", label: "Science" },
    { value: "social_sciences", label: "Social sciences" },
    { value: "reference", label: "Reference" },
    { value: "other", label: "Other" },
  ],
  statuses: [
    { value: "draft", label: "Draft" },
    { value: "published", label: "Published" },
  ],
}

export type Resource = {
  id: number
  identifier: string
  title: string
  creator: string
  resource_type: ResourceType
  resource_type_label: string
  publication_date: string
  language: string
  language_label: string
  ownership: string
  ownership_label: string
  category: string
  category_label: string
  access_level: AccessLevel
  access_level_label: string
  status: ResourceStatus
  status_label: string
  published_at: string | null
  index_status: IndexStatus
  index_status_label: string
  index_error: string
  indexed_at: string | null
  last_index_attempt_at: string | null
  created_by: number | null
  created_by_name: string | null
  updated_by: number | null
  updated_by_name: string | null
  created_at: string
  updated_at: string
}

export type ResourceInput = {
  title: string
  creator: string
  resource_type: ResourceType
  publication_date: string
  language: string
  ownership: string
  category: string
  access_level: AccessLevel
}

export function fetchResources(): Promise<Resource[]> {
  return getJson("/api/v1/catalogue/resources/", "Could not load catalogue resources.")
}

export function fetchResource(id: number): Promise<Resource> {
  return getJson(`/api/v1/catalogue/resources/${id}/`, "Could not load this resource.")
}

export function fetchCatalogueMetadata(): Promise<CatalogueMetadata> {
  return getJson("/api/v1/catalogue/resources/metadata/", "Could not load catalogue options.")
}

export function createResource(input: ResourceInput): Promise<Resource> {
  return sendJson("/api/v1/catalogue/resources/", input, "The resource could not be created.")
}

export function updateResource(id: number, input: ResourceInput): Promise<Resource> {
  return sendJson(
    `/api/v1/catalogue/resources/${id}/`,
    input,
    "The resource could not be updated.",
    "PATCH"
  )
}

export function publishResource(id: number): Promise<Resource> {
  return sendJson(
    `/api/v1/catalogue/resources/${id}/publish/`,
    undefined,
    "The resource could not be published."
  )
}

export function retryResourceIndex(id: number): Promise<Resource> {
  return sendJson(
    `/api/v1/catalogue/resources/${id}/reindex/`,
    undefined,
    "The search index could not be updated."
  )
}
