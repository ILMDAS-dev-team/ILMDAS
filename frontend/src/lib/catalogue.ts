/**
 * Catalogue resource API (ILMDAS-37; FR-CAT-001..003, UC-01).
 *
 * Catalogue fields will be customised later; e-books are the current focus.
 * Authorized library and archive staff create, view and edit records. The server
 * assigns the stable identifier; clients never send it, so an edit keeps the same one.
 */

import { apiBaseUrl, apiFetch, csrfHeader, ensureCsrfCookie } from "@/lib/api"
import { getJson, readApiError, sendJson } from "@/lib/apiErrors"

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
  // Resource types are configurable; administrators may add new codes.
  | (string & {})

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

export type AcquisitionModel = "purchased" | "subscription" | "open_access" | "dda"
export type AccessScope = "public" | "registered_members" | "on_campus_only" | "staff_only"
export type CarrierType = "text" | "computer" | "online_resource"
export type EbookFileFormat = "epub" | "pdf" | "pdf_a" | "other"
export type WcagLevel = "A" | "AA" | "AAA"

export const ACQUISITION_MODELS: CatalogueOption[] = [
  { value: "purchased", label: "Purchased" },
  { value: "subscription", label: "Subscription" },
  { value: "open_access", label: "Open access" },
  { value: "dda", label: "Demand-driven acquisition (DDA)" },
]

export const ACCESS_SCOPES: CatalogueOption[] = [
  { value: "public", label: "Public" },
  { value: "registered_members", label: "Registered members" },
  { value: "on_campus_only", label: "On-campus only" },
  { value: "staff_only", label: "Staff only" },
]

export const CARRIERS: CatalogueOption[] = [
  { value: "text", label: "Text" },
  { value: "computer", label: "Computer" },
  { value: "online_resource", label: "Online resource" },
]

export const EBOOK_FILE_FORMATS: CatalogueOption[] = [
  { value: "epub", label: "EPUB" },
  { value: "pdf", label: "PDF" },
  { value: "pdf_a", label: "PDF/A" },
  { value: "other", label: "Other" },
]

export const WCAG_LEVELS: CatalogueOption[] = [
  { value: "A", label: "Level A" },
  { value: "AA", label: "Level AA" },
  { value: "AAA", label: "Level AAA" },
]

export const ACCESS_SCOPE_FOR_LEVEL: Record<AccessLevel, AccessScope> = {
  public: "public",
  member: "registered_members",
  restricted: "on_campus_only",
  staff: "staff_only",
}

export const ACCESS_LEVEL_FOR_SCOPE: Record<AccessScope, AccessLevel> = {
  public: "public",
  registered_members: "member",
  on_campus_only: "restricted",
  staff_only: "staff",
}

export type ResourceStatus = "draft" | "pending_review" | "published" | "archived"

export const RESOURCE_STATUS_LABELS: Record<ResourceStatus, string> = {
  draft: "Draft",
  pending_review: "Pending review",
  published: "Published",
  archived: "Archived",
}

export type IndexStatus = "not_indexed" | "indexed" | "failed"

export type CatalogueOption = {
  value: string
  label: string
}

export type ResourceTypeOption = CatalogueOption & {
  code: string
  name: string
  is_physical: boolean
  is_digital: boolean
  allowed_formats: string[]
  default_access_level: AccessLevel
  active: boolean
  sort_order: number
}

export type CategoryOption = CatalogueOption & {
  code: string
  name: string
  ddc_reference: string
  parent: number | null
  active: boolean
  sort_order: number
}

export type CatalogueMetadata = {
  resource_types: CatalogueOption[]
  resource_type_options?: ResourceTypeOption[]
  access_levels: CatalogueOption[]
  languages: CatalogueOption[]
  ownerships: CatalogueOption[]
  categories: CatalogueOption[]
  category_options?: CategoryOption[]
  statuses: CatalogueOption[]
  creator_roles?: CatalogueOption[]
  carriers?: CatalogueOption[]
  acquisition_models?: CatalogueOption[]
  access_scopes?: CatalogueOption[]
  file_formats?: CatalogueOption[]
  wcag_levels?: CatalogueOption[]
  physical?: ResourceTypeOption[]
  digital?: ResourceTypeOption[]
}

const LEGACY_TYPE_FLAGS: Record<string, { physical: boolean; digital: boolean }> = {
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

const LEGACY_ALLOWED_FORMATS: Record<string, string[]> = {
  ebook: ["pdf", "epub"],
  audiobook: ["audio"],
  journal: ["pdf"],
  article: ["pdf"],
  thesis: ["pdf"],
  report: ["pdf"],
  manuscript: ["image", "pdf"],
  map: ["image", "pdf"],
  video: ["video"],
  audio: ["audio"],
  digital_object: ["image", "pdf"],
  other: [],
}

function legacyTypeOptions(): ResourceTypeOption[] {
  return RESOURCE_TYPES.map((code, index) => {
    const key = String(code)
    const flags = LEGACY_TYPE_FLAGS[key] ?? { physical: true, digital: true }
    const label = RESOURCE_TYPE_LABELS[key as keyof typeof RESOURCE_TYPE_LABELS] ?? key
    return {
      value: key,
      label,
      code: key,
      name: label,
      is_physical: flags.physical,
      is_digital: flags.digital,
      allowed_formats: LEGACY_ALLOWED_FORMATS[key] ?? [],
      default_access_level: "public" as AccessLevel,
      active: true,
      sort_order: index,
    }
  })
}

function options(labels: Record<string, string>): CatalogueOption[] {
  return Object.entries(labels).map(([value, label]) => ({ value, label }))
}

const LEGACY_CATEGORY_LABELS: Record<string, string> = {
  computer_science: "Computer science",
  history: "History",
  literature: "Literature",
  science: "Science",
  social_sciences: "Social sciences",
  reference: "Reference",
  other: "Other",
}

const LEGACY_RESOURCE_TYPES = legacyTypeOptions()
const LEGACY_CATEGORIES: CategoryOption[] = Object.entries(LEGACY_CATEGORY_LABELS).map(
  ([code, name], index) => ({
    value: code,
    label: name,
    code,
    name,
    ddc_reference: "",
    parent: null,
    active: true,
    sort_order: index,
  })
)

export const DEFAULT_METADATA: CatalogueMetadata = {
  resource_types: options(RESOURCE_TYPE_LABELS),
  resource_type_options: LEGACY_RESOURCE_TYPES,
  access_levels: options(ACCESS_LEVEL_LABELS),
  languages: [
    { value: "om", label: "Afaan Oromoo" },
    { value: "en", label: "English" },
    { value: "am", label: "Amharic" },
    { value: "orm", label: "Afaan Oromoo" },
    { value: "eng", label: "English" },
    { value: "amh", label: "Amharic" },
  ],
  ownerships: [
    { value: "library", label: "Library owned" },
    { value: "licensed_digital", label: "Licensed digital" },
    { value: "external", label: "External" },
  ],
  categories: LEGACY_CATEGORIES.map(({ value, label }) => ({ value, label })),
  category_options: LEGACY_CATEGORIES,
  statuses: [
    { value: "draft", label: "Draft" },
    { value: "pending_review", label: "Pending review" },
    { value: "published", label: "Published" },
    { value: "archived", label: "Archived" },
  ],
  creator_roles: [
    { value: "author", label: "Author" },
    { value: "editor", label: "Editor" },
    { value: "translator", label: "Translator" },
    { value: "illustrator", label: "Illustrator" },
    { value: "photographer", label: "Photographer" },
    { value: "contributor", label: "Contributor" },
  ],
  carriers: CARRIERS,
  acquisition_models: ACQUISITION_MODELS,
  access_scopes: ACCESS_SCOPES,
  file_formats: EBOOK_FILE_FORMATS,
  wcag_levels: WCAG_LEVELS,
  physical: LEGACY_RESOURCE_TYPES.filter((option) => option.is_physical),
  digital: LEGACY_RESOURCE_TYPES.filter((option) => option.is_digital),
}

/** The configured option for a selected type code, or null when none matches. */
export function resourceTypeOption(
  metadata: CatalogueMetadata,
  code: string
): ResourceTypeOption | null {
  const configured = metadata.resource_type_options ?? metadata.resource_types ?? []
  const found = configured.find((option) => option.value === code)
  if (found) {
    if ("is_physical" in found && "is_digital" in found) return found as ResourceTypeOption
    return LEGACY_RESOURCE_TYPES.find((option) => option.value === code) ?? null
  }
  return LEGACY_RESOURCE_TYPES.find((option) => option.value === code) ?? null
}

export type ResourceCreator = {
  id?: number
  name: string
  role: string
  role_label?: string
  affiliation?: string
  authority_record?: number | null
  authority_record_name?: string
  sort_order?: number
}

export type ResourceJournal = {
  id?: number
  status?: string
  issn?: string
  e_issn?: string
  publisher?: string
  frequency?: string
  website?: string
}

export type ResourceArticle = {
  id?: number
  journal?: number | null
  issue?: number | null
  volume?: string
  issue_number?: string
  first_page?: string
  last_page?: string
  abstract?: string
  keywords?: string[]
  authors?: string[]
  status?: string
  peer_review_status?: string
}

export type ResourceReport = {
  id?: number
  series?: string
  report_number?: string
  issuing_body?: string
  period?: string
  version?: string
  supersedes?: number | null
  status?: string
  workflow_status?: string
}

export type Resource = {
  id: number
  identifier: string
  uuid?: string
  title: string
  creator: string
  resource_type: ResourceType
  resource_type_label: string
  publication_date: string
  original_calendar_label?: string
  language: string
  language_label: string
  ownership: string
  ownership_label: string
  category: string
  category_label: string
  categories?: string[]
  creators?: ResourceCreator[]
  journal?: ResourceJournal | null
  article?: ResourceArticle | null
  report?: ResourceReport | null
  access_level: AccessLevel
  access_level_label: string
  description: string
  subtitle?: string
  access_scope?: AccessScope | ""
  access_scope_label?: string
  carrier?: CarrierType | ""
  carrier_label?: string
  publisher?: string
  publication_year?: number | null
  acquisition_model?: AcquisitionModel | ""
  acquisition_model_label?: string
  vendor_url?: string
  file_format?: EbookFileFormat | ""
  file_format_label?: string
  place_of_publication?: string
  series_name?: string
  series_volume?: string
  e_isbn?: string
  doi?: string
  oclc_number?: string
  edition_statement?: string
  lcsh_headings?: string[]
  mesh_headings?: string[]
  tags?: string[]
  target_audience?: string
  reading_level?: string
  ddc_classification?: string
  lc_call_number?: string
  summary?: string
  table_of_contents?: string
  related_print_record?: number | null
  license_statement?: string
  creative_commons_uri?: string
  vendor_contract_id?: string
  concurrent_user_limit?: number | null
  loan_period_days?: number | null
  drm_enabled?: boolean | null
  offline_download_allowed?: boolean | null
  printing_allowed?: boolean | null
  copy_quota?: number | null
  embargo_start_date?: string | null
  subscription_expiry_date?: string | null
  screen_reader_ready?: boolean | null
  has_alt_text?: boolean | null
  tagged_pdf?: boolean | null
  wcag_level?: WcagLevel | ""
  wcag_level_label?: string
  cover_image_reference?: string
  accession_number?: string
  collection?: string
  acquisition_source?: string
  acquisition_cost?: string | number | null
  file_name?: string
  file_mime?: string
  file_size?: number | null
  file_sha256?: string
  pages?: number | null
  reflowable?: boolean | null
  scan_status?: string
  scan_status_label?: string
  ocr_status?: string
  fulltext_index_status?: string
  storage_object_key?: string
  has_cover: boolean
  /** A complete access copy is linked in the Archive (see `@/lib/archive`). */
  has_file: boolean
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

export type ResourceCreatorInput = Omit<ResourceCreator, "authority_record"> & {
  /** Authority record identifier (e.g. AUTH-0001) or numeric ID. */
  authority_record?: string | number | null
}

export type ResourceInput = {
  title: string
  creator: string
  resource_type: ResourceType
  publication_date: string
  original_calendar_label?: string
  language: string
  ownership: string
  category: string
  categories?: string[]
  creators?: ResourceCreatorInput[]
  journal?: ResourceJournal
  article?: ResourceArticle
  report?: ResourceReport
  access_level: AccessLevel
  description: string
  subtitle?: string
  access_scope?: AccessScope
  carrier?: CarrierType
  publisher?: string
  publication_year?: number | null
  acquisition_model?: AcquisitionModel
  vendor_url?: string
  file_format?: EbookFileFormat
  place_of_publication?: string
  series_name?: string
  series_volume?: string
  e_isbn?: string
  doi?: string
  oclc_number?: string
  edition_statement?: string
  lcsh_headings?: string[]
  mesh_headings?: string[]
  tags?: string[]
  target_audience?: string
  reading_level?: string
  ddc_classification?: string
  lc_call_number?: string
  summary?: string
  table_of_contents?: string
  related_print_record?: number | null
  license_statement?: string
  creative_commons_uri?: string
  vendor_contract_id?: string
  concurrent_user_limit?: number | null
  loan_period_days?: number | null
  drm_enabled?: boolean | null
  offline_download_allowed?: boolean | null
  printing_allowed?: boolean | null
  copy_quota?: number | null
  embargo_start_date?: string | null
  subscription_expiry_date?: string | null
  screen_reader_ready?: boolean | null
  has_alt_text?: boolean | null
  tagged_pdf?: boolean | null
  wcag_level?: WcagLevel
  cover_image_reference?: string
  accession_number?: string
  collection?: string
  acquisition_source?: string
  acquisition_cost?: string | null
}

export type EbookCreatorDraft = {
  name: string
  role: string
  affiliation: string
  authority_record: string
  authority_record_name?: string
}

export type EbookDraft = {
  subtitle: string
  creators: EbookCreatorDraft[]
  carrier: string
  publisher: string
  publication_year: string
  acquisition_model: string
  access_scope: string
  vendor_url: string
  file_format: string
  e_isbn: string
  doi: string
  oclc_number: string
  edition_statement: string
  lcsh_headings: string
  mesh_headings: string
  ddc_classification: string
  lc_call_number: string
  summary: string
  table_of_contents: string
  related_print_record: string
  license_statement: string
  creative_commons_uri: string
  vendor_contract_id: string
  concurrent_user_limit: string
  loan_period_days: string
  drm_enabled: string
  offline_download_allowed: string
  printing_allowed: string
  copy_quota: string
  embargo_start_date: string
  subscription_expiry_date: string
  screen_reader_ready: string
  has_alt_text: string
  tagged_pdf: string
  wcag_level: string
  cover_image_reference: string
}

export const EMPTY_EBOOK_DRAFT: EbookDraft = {
  subtitle: "",
  creators: [],
  carrier: "online_resource",
  publisher: "",
  publication_year: "",
  acquisition_model: "",
  access_scope: "public",
  vendor_url: "",
  file_format: "epub",
  e_isbn: "",
  doi: "",
  oclc_number: "",
  edition_statement: "",
  lcsh_headings: "",
  mesh_headings: "",
  ddc_classification: "",
  lc_call_number: "",
  summary: "",
  table_of_contents: "",
  related_print_record: "",
  license_statement: "",
  creative_commons_uri: "",
  vendor_contract_id: "",
  concurrent_user_limit: "",
  loan_period_days: "",
  drm_enabled: "",
  offline_download_allowed: "",
  printing_allowed: "",
  copy_quota: "",
  embargo_start_date: "",
  subscription_expiry_date: "",
  screen_reader_ready: "",
  has_alt_text: "",
  tagged_pdf: "",
  wcag_level: "",
  cover_image_reference: "",
}

export type PhysicalItemInput = {
  resource: number
  call_number?: string
  location_room?: string
  location_shelf?: string
  status?: string
  loanable?: boolean
  circulation_eligible?: boolean
}

export type PhysicalItem = PhysicalItemInput & {
  id: number
  barcode: string
  location: string
  status_label: string
}

export function createPhysicalItem(input: PhysicalItemInput): Promise<PhysicalItem> {
  return sendJson("/api/v1/circulation/items/", input, "The physical copy could not be registered.")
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

export function submitReviewResource(id: number): Promise<Resource> {
  return sendJson(
    `/api/v1/catalogue/resources/${id}/submit-review/`,
    undefined,
    "The resource could not be submitted for review."
  )
}

export function archiveResource(id: number): Promise<Resource> {
  return sendJson(
    `/api/v1/catalogue/resources/${id}/archive/`,
    undefined,
    "The resource could not be archived."
  )
}

export function restoreResource(id: number): Promise<Resource> {
  return sendJson(
    `/api/v1/catalogue/resources/${id}/restore/`,
    undefined,
    "The resource could not be restored."
  )
}

export function retryResourceIndex(id: number): Promise<Resource> {
  return sendJson(
    `/api/v1/catalogue/resources/${id}/reindex/`,
    undefined,
    "The search index could not be updated."
  )
}

// ---- Cover image (ILMDAS-55). Files are digital objects: see `@/lib/archive`. ----

export type ResourceUpload = "cover"

/** Upload a cover (JPEG, PNG or WebP). Multipart: the browser sets the type. */
export async function uploadResourceAsset(
  id: number,
  kind: ResourceUpload,
  file: File
): Promise<Resource> {
  const csrfToken = await ensureCsrfCookie()
  const form = new FormData()
  form.append("file", file)
  const { response } = await apiFetch(`/api/v1/catalogue/resources/${id}/${kind}/`, {
    method: "POST",
    headers: csrfHeader(csrfToken),
    body: form,
  })
  if (!response.ok) {
    throw await readApiError(response, "The cover could not be uploaded.")
  }
  return (await response.json()) as Resource
}

export async function removeResourceAsset(id: number, kind: ResourceUpload): Promise<Resource> {
  const csrfToken = await ensureCsrfCookie()
  const { response } = await apiFetch(`/api/v1/catalogue/resources/${id}/${kind}/`, {
    method: "DELETE",
    headers: csrfHeader(csrfToken),
  })
  if (!response.ok) {
    throw await readApiError(response, "The cover could not be removed.")
  }
  return (await response.json()) as Resource
}

/** Staff preview of the cover, drafts included. `version` busts the browser cache after a change. */
export function resourceCoverUrl(id: number, version: string): string {
  return `${apiBaseUrl()}/api/v1/catalogue/resources/${id}/cover/?v=${encodeURIComponent(version)}`
}

// ---- Configurable catalogue categories (ResourceCategoryManageViewSet) ----

export type ManagedCategory = {
  id: number
  code: string
  name: string
  ddc_reference: string
  parent: number | null
  active: boolean
  sort_order: number
  created_at: string
  updated_at: string
}

export type ManagedCategoryInput = {
  code: string
  name: string
  ddc_reference?: string
  parent?: number | null
  active?: boolean
  sort_order?: number
}

const CATEGORIES_MANAGE_URL = "/api/v1/catalogue/manage/categories/"

export function fetchManagedCategories(): Promise<ManagedCategory[]> {
  return getJson(CATEGORIES_MANAGE_URL, "Could not load categories.")
}

export function createManagedCategory(input: ManagedCategoryInput): Promise<ManagedCategory> {
  return sendJson(CATEGORIES_MANAGE_URL, input, "The category could not be created.")
}

export function updateManagedCategory(
  id: number,
  input: Partial<Omit<ManagedCategoryInput, "code">>
): Promise<ManagedCategory> {
  return sendJson(
    `${CATEGORIES_MANAGE_URL}${id}/`,
    input,
    "The category could not be updated.",
    "PATCH"
  )
}
