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
  | "audiovisual"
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
  audiovisual: "Audiovisual",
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

export type Resource = {
  id: number
  identifier: string
  title: string
  creator: string
  resource_type: ResourceType
  resource_type_label: string
  publication_date: string | null
  language: string
  ownership: string
  category: string
  access_level: AccessLevel
  access_level_label: string
  created_by: number | null
  created_at: string
  updated_at: string
}

export type ResourceInput = {
  title: string
  creator: string
  resource_type: ResourceType
  publication_date: string | null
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
