"use client"

import { FormEvent, useCallback, useEffect, useRef, useState } from "react"
import { CategoryManager } from "@/components/CategoryManager"
import { EbookMetadataFields } from "@/components/EbookMetadataFields"
import { Icon } from "@/components/Icon"
import { ResourceFiles } from "@/components/ResourceFiles"
import { errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import { gregorianToEthiopian } from "@/lib/ethiopianCalendar"
import {
  ACCESS_LEVEL_FOR_SCOPE,
  ACCESS_SCOPE_FOR_LEVEL,
  archiveResource,
  createPhysicalItem,
  createResource,
  DEFAULT_METADATA,
  EMPTY_EBOOK_DRAFT,
  fetchCatalogueMetadata,
  fetchResource,
  fetchResources,
  publishResource,
  RESOURCE_STATUS_LABELS,
  restoreResource,
  retryResourceIndex,
  resourceTypeOption,
  submitReviewResource,
  updateResource,
  type AccessLevel,
  type AccessScope,
  type AcquisitionModel,
  type CarrierType,
  type CatalogueMetadata,
  type EbookCreatorDraft,
  type EbookDraft,
  type EbookFileFormat,
  type IndexStatus,
  type Resource,
  type ResourceArticle,
  type ResourceInput,
  type ResourceJournal,
  type ResourceReport,
  type ResourceStatus,
  type ResourceType,
  type WcagLevel,
} from "@/lib/catalogue"

type Draft = {
  title: string
  creator: string
  resource_type: ResourceType | ""
  publication_date: string
  original_calendar_label: string
  language: string
  ownership: string
  category: string
  access_level: AccessLevel
  description: string
  place_of_publication: string
  series_name: string
  series_volume: string
  tags: string
  target_audience: string
  reading_level: string
  accession_number: string
  collection: string
  acquisition_source: string
  acquisition_cost: string
  journal_issn: string
  journal_e_issn: string
  journal_publisher: string
  journal_frequency: string
  journal_website: string
  article_journal: string
  article_issue: string
  article_volume: string
  article_issue_number: string
  article_first_page: string
  article_last_page: string
  article_abstract: string
  article_keywords: string
  report_series: string
  report_number: string
  report_issuing_body: string
  report_period: string
  report_version: string
  report_supersedes: string
  physical_call_number: string
  physical_location_room: string
  physical_location_shelf: string
  physical_circulation_eligible: boolean
  digital_format: string
  digital_watermark_required: boolean
  ebook: EbookDraft
}

const DESCRIPTION_MAX = 2000

const EMPTY_DRAFT: Draft = {
  title: "",
  creator: "",
  resource_type: "",
  publication_date: "",
  original_calendar_label: "",
  language: "",
  ownership: "library",
  category: "other",
  access_level: "public",
  description: "",
  place_of_publication: "",
  series_name: "",
  series_volume: "",
  tags: "",
  target_audience: "",
  reading_level: "",
  accession_number: "",
  collection: "",
  acquisition_source: "",
  acquisition_cost: "",
  journal_issn: "",
  journal_e_issn: "",
  journal_publisher: "",
  journal_frequency: "",
  journal_website: "",
  article_journal: "",
  article_issue: "",
  article_volume: "",
  article_issue_number: "",
  article_first_page: "",
  article_last_page: "",
  article_abstract: "",
  article_keywords: "",
  report_series: "",
  report_number: "",
  report_issuing_body: "",
  report_period: "",
  report_version: "",
  report_supersedes: "",
  physical_call_number: "",
  physical_location_room: "",
  physical_location_shelf: "",
  physical_circulation_eligible: true,
  digital_format: "",
  digital_watermark_required: false,
  ebook: { ...EMPTY_EBOOK_DRAFT, creators: [] },
}

function freshDraft(): Draft {
  return { ...EMPTY_DRAFT, ebook: { ...EMPTY_EBOOK_DRAFT, creators: [] } }
}

const FORMAT_LABELS: Record<string, string> = {
  pdf: "PDF document",
  epub: "EPUB e-book",
  image: "Image",
  audio: "Audio",
  video: "Video",
}

function optionalNumber(value: string): number | null | undefined {
  const trimmed = value.trim()
  if (!trimmed) return undefined
  return /^\d+$/.test(trimmed) ? Number.parseInt(trimmed, 10) : undefined
}

function optionalInt(value: string): number | null {
  const trimmed = value.trim()
  return trimmed && /^\d+$/.test(trimmed) ? Number.parseInt(trimmed, 10) : null
}

function triState(value: string): boolean | null {
  if (value === "true") return true
  if (value === "false") return false
  return null
}

function triStateDraft(value: boolean | null | undefined): string {
  if (value === true) return "true"
  if (value === false) return "false"
  return ""
}

function numberDraft(value: number | null | undefined): string {
  return value === null || value === undefined ? "" : String(value)
}

function headingLines(values: string[] | undefined): string {
  return (values ?? []).join("\n")
}

function linesToHeadings(value: string): string[] {
  return value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
}

const PARTIAL_DATE = /^\d{4}(-\d{2}(-\d{2})?)?$/

function snapshot(draft: Draft): string {
  return JSON.stringify(draft)
}

function toDraft(resource: Resource): Draft {
  const journal: ResourceJournal = resource.journal ?? {}
  const article: ResourceArticle = resource.article ?? {}
  const report: ResourceReport = resource.report ?? {}
  const creators: EbookCreatorDraft[] = (resource.creators ?? []).map((row) => ({
    name: row.name,
    role: row.role || "author",
    affiliation: row.affiliation ?? "",
    authority_record: row.authority_record ? String(row.authority_record) : "",
    authority_record_name: row.authority_record_name ?? "",
  }))
  if (resource.resource_type === "ebook" && creators.length === 0 && resource.creator.trim()) {
    creators.push({
      name: resource.creator,
      role: "author",
      affiliation: "",
      authority_record: "",
      authority_record_name: "",
    })
  }
  return {
    title: resource.title,
    creator: resource.creator,
    resource_type: resource.resource_type,
    publication_date: resource.publication_date ?? "",
    original_calendar_label: resource.original_calendar_label ?? "",
    language: resource.language,
    ownership: resource.ownership,
    category: resource.category,
    access_level: resource.access_level,
    description: resource.description ?? "",
    place_of_publication: resource.place_of_publication ?? "",
    series_name: resource.series_name ?? "",
    series_volume: resource.series_volume ?? "",
    tags: headingLines(resource.tags),
    target_audience: resource.target_audience ?? "",
    reading_level: resource.reading_level ?? "",
    accession_number: resource.accession_number ?? "",
    collection: resource.collection ?? "",
    acquisition_source: resource.acquisition_source ?? "",
    acquisition_cost: numberDraft(
      resource.acquisition_cost === null || resource.acquisition_cost === undefined
        ? null
        : Number(resource.acquisition_cost)
    ),
    journal_issn: journal.issn ?? "",
    journal_e_issn: journal.e_issn ?? "",
    journal_publisher: journal.publisher ?? "",
    journal_frequency: journal.frequency ?? "",
    journal_website: journal.website ?? "",
    article_journal: article.journal ? String(article.journal) : "",
    article_issue: article.issue ? String(article.issue) : "",
    article_volume: article.volume ?? "",
    article_issue_number: article.issue_number ?? "",
    article_first_page: article.first_page ?? "",
    article_last_page: article.last_page ?? "",
    article_abstract: article.abstract ?? "",
    article_keywords: (article.keywords ?? []).join(", "),
    report_series: report.series ?? "",
    report_number: report.report_number ?? "",
    report_issuing_body: report.issuing_body ?? "",
    report_period: report.period ?? "",
    report_version: report.version ?? "",
    report_supersedes: report.supersedes ? String(report.supersedes) : "",
    physical_call_number: "",
    physical_location_room: "",
    physical_location_shelf: "",
    physical_circulation_eligible: true,
    digital_format: "",
    digital_watermark_required: false,
    ebook: {
      subtitle: resource.subtitle ?? "",
      creators,
      carrier: resource.carrier || "online_resource",
      publisher: resource.publisher ?? "",
      publication_year: numberDraft(resource.publication_year),
      acquisition_model: resource.acquisition_model ?? "",
      access_scope:
        resource.access_scope || ACCESS_SCOPE_FOR_LEVEL[resource.access_level] || "public",
      vendor_url: resource.vendor_url ?? "",
      file_format: resource.file_format ?? "",
      e_isbn: resource.e_isbn ?? "",
      doi: resource.doi ?? "",
      oclc_number: resource.oclc_number ?? "",
      edition_statement: resource.edition_statement ?? "",
      lcsh_headings: headingLines(resource.lcsh_headings),
      mesh_headings: headingLines(resource.mesh_headings),
      ddc_classification: resource.ddc_classification ?? "",
      lc_call_number: resource.lc_call_number ?? "",
      summary: resource.summary ?? "",
      table_of_contents: resource.table_of_contents ?? "",
      related_print_record: numberDraft(resource.related_print_record),
      license_statement: resource.license_statement ?? "",
      creative_commons_uri: resource.creative_commons_uri ?? "",
      vendor_contract_id: resource.vendor_contract_id ?? "",
      concurrent_user_limit: numberDraft(resource.concurrent_user_limit),
      loan_period_days: numberDraft(resource.loan_period_days),
      drm_enabled: triStateDraft(resource.drm_enabled),
      offline_download_allowed: triStateDraft(resource.offline_download_allowed),
      printing_allowed: triStateDraft(resource.printing_allowed),
      copy_quota: numberDraft(resource.copy_quota),
      embargo_start_date: resource.embargo_start_date ?? "",
      subscription_expiry_date: resource.subscription_expiry_date ?? "",
      screen_reader_ready: triStateDraft(resource.screen_reader_ready),
      has_alt_text: triStateDraft(resource.has_alt_text),
      tagged_pdf: triStateDraft(resource.tagged_pdf),
      wcag_level: resource.wcag_level ?? "",
      cover_image_reference: resource.cover_image_reference ?? "",
    },
  }
}

function toInput(draft: Draft): ResourceInput {
  const input: ResourceInput = {
    title: draft.title.trim(),
    creator: draft.creator.trim(),
    resource_type: draft.resource_type as ResourceType,
    publication_date: draft.publication_date.trim(),
    original_calendar_label: draft.original_calendar_label.trim(),
    language: draft.language,
    ownership: draft.ownership,
    category: draft.category,
    access_level: draft.access_level,
    description: draft.description.trim(),
    place_of_publication: draft.place_of_publication.trim(),
    series_name: draft.series_name.trim(),
    series_volume: draft.series_volume.trim(),
    tags: linesToHeadings(draft.tags),
    target_audience: draft.target_audience.trim(),
    reading_level: draft.reading_level.trim(),
    accession_number: draft.accession_number.trim(),
    collection: draft.collection.trim(),
    acquisition_source: draft.acquisition_source.trim(),
    acquisition_cost: draft.acquisition_cost.trim() || null,
  }
  if (draft.resource_type === "ebook") {
    const ebook = draft.ebook
    const creators = ebook.creators
      .map((row) => ({
        name: row.name.trim(),
        role: row.role || "author",
        affiliation: row.affiliation.trim(),
        ...(row.authority_record.trim() ? { authority_record: row.authority_record.trim() } : {}),
      }))
      .filter((row) => row.name)
    if (creators.length > 0) {
      input.creators = creators
      input.creator = creators[0].name
    }
    input.subtitle = ebook.subtitle.trim()
    input.carrier = (ebook.carrier || "online_resource") as CarrierType
    input.publisher = ebook.publisher.trim()
    if (ebook.publication_year.trim()) {
      input.publication_year = Number.parseInt(ebook.publication_year.trim(), 10)
    }
    if (ebook.acquisition_model.trim()) {
      input.acquisition_model = ebook.acquisition_model.trim() as AcquisitionModel
    }
    const scope = (ebook.access_scope || ACCESS_SCOPE_FOR_LEVEL[draft.access_level]) as AccessScope
    input.access_scope = scope
    input.access_level = ACCESS_LEVEL_FOR_SCOPE[scope] ?? draft.access_level
    input.vendor_url = ebook.vendor_url.trim()
    if (ebook.file_format.trim()) {
      input.file_format = ebook.file_format.trim() as EbookFileFormat
    }
    input.e_isbn = ebook.e_isbn.trim()
    input.doi = ebook.doi.trim()
    input.oclc_number = ebook.oclc_number.trim()
    input.edition_statement = ebook.edition_statement.trim()
    input.lcsh_headings = linesToHeadings(ebook.lcsh_headings)
    input.mesh_headings = linesToHeadings(ebook.mesh_headings)
    input.ddc_classification = ebook.ddc_classification.trim()
    input.lc_call_number = ebook.lc_call_number.trim()
    input.summary = ebook.summary.trim()
    input.table_of_contents = ebook.table_of_contents.trim()
    input.related_print_record = optionalInt(ebook.related_print_record)
    input.license_statement = ebook.license_statement.trim()
    input.creative_commons_uri = ebook.creative_commons_uri.trim()
    input.vendor_contract_id = ebook.vendor_contract_id.trim()
    input.concurrent_user_limit = optionalInt(ebook.concurrent_user_limit)
    input.loan_period_days = optionalInt(ebook.loan_period_days)
    input.drm_enabled = triState(ebook.drm_enabled)
    input.offline_download_allowed = triState(ebook.offline_download_allowed)
    input.printing_allowed = triState(ebook.printing_allowed)
    input.copy_quota = optionalInt(ebook.copy_quota)
    input.embargo_start_date = ebook.embargo_start_date.trim() || null
    input.subscription_expiry_date = ebook.subscription_expiry_date.trim() || null
    input.screen_reader_ready = triState(ebook.screen_reader_ready)
    input.has_alt_text = triState(ebook.has_alt_text)
    input.tagged_pdf = triState(ebook.tagged_pdf)
    input.wcag_level = ebook.wcag_level as WcagLevel
    input.cover_image_reference = ebook.cover_image_reference.trim()
  }
  if (draft.resource_type === "journal") {
    const journal = {
      issn: draft.journal_issn.trim(),
      e_issn: draft.journal_e_issn.trim(),
      publisher: draft.journal_publisher.trim(),
      frequency: draft.journal_frequency.trim(),
      website: draft.journal_website.trim(),
    }
    if (Object.values(journal).some(Boolean)) input.journal = journal
  }
  if (draft.resource_type === "article") {
    const journal = optionalNumber(draft.article_journal)
    const issue = optionalNumber(draft.article_issue)
    const article = {
      ...(journal !== undefined ? { journal } : {}),
      ...(issue !== undefined ? { issue } : {}),
      volume: draft.article_volume.trim(),
      issue_number: draft.article_issue_number.trim(),
      first_page: draft.article_first_page.trim(),
      last_page: draft.article_last_page.trim(),
      abstract: draft.article_abstract.trim(),
      keywords: draft.article_keywords
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean),
    }
    if (
      Object.entries(article).some(([key, value]) =>
        key === "keywords" ? (value as string[]).length > 0 : Boolean(value)
      )
    ) {
      input.article = article
    }
  }
  if (draft.resource_type === "report") {
    const supersedes = optionalNumber(draft.report_supersedes)
    const report = {
      series: draft.report_series.trim(),
      report_number: draft.report_number.trim(),
      issuing_body: draft.report_issuing_body.trim(),
      period: draft.report_period.trim(),
      version: draft.report_version.trim(),
      ...(supersedes !== undefined ? { supersedes } : {}),
    }
    if (Object.values(report).some(Boolean)) input.report = report
  }
  return input
}

function draftErrors(
  draft: Draft,
  options: { requireEbook: boolean; requireCreator: boolean; existingEbook: Resource | null }
): FieldErrors {
  const { requireEbook, requireCreator, existingEbook } = options
  const errors: FieldErrors = {}
  if (!draft.title.trim()) {
    errors.title = "Enter the title to save this resource."
  }
  if (!draft.resource_type) {
    errors.resource_type = "Choose a resource type."
  }
  if (draft.publication_date && !PARTIAL_DATE.test(draft.publication_date.trim())) {
    errors.publication_date = "Use YYYY, YYYY-MM or YYYY-MM-DD."
  }
  if (draft.description.trim().length > DESCRIPTION_MAX) {
    errors.description = `Keep the description to ${DESCRIPTION_MAX} characters.`
  }
  const cost = draft.acquisition_cost.trim()
  if (cost && !/^\d+(\.\d{1,2})?$/.test(cost)) {
    errors.acquisition_cost = "Enter a cost as a non-negative number, e.g. 1250.00."
  }
  if (draft.resource_type === "ebook") {
    const ebook = draft.ebook
    const rows = ebook.creators
    const named = rows.filter((row) => row.name.trim())
    if (
      rows.some(
        (row) => !row.name.trim() && (row.affiliation.trim() || row.authority_record.trim())
      )
    ) {
      errors.creators = "Enter a name for every creator."
    } else if (requireCreator && named.length === 0) {
      errors.creators = "Add at least one creator for an e-book."
    }
    if (!draft.language && (requireEbook || Boolean(existingEbook?.language))) {
      errors.language = "Choose the language of the e-book."
    }
    if (!ebook.carrier.trim()) {
      errors.carrier = "Choose a carrier."
    }
    if (!ebook.publisher.trim() && (requireEbook || Boolean(existingEbook?.publisher))) {
      errors.publisher = "Enter the publisher."
    }
    const yearText = ebook.publication_year.trim()
    if (yearText) {
      if (!/^\d{4}$/.test(yearText) || Number(yearText) < 1000) {
        errors.publication_year = "Enter a four-digit publication year."
      }
    } else if (requireEbook) {
      const derived = draft.publication_date.trim().slice(0, 4)
      if (!/^\d{4}$/.test(derived)) {
        errors.publication_year = "Enter the publication year."
      }
    } else if (existingEbook?.publication_year != null) {
      errors.publication_year = "Enter the publication year."
    }
    if (
      !ebook.acquisition_model.trim() &&
      (requireEbook || Boolean(existingEbook?.acquisition_model))
    ) {
      errors.acquisition_model = "Choose an acquisition model."
    }
    if (!ebook.file_format.trim() && (requireEbook || Boolean(existingEbook?.file_format))) {
      errors.file_format = "Choose the file format."
    }
    if (!ebook.access_scope) {
      errors.access_scope = "Choose an access scope."
    }
    for (const [field, label] of [
      ["related_print_record", "print record ID"],
      ["concurrent_user_limit", "concurrent user limit"],
      ["loan_period_days", "loan period"],
      ["copy_quota", "copy quota"],
    ] as const) {
      const value = ebook[field].trim()
      if (value && !/^\d+$/.test(value)) {
        errors[field] = `Enter a whole number for the ${label}.`
      }
    }
    for (const field of ["embargo_start_date", "subscription_expiry_date"] as const) {
      const value = ebook[field].trim()
      if (value && !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
        errors[field] = "Use YYYY-MM-DD."
      }
    }
  }
  return errors
}

function formatTimestamp(value: string | null): string {
  if (!value) return "Never"
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

const INDEX_STATUS_LABELS: Record<IndexStatus, string> = {
  not_indexed: "Not indexed",
  indexed: "Indexed",
  failed: "Indexing failed",
}

function indexStatusLabel(resource: Resource | null): string {
  if (!resource) return "Not indexed"
  return resource.index_status_label || INDEX_STATUS_LABELS[resource.index_status]
}

function dedupeOptions<T extends { value: string; label: string }>(
  options: T[],
  currentValue: string
): T[] {
  const byLabel = new Map<string, T>()
  const seenValues = new Set<string>()
  for (const option of options) {
    if (seenValues.has(option.value)) continue
    seenValues.add(option.value)
    const key = option.label.trim().toLowerCase()
    const existing = byLabel.get(key)
    if (!existing || option.value === currentValue) {
      byLabel.set(key, option)
    }
  }
  return Array.from(byLabel.values())
}

export function ResourceRegistry() {
  const [resources, setResources] = useState<Resource[] | null>(null)
  const [metadata, setMetadata] = useState<CatalogueMetadata>(DEFAULT_METADATA)
  const [draft, setDraft] = useState<Draft>(() => freshDraft())
  const [baseline, setBaseline] = useState(() => snapshot(freshDraft()))
  const [calendarLabelManual, setCalendarLabelManual] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editingIdentifier, setEditingIdentifier] = useState<string | null>(null)
  const [editingStatus, setEditingStatus] = useState<ResourceStatus>("draft")
  const [editingCreatedBy, setEditingCreatedBy] = useState<string | null>(null)
  const [editingUpdatedBy, setEditingUpdatedBy] = useState<string | null>(null)
  const [editingUpdatedAt, setEditingUpdatedAt] = useState<string | null>(null)
  const [editingIndexStatus, setEditingIndexStatus] = useState<IndexStatus>("not_indexed")
  const [editingIndexError, setEditingIndexError] = useState("")
  const [editingIndexedAt, setEditingIndexedAt] = useState<string | null>(null)
  const [retryingIndex, setRetryingIndex] = useState(false)
  // The saved record being edited: its cover and file change on their own, without Save.
  const [editingResource, setEditingResource] = useState<Resource | null>(null)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [publishing, setPublishing] = useState(false)
  const [workflowBusy, setWorkflowBusy] = useState<"submit" | "archive" | "restore" | null>(null)
  const [loadingResource, setLoadingResource] = useState<number | null>(null)
  const [showCategoryManager, setShowCategoryManager] = useState(false)
  const [success, setSuccess] = useState<{
    resource: Resource
    updated: boolean
    published?: boolean
    notice?: string
  } | null>(null)
  const [pendingLeave, setPendingLeave] = useState<{ run: () => void } | null>(null)

  const selectedType = draft.resource_type
    ? resourceTypeOption(metadata, draft.resource_type)
    : null
  const allowedFormats = selectedType?.allowed_formats ?? []
  const isEbook = draft.resource_type === "ebook"
  const existingEbook =
    editingResource && editingResource.resource_type === "ebook" ? editingResource : null
  const requireEbookFields =
    isEbook &&
    (editingId === null || (editingResource !== null && editingResource.resource_type !== "ebook"))
  const requireCreator =
    requireEbookFields ||
    Boolean(existingEbook && (existingEbook.creator || (existingEbook.creators?.length ?? 0) > 0))
  const dirty = snapshot(draft) !== baseline
  const dirtyRef = useRef(dirty)
  dirtyRef.current = dirty

  const load = useCallback(async () => {
    setError(null)
    try {
      const [items, options] = await Promise.all([
        fetchResources(),
        fetchCatalogueMetadata().catch(() => null),
      ])
      setResources(items)
      if (options) setMetadata(options)
    } catch (caught) {
      setError(errorMessage(caught, "Could not load catalogue resources."))
    }
  }, [])

  const refreshMetadata = useCallback(async () => {
    const options = await fetchCatalogueMetadata().catch(() => null)
    if (options) setMetadata(options)
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ""
    }
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [dirty])

  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }))
  }

  function setEbook<K extends keyof EbookDraft>(key: K, value: EbookDraft[K]) {
    setDraft((current) => {
      const nextEbook = { ...current.ebook, [key]: value }
      let nextCalendarLabel = current.original_calendar_label
      if (
        key === "publication_year" &&
        !calendarLabelManual &&
        !current.publication_date.trim() &&
        typeof value === "string"
      ) {
        nextCalendarLabel = gregorianToEthiopian(value) ?? ""
      }
      return {
        ...current,
        ebook: nextEbook,
        original_calendar_label: nextCalendarLabel,
      }
    })
  }

  function setAccessLevel(level: AccessLevel) {
    setDraft((current) => ({
      ...current,
      access_level: level,
      ebook:
        current.resource_type === "ebook"
          ? {
              ...current.ebook,
              access_scope: ACCESS_SCOPE_FOR_LEVEL[level] ?? current.ebook.access_scope,
            }
          : current.ebook,
    }))
  }

  function setAccessScope(scope: string) {
    setDraft((current) => ({
      ...current,
      access_level: ACCESS_LEVEL_FOR_SCOPE[scope as AccessScope] ?? current.access_level,
      ebook: { ...current.ebook, access_scope: scope },
    }))
  }

  function changeType(value: ResourceType | "") {
    const option = value ? resourceTypeOption(metadata, value) : null
    setDraft((current) => {
      const nextLevel = option?.default_access_level ?? current.access_level
      const ebook: EbookDraft = { ...current.ebook }
      const digitalOnline = Boolean(option?.is_digital && !option?.is_physical)
      const nextOwnership =
        digitalOnline &&
        current.resource_type !== value &&
        (!current.ownership || current.ownership === "library")
          ? "licensed_digital"
          : current.ownership
      if (value === "ebook") {
        ebook.access_scope = ACCESS_SCOPE_FOR_LEVEL[nextLevel] ?? ebook.access_scope
        if (ebook.creators.length === 0) {
          ebook.creators = [
            {
              name: current.creator.trim(),
              role: "author",
              affiliation: "",
              authority_record: "",
            },
          ]
        }
        if (!ebook.carrier) ebook.carrier = "online_resource"
        if (!ebook.file_format) ebook.file_format = "epub"
      }
      const firstName = ebook.creators.find((row) => row.name.trim())?.name.trim()
      const creator =
        value !== "ebook" && current.resource_type === "ebook" && !current.creator.trim()
          ? (firstName ?? current.creator)
          : current.creator
      return {
        ...current,
        creator,
        resource_type: value,
        ownership: nextOwnership,
        access_level: nextLevel,
        digital_format: option?.is_digital ? (option.allowed_formats[0] ?? "") : "",
        ebook,
      }
    })
  }

  const clearDraft = useCallback(() => {
    setEditingId(null)
    setEditingIdentifier(null)
    setEditingStatus("draft")
    setEditingCreatedBy(null)
    setEditingUpdatedBy(null)
    setEditingUpdatedAt(null)
    setEditingIndexStatus("not_indexed")
    setEditingIndexError("")
    setEditingIndexedAt(null)
    setEditingResource(null)
    const next = freshDraft()
    setDraft(next)
    setBaseline(snapshot(next))
    setCalendarLabelManual(false)
    setFieldErrors({})
    setError(null)
  }, [])

  useEffect(() => {
    const startNew = () => {
      if (dirtyRef.current) {
        setPendingLeave({ run: clearDraft })
        return
      }
      clearDraft()
      document.getElementById("resource-title")?.focus()
    }
    window.addEventListener("ilmdas:new-ebook", startNew)
    return () => window.removeEventListener("ilmdas:new-ebook", startNew)
  }, [clearDraft])

  function applyLoaded(resource: Resource) {
    const next = toDraft(resource)
    const autoEc = !next.original_calendar_label
      ? gregorianToEthiopian(next.publication_date)
      : null
    if (autoEc) {
      next.original_calendar_label = autoEc
    }
    setEditingId(resource.id)
    setEditingIdentifier(resource.identifier)
    setEditingStatus(resource.status)
    setEditingCreatedBy(resource.created_by_name)
    setEditingUpdatedBy(resource.updated_by_name)
    setEditingUpdatedAt(resource.updated_at)
    setEditingIndexStatus(resource.index_status)
    setEditingIndexError(resource.index_error)
    setEditingIndexedAt(resource.indexed_at)
    setEditingResource(resource)
    setDraft(next)
    setBaseline(snapshot(next))
    setCalendarLabelManual(
      Boolean(
        next.original_calendar_label &&
        next.original_calendar_label !== gregorianToEthiopian(next.publication_date)
      )
    )
    setFieldErrors({})
  }

  function requestLeave(action: () => void) {
    if (!dirty) {
      action()
      return
    }
    setPendingLeave({ run: action })
  }

  function keepEditing() {
    setPendingLeave(null)
  }

  function discardAndLeave() {
    const action = pendingLeave?.run
    setPendingLeave(null)
    clearDraft()
    action?.()
  }

  async function startEditNow(resource: Resource) {
    setLoadingResource(resource.id)
    setError(null)
    try {
      const full = await fetchResource(resource.id)
      applyLoaded(full)
      setSuccess(null)
    } catch (caught) {
      setError(errorMessage(caught, "Could not load this resource."))
    } finally {
      setLoadingResource(null)
    }
  }

  function requestEdit(resource: Resource) {
    requestLeave(() => {
      void startEditNow(resource)
    })
  }

  async function persist(leaveAfter: boolean): Promise<Resource | null> {
    setError(null)
    setFieldErrors({})
    setSuccess(null)

    const clientErrors = draftErrors(draft, {
      requireEbook: requireEbookFields,
      requireCreator,
      existingEbook,
    })
    setFieldErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) return null

    setSaving(true)
    try {
      const input = toInput(draft)
      const updated = editingId !== null
      const saved =
        editingId === null ? await createResource(input) : await updateResource(editingId, input)
      if (!updated && selectedType?.is_physical) {
        try {
          await createPhysicalItem({
            resource: saved.id,
            call_number: draft.physical_call_number.trim(),
            location_room: draft.physical_location_room.trim(),
            location_shelf: draft.physical_location_shelf.trim(),
            circulation_eligible: draft.physical_circulation_eligible,
          })
        } catch (caught) {
          setError(
            errorMessage(
              caught,
              "The resource was saved, but its physical copy could not be registered."
            )
          )
        }
      }
      setSuccess({ resource: saved, updated })
      if (leaveAfter) {
        clearDraft()
      } else {
        applyLoaded(saved)
      }
      await load()
      return saved
    } catch (caught) {
      setFieldErrors(errorFields(caught))
      setError(errorMessage(caught, "The resource could not be saved."))
      return null
    } finally {
      setSaving(false)
    }
  }

  async function saveAndLeave() {
    const action = pendingLeave?.run
    setPendingLeave(null)
    const saved = await persist(true)
    if (saved) action?.()
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await persist(false)
  }

  async function onStatusAction(action: "submit" | "archive" | "restore") {
    if (editingId === null) return
    setWorkflowBusy(action)
    setError(null)
    try {
      let targetId = editingId
      if (dirty) {
        const saved = await persist(false)
        if (!saved) return
        targetId = saved.id
      }
      const updated =
        action === "submit"
          ? await submitReviewResource(targetId)
          : action === "archive"
            ? await archiveResource(targetId)
            : await restoreResource(targetId)
      applyLoaded(updated)
      setSuccess({
        resource: updated,
        updated: true,
        notice:
          action === "submit"
            ? "Submitted for review."
            : action === "archive"
              ? "Archived and removed from public search."
              : "Restored to draft.",
      })
      await load()
    } catch (caught) {
      setError(
        errorMessage(
          caught,
          action === "submit"
            ? "The resource could not be submitted for review."
            : action === "archive"
              ? "The resource could not be archived."
              : "The resource could not be restored."
        )
      )
    } finally {
      setWorkflowBusy(null)
    }
  }

  async function onPublish() {
    if (editingId === null) return
    setPublishing(true)
    setError(null)
    try {
      let targetId = editingId
      if (dirty) {
        const saved = await persist(false)
        if (!saved) return
        targetId = saved.id
      }
      const published = await publishResource(targetId)
      applyLoaded(published)
      setSuccess({ resource: published, updated: true, published: true })
      await load()
    } catch (caught) {
      setError(errorMessage(caught, "The resource could not be published."))
    } finally {
      setPublishing(false)
    }
  }

  async function onRetryIndex() {
    if (editingId === null) return
    setRetryingIndex(true)
    setError(null)
    try {
      const updated = await retryResourceIndex(editingId)
      applyLoaded(updated)
      if (updated.index_status === "indexed") {
        setSuccess({ resource: updated, updated: true })
      }
    } catch (caught) {
      setError(errorMessage(caught, "The search index could not be updated."))
      return
    } finally {
      setRetryingIndex(false)
    }

    try {
      await load()
    } catch (caught) {
      setError(
        errorMessage(
          caught,
          "The resource list could not be refreshed. Reload the page to see the latest state."
        )
      )
    }
  }

  const busy = saving || publishing || retryingIndex || workflowBusy !== null
  const statusLabel =
    editingId === null
      ? "Draft (not saved)"
      : (RESOURCE_STATUS_LABELS[editingStatus] ?? editingStatus)
  const formName = editingId === null ? "New resource" : "Edit resource"
  const currentStep =
    editingId === null ? "New resource" : `Edit ${draft.title.trim() || "resource"}`
  const errorId = (field: string) => `catalogue-${field}-error`
  const inputClass = (field: string) =>
    fieldErrors[field] ? "catalogue-input catalogue-input-error" : "catalogue-input"

  return (
    <div className="catalogue-workspace">
      <header className="catalogue-topbar">
        <nav className="catalogue-breadcrumbs" aria-label="Breadcrumb">
          <span>Catalogue</span>
          <span aria-hidden="true">/</span>
          <span>Resources</span>
          <span aria-hidden="true">/</span>
          <span className="current">{currentStep}</span>
        </nav>
        <div className="catalogue-top-actions">
          <button
            type="button"
            className="catalogue-btn catalogue-btn-outline"
            onClick={() => requestLeave(clearDraft)}
            disabled={busy}
          >
            Cancel
          </button>
          <button
            type="submit"
            form="catalogue-resource-form"
            className="catalogue-btn catalogue-btn-primary"
            disabled={busy}
            aria-busy={saving}
          >
            {saving ? "Saving…" : "Save resource"}
          </button>
        </div>
      </header>

      <div className="catalogue-form-header">
        <h1>{editingId === null ? "New catalogue resource" : "Edit catalogue resource"}</h1>
        <p>
          Fields marked <span className="catalogue-asterisk">*</span> are required. Your changes
          save as a draft until you publish.
        </p>
        <p data-testid="form-record-status">
          Record status:{" "}
          <span
            className={`catalogue-status catalogue-status-${
              editingId === null ? "draft" : editingStatus
            }`}
          >
            {statusLabel}
          </span>
        </p>
      </div>

      {success ? (
        <div className="catalogue-alert catalogue-alert-success" role="status">
          {success.published
            ? "Catalogue record published."
            : success.notice
              ? success.notice
              : success.updated
                ? "Catalogue record updated."
                : "Catalogue record created."}{" "}
          Identifier <strong>{success.resource.identifier}</strong>.
        </div>
      ) : null}

      {error ? (
        <div className="catalogue-alert catalogue-alert-error" role="alert">
          {error}
        </div>
      ) : null}

      {editingId !== null && editingIndexStatus === "failed" ? (
        <div className="catalogue-alert catalogue-alert-warning" role="alert">
          <div>
            <strong>Saved, but search indexing failed.</strong> The catalogue record is safe in the
            database and remains the authority. {editingIndexError ? editingIndexError : null}
          </div>
          <button
            type="button"
            className="catalogue-btn catalogue-btn-small catalogue-btn-outline"
            onClick={() => void onRetryIndex()}
            disabled={busy}
          >
            {retryingIndex ? "Retrying…" : "Retry indexing"}
          </button>
        </div>
      ) : null}

      <div className="catalogue-form-grid">
        <div className="catalogue-form-main">
          <form
            id="catalogue-resource-form"
            className="catalogue-form"
            onSubmit={onSubmit}
            aria-label={formName}
            noValidate
          >
            <section className="catalogue-card" aria-labelledby="basic-details-heading">
              <h2 id="basic-details-heading">Basic details</h2>

              <label className="catalogue-field" htmlFor="resource-title">
                <span className="catalogue-label">
                  Title <span className="catalogue-asterisk">*</span>
                </span>
                <input
                  id="resource-title"
                  className={inputClass("title")}
                  type="text"
                  value={draft.title}
                  onChange={(event) => set("title", event.target.value)}
                  placeholder="The full title as it appears on the item"
                  disabled={busy}
                  aria-invalid={fieldErrors.title ? true : undefined}
                  aria-describedby={fieldErrors.title ? errorId("title") : undefined}
                />
                <span className="catalogue-help">Use the full title, including subtitles.</span>
                {fieldErrors.title ? (
                  <span id={errorId("title")} className="catalogue-error" role="alert">
                    ⚠ {fieldErrors.title}
                  </span>
                ) : null}
              </label>

              <div className="catalogue-form-row">
                {!isEbook ? (
                  <label className="catalogue-field" htmlFor="resource-creator">
                    <span className="catalogue-label">Creator</span>
                    <input
                      id="resource-creator"
                      className={inputClass("creator")}
                      type="text"
                      value={draft.creator}
                      onChange={(event) => set("creator", event.target.value)}
                      placeholder="Author, editor or organisation"
                      disabled={busy}
                      aria-invalid={fieldErrors.creator ? true : undefined}
                      aria-describedby={fieldErrors.creator ? errorId("creator") : undefined}
                    />
                    <span className="catalogue-help">Use Surname, First name where possible.</span>
                    {fieldErrors.creator ? (
                      <span id={errorId("creator")} className="catalogue-error" role="alert">
                        ⚠ {fieldErrors.creator}
                      </span>
                    ) : null}
                  </label>
                ) : null}

                <label className="catalogue-field" htmlFor="resource-type">
                  <span className="catalogue-label">
                    Resource type <span className="catalogue-asterisk">*</span>
                  </span>
                  <select
                    id="resource-type"
                    className={inputClass("resource_type")}
                    value={draft.resource_type}
                    onChange={(event) => changeType(event.target.value as ResourceType | "")}
                    disabled={busy}
                    aria-invalid={fieldErrors.resource_type ? true : undefined}
                    aria-describedby={
                      fieldErrors.resource_type ? errorId("resource_type") : undefined
                    }
                  >
                    <option value="">Select a type</option>
                    {dedupeOptions(
                      metadata.resource_type_options ?? metadata.resource_types,
                      draft.resource_type
                    ).map((option) => {
                      const configured = resourceTypeOption(metadata, option.value)
                      const retired =
                        configured?.active === false && draft.resource_type !== option.value
                      return (
                        <option key={option.value} value={option.value} disabled={retired}>
                          {option.label}
                          {configured?.is_physical && configured?.is_digital
                            ? " (physical & digital)"
                            : configured?.is_physical
                              ? " (physical)"
                              : configured?.is_digital
                                ? " (digital)"
                                : ""}
                          {retired ? " — retired" : ""}
                        </option>
                      )
                    })}
                  </select>
                  {fieldErrors.resource_type ? (
                    <span id={errorId("resource_type")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.resource_type}
                    </span>
                  ) : null}
                </label>
              </div>

              <div className="catalogue-form-row">
                <label className="catalogue-field" htmlFor="resource-publication-date">
                  <span className="catalogue-label">Publication date (GC)</span>
                  <input
                    id="resource-publication-date"
                    className={inputClass("publication_date")}
                    type="text"
                    value={draft.publication_date}
                    onChange={(event) => {
                      const value = event.target.value
                      setDraft((current) => {
                        const prevDerivedYear = /^\d{4}/.test(current.publication_date.trim())
                          ? current.publication_date.trim().slice(0, 4)
                          : ""
                        const nextDerivedYear = /^\d{4}/.test(value.trim())
                          ? value.trim().slice(0, 4)
                          : ""
                        const shouldSyncYear =
                          !current.ebook.publication_year.trim() ||
                          current.ebook.publication_year.trim() === prevDerivedYear
                        return {
                          ...current,
                          publication_date: value,
                          original_calendar_label: calendarLabelManual
                            ? current.original_calendar_label
                            : (gregorianToEthiopian(value) ?? ""),
                          ebook: shouldSyncYear
                            ? { ...current.ebook, publication_year: nextDerivedYear }
                            : current.ebook,
                        }
                      })
                      setFieldErrors((current) => {
                        const next = { ...current }
                        delete next.publication_date
                        return next
                      })
                    }}
                    placeholder="YYYY, YYYY-MM or YYYY-MM-DD"
                    disabled={busy}
                    aria-invalid={fieldErrors.publication_date ? true : undefined}
                    aria-describedby={
                      fieldErrors.publication_date ? errorId("publication_date") : undefined
                    }
                  />
                  <span className="catalogue-help">
                    Enter Gregorian date; Ethiopian calendar (EC) is filled automatically.
                  </span>
                  {fieldErrors.publication_date ? (
                    <span id={errorId("publication_date")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.publication_date}
                    </span>
                  ) : null}
                </label>

                <label className="catalogue-field" htmlFor="resource-calendar-label">
                  <span className="catalogue-label">Original calendar label (EC)</span>
                  <input
                    id="resource-calendar-label"
                    className={inputClass("original_calendar_label")}
                    type="text"
                    value={draft.original_calendar_label}
                    onChange={(event) => {
                      const value = event.target.value
                      setCalendarLabelManual(value.trim() !== "")
                      set("original_calendar_label", value)
                    }}
                    placeholder="e.g. 2012-04-24 EC"
                    disabled={busy}
                  />
                  <span className="catalogue-help">
                    Automatically converted from GC to EC; edit if the printed label differs.
                  </span>
                </label>
              </div>

              <div className="catalogue-form-row">
                <label className="catalogue-field" htmlFor="resource-language">
                  <span className="catalogue-label">Language</span>
                  <select
                    id="resource-language"
                    className={inputClass("language")}
                    value={draft.language}
                    onChange={(event) => set("language", event.target.value)}
                    disabled={busy}
                    aria-invalid={fieldErrors.language ? true : undefined}
                    aria-describedby={fieldErrors.language ? errorId("language") : undefined}
                  >
                    <option value="">Select a language</option>
                    {dedupeOptions(metadata.languages, draft.language).map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                  {isEbook ? (
                    <span className="catalogue-help">
                      Use the ISO 639-2 code for e-books: eng, amh or orm.
                    </span>
                  ) : null}
                  {fieldErrors.language ? (
                    <span id={errorId("language")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.language}
                    </span>
                  ) : null}
                </label>
              </div>

              <label className="catalogue-field" htmlFor="resource-description">
                <span className="catalogue-label">Description (short landing-page blurb)</span>
                <textarea
                  id="resource-description"
                  className={inputClass("description")}
                  rows={5}
                  value={draft.description}
                  onChange={(event) => set("description", event.target.value)}
                  placeholder="A few sentences for readers: what the item is about"
                  disabled={busy}
                  aria-invalid={fieldErrors.description ? true : undefined}
                  aria-describedby={`resource-description-help${
                    fieldErrors.description ? ` ${errorId("description")}` : ""
                  }`}
                />
                <span id="resource-description-help" className="catalogue-help">
                  Short public blurb shown on the record page. The longer abstract indexed for
                  search belongs in Summary (for e-books). {draft.description.trim().length}/
                  {DESCRIPTION_MAX} characters.
                </span>
                {fieldErrors.description ? (
                  <span id={errorId("description")} className="catalogue-error" role="alert">
                    ⚠ {fieldErrors.description}
                  </span>
                ) : null}
              </label>
            </section>

            <section className="catalogue-card" aria-labelledby="publication-details-heading">
              <h2 id="publication-details-heading">Publication, series and audience</h2>
              <p className="catalogue-help">
                Optional bibliographic details. Approved values are shown on the public record.
              </p>
              <div className="catalogue-form-row">
                <label className="catalogue-field" htmlFor="resource-place-of-publication">
                  <span className="catalogue-label">Place of publication</span>
                  <input
                    id="resource-place-of-publication"
                    className="catalogue-input"
                    type="text"
                    value={draft.place_of_publication}
                    onChange={(event) => set("place_of_publication", event.target.value)}
                    placeholder="e.g. Finfinne"
                    disabled={busy}
                  />
                </label>
                <label className="catalogue-field" htmlFor="resource-series-name">
                  <span className="catalogue-label">Series name</span>
                  <input
                    id="resource-series-name"
                    className="catalogue-input"
                    type="text"
                    value={draft.series_name}
                    onChange={(event) => set("series_name", event.target.value)}
                    placeholder="e.g. Oromia Studies"
                    disabled={busy}
                  />
                </label>
              </div>
              <div className="catalogue-form-row">
                <label className="catalogue-field" htmlFor="resource-series-volume">
                  <span className="catalogue-label">Series volume</span>
                  <input
                    id="resource-series-volume"
                    className="catalogue-input"
                    type="text"
                    value={draft.series_volume}
                    onChange={(event) => set("series_volume", event.target.value)}
                    placeholder="e.g. 3"
                    disabled={busy}
                  />
                </label>
                <label className="catalogue-field" htmlFor="resource-target-audience">
                  <span className="catalogue-label">Target audience</span>
                  <input
                    id="resource-target-audience"
                    className="catalogue-input"
                    type="text"
                    value={draft.target_audience}
                    onChange={(event) => set("target_audience", event.target.value)}
                    placeholder="e.g. Undergraduate students"
                    disabled={busy}
                  />
                </label>
              </div>
              <div className="catalogue-form-row">
                <label className="catalogue-field" htmlFor="resource-reading-level">
                  <span className="catalogue-label">Reading level</span>
                  <input
                    id="resource-reading-level"
                    className="catalogue-input"
                    type="text"
                    value={draft.reading_level}
                    onChange={(event) => set("reading_level", event.target.value)}
                    placeholder="e.g. Introductory or Grade 12"
                    disabled={busy}
                  />
                </label>
                <label className="catalogue-field" htmlFor="resource-tags">
                  <span className="catalogue-label">Free-text tags</span>
                  <textarea
                    id="resource-tags"
                    className="catalogue-input"
                    rows={3}
                    value={draft.tags}
                    onChange={(event) => set("tags", event.target.value)}
                    placeholder="One tag per line or comma separated"
                    disabled={busy}
                  />
                  <span className="catalogue-help">
                    Discovery keywords entered as plain text. These are separate from controlled
                    LCSH and MeSH headings.
                  </span>
                </label>
              </div>
            </section>

            <section className="catalogue-card" aria-labelledby="internal-control-heading">
              <h2 id="internal-control-heading">Internal acquisition and collection</h2>
              <p className="catalogue-help">
                Staff-only control and budget information. Never shown in the public catalogue.
              </p>
              <div className="catalogue-form-row">
                <label className="catalogue-field" htmlFor="resource-accession-number">
                  <span className="catalogue-label">Internal accession number</span>
                  <input
                    id="resource-accession-number"
                    className="catalogue-input"
                    type="text"
                    value={draft.accession_number}
                    onChange={(event) => set("accession_number", event.target.value)}
                    placeholder="e.g. ACC-2024-0187"
                    disabled={busy}
                  />
                </label>
                <label className="catalogue-field" htmlFor="resource-collection">
                  <span className="catalogue-label">Collection / department</span>
                  <input
                    id="resource-collection"
                    className="catalogue-input"
                    type="text"
                    value={draft.collection}
                    onChange={(event) => set("collection", event.target.value)}
                    placeholder="e.g. Oromia Studies collection"
                    disabled={busy}
                  />
                </label>
              </div>
              <div className="catalogue-form-row">
                <label className="catalogue-field" htmlFor="resource-acquisition-source">
                  <span className="catalogue-label">Acquisition source</span>
                  <input
                    id="resource-acquisition-source"
                    className="catalogue-input"
                    type="text"
                    value={draft.acquisition_source}
                    onChange={(event) => set("acquisition_source", event.target.value)}
                    placeholder="Vendor, donor or exchange partner"
                    disabled={busy}
                  />
                </label>
                <label className="catalogue-field" htmlFor="resource-acquisition-cost">
                  <span className="catalogue-label">Acquisition cost</span>
                  <input
                    id="resource-acquisition-cost"
                    className={inputClass("acquisition_cost")}
                    type="text"
                    inputMode="decimal"
                    value={draft.acquisition_cost}
                    onChange={(event) => set("acquisition_cost", event.target.value)}
                    placeholder="e.g. 1250.00"
                    disabled={busy}
                    aria-invalid={fieldErrors.acquisition_cost ? true : undefined}
                    aria-describedby={
                      fieldErrors.acquisition_cost
                        ? errorId("acquisition_cost")
                        : "resource-acquisition-cost-help"
                    }
                  />
                  <span id="resource-acquisition-cost-help" className="catalogue-help">
                    Amount paid in the library&apos;s reporting currency, for budget reporting.
                  </span>
                  {fieldErrors.acquisition_cost ? (
                    <span id={errorId("acquisition_cost")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.acquisition_cost}
                    </span>
                  ) : null}
                </label>
              </div>
            </section>

            {isEbook ? (
              <EbookMetadataFields
                ebook={draft.ebook}
                metadata={metadata}
                errors={fieldErrors}
                busy={busy}
                editingResource={editingResource}
                requireCreator={requireCreator}
                onChange={(key, value) => setEbook(key, value)}
                onCreatorsChange={(creators: EbookCreatorDraft[]) => setEbook("creators", creators)}
              />
            ) : null}

            {selectedType && (selectedType.is_physical || selectedType.is_digital) ? (
              <section className="catalogue-card" aria-labelledby="capabilities-heading">
                <h2 id="capabilities-heading">{selectedType.label} format and copies</h2>
                {selectedType.is_physical ? (
                  <div data-testid="physical-fields">
                    <h3 className="resource-files-title">Physical copy</h3>
                    <p className="catalogue-help">
                      {editingId === null
                        ? "A physical copy is registered when you save this record."
                        : "Physical copies are managed in Circulation."}
                    </p>
                    <div className="catalogue-form-row">
                      <label className="catalogue-field" htmlFor="resource-call-number">
                        <span className="catalogue-label">Call number</span>
                        <input
                          id="resource-call-number"
                          className="catalogue-input"
                          type="text"
                          value={draft.physical_call_number}
                          onChange={(event) => set("physical_call_number", event.target.value)}
                          placeholder="e.g. 001.2 A"
                          disabled={busy || editingId !== null}
                        />
                      </label>
                      <label className="catalogue-field" htmlFor="resource-location-room">
                        <span className="catalogue-label">Location room</span>
                        <input
                          id="resource-location-room"
                          className="catalogue-input"
                          type="text"
                          value={draft.physical_location_room}
                          onChange={(event) => set("physical_location_room", event.target.value)}
                          placeholder="e.g. Main library"
                          disabled={busy || editingId !== null}
                        />
                      </label>
                    </div>
                    <div className="catalogue-form-row">
                      <label className="catalogue-field" htmlFor="resource-location-shelf">
                        <span className="catalogue-label">Location shelf</span>
                        <input
                          id="resource-location-shelf"
                          className="catalogue-input"
                          type="text"
                          value={draft.physical_location_shelf}
                          onChange={(event) => set("physical_location_shelf", event.target.value)}
                          placeholder="e.g. Shelf 4"
                          disabled={busy || editingId !== null}
                        />
                      </label>
                      <label
                        className="catalogue-field catalogue-checkbox-field"
                        htmlFor="resource-circulation-eligible"
                      >
                        <span className="catalogue-label">Circulation eligible</span>
                        <input
                          id="resource-circulation-eligible"
                          type="checkbox"
                          checked={draft.physical_circulation_eligible}
                          onChange={(event) =>
                            set("physical_circulation_eligible", event.target.checked)
                          }
                          disabled={busy || editingId !== null}
                        />
                        <span className="catalogue-help">
                          Allow members to borrow this physical copy.
                        </span>
                      </label>
                    </div>
                  </div>
                ) : null}
                {selectedType.is_digital ? (
                  <div data-testid="digital-fields">
                    <h3 className="resource-files-title">Digital file settings</h3>
                    <div className="catalogue-form-row">
                      <label className="catalogue-field" htmlFor="resource-digital-format">
                        <span className="catalogue-label">Default file format</span>
                        <select
                          id="resource-digital-format"
                          className="catalogue-input"
                          value={draft.digital_format}
                          onChange={(event) => set("digital_format", event.target.value)}
                          disabled={busy}
                        >
                          <option value="">Choose on upload</option>
                          {allowedFormats.map((format) => (
                            <option key={format} value={format}>
                              {FORMAT_LABELS[format] ?? format.toUpperCase()}
                            </option>
                          ))}
                        </select>
                        <span className="catalogue-help">
                          Allowed formats come from the configured resource type.
                        </span>
                      </label>
                      <label
                        className="catalogue-field catalogue-checkbox-field"
                        htmlFor="resource-watermark-required"
                      >
                        <span className="catalogue-label">Watermark required</span>
                        <input
                          id="resource-watermark-required"
                          type="checkbox"
                          checked={draft.digital_watermark_required}
                          onChange={(event) =>
                            set("digital_watermark_required", event.target.checked)
                          }
                          disabled={busy}
                        />
                        <span className="catalogue-help">
                          Delivered files carry an on-screen watermark. Stored on each uploaded
                          digital object and enforced when the file is delivered.
                        </span>
                      </label>
                    </div>
                  </div>
                ) : null}
              </section>
            ) : null}

            {selectedType?.value === "journal" ? (
              <section className="catalogue-card" aria-labelledby="journal-heading">
                <h2 id="journal-heading">Journal details</h2>
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor="journal-issn">
                    <span className="catalogue-label">ISSN</span>
                    <input
                      id="journal-issn"
                      className="catalogue-input"
                      value={draft.journal_issn}
                      onChange={(event) => set("journal_issn", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor="journal-e-issn">
                    <span className="catalogue-label">e-ISSN</span>
                    <input
                      id="journal-e-issn"
                      className="catalogue-input"
                      value={draft.journal_e_issn}
                      onChange={(event) => set("journal_e_issn", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                </div>
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor="journal-publisher">
                    <span className="catalogue-label">Publisher</span>
                    <input
                      id="journal-publisher"
                      className="catalogue-input"
                      value={draft.journal_publisher}
                      onChange={(event) => set("journal_publisher", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor="journal-frequency">
                    <span className="catalogue-label">Frequency</span>
                    <input
                      id="journal-frequency"
                      className="catalogue-input"
                      value={draft.journal_frequency}
                      onChange={(event) => set("journal_frequency", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                </div>
                <label className="catalogue-field" htmlFor="journal-website">
                  <span className="catalogue-label">Website</span>
                  <input
                    id="journal-website"
                    className="catalogue-input"
                    type="url"
                    value={draft.journal_website}
                    onChange={(event) => set("journal_website", event.target.value)}
                    disabled={busy}
                  />
                </label>
              </section>
            ) : null}

            {selectedType?.value === "article" ? (
              <section className="catalogue-card" aria-labelledby="article-heading">
                <h2 id="article-heading">Article details</h2>
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor="article-journal">
                    <span className="catalogue-label">Journal ID</span>
                    <input
                      id="article-journal"
                      className="catalogue-input"
                      inputMode="numeric"
                      value={draft.article_journal}
                      onChange={(event) => set("article_journal", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor="article-issue">
                    <span className="catalogue-label">Issue ID</span>
                    <input
                      id="article-issue"
                      className="catalogue-input"
                      inputMode="numeric"
                      value={draft.article_issue}
                      onChange={(event) => set("article_issue", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                </div>
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor="article-volume">
                    <span className="catalogue-label">Volume</span>
                    <input
                      id="article-volume"
                      className="catalogue-input"
                      value={draft.article_volume}
                      onChange={(event) => set("article_volume", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor="article-issue-number">
                    <span className="catalogue-label">Issue number</span>
                    <input
                      id="article-issue-number"
                      className="catalogue-input"
                      value={draft.article_issue_number}
                      onChange={(event) => set("article_issue_number", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                </div>
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor="article-first-page">
                    <span className="catalogue-label">First page</span>
                    <input
                      id="article-first-page"
                      className="catalogue-input"
                      value={draft.article_first_page}
                      onChange={(event) => set("article_first_page", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor="article-last-page">
                    <span className="catalogue-label">Last page</span>
                    <input
                      id="article-last-page"
                      className="catalogue-input"
                      value={draft.article_last_page}
                      onChange={(event) => set("article_last_page", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                </div>
                <label className="catalogue-field" htmlFor="article-abstract">
                  <span className="catalogue-label">Abstract</span>
                  <textarea
                    id="article-abstract"
                    className="catalogue-input"
                    rows={3}
                    value={draft.article_abstract}
                    onChange={(event) => set("article_abstract", event.target.value)}
                    disabled={busy}
                  />
                </label>
                <label className="catalogue-field" htmlFor="article-keywords">
                  <span className="catalogue-label">Keywords</span>
                  <input
                    id="article-keywords"
                    className="catalogue-input"
                    value={draft.article_keywords}
                    onChange={(event) => set("article_keywords", event.target.value)}
                    placeholder="Comma separated"
                    disabled={busy}
                  />
                </label>
              </section>
            ) : null}

            {selectedType?.value === "report" ? (
              <section className="catalogue-card" aria-labelledby="report-heading">
                <h2 id="report-heading">Report details</h2>
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor="report-series">
                    <span className="catalogue-label">Series</span>
                    <input
                      id="report-series"
                      className="catalogue-input"
                      value={draft.report_series}
                      onChange={(event) => set("report_series", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor="report-number">
                    <span className="catalogue-label">Report number</span>
                    <input
                      id="report-number"
                      className="catalogue-input"
                      value={draft.report_number}
                      onChange={(event) => set("report_number", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                </div>
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor="report-issuing-body">
                    <span className="catalogue-label">Issuing body</span>
                    <input
                      id="report-issuing-body"
                      className="catalogue-input"
                      value={draft.report_issuing_body}
                      onChange={(event) => set("report_issuing_body", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor="report-period">
                    <span className="catalogue-label">Period</span>
                    <input
                      id="report-period"
                      className="catalogue-input"
                      value={draft.report_period}
                      onChange={(event) => set("report_period", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                </div>
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor="report-version">
                    <span className="catalogue-label">Version</span>
                    <input
                      id="report-version"
                      className="catalogue-input"
                      value={draft.report_version}
                      onChange={(event) => set("report_version", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor="report-supersedes">
                    <span className="catalogue-label">Supersedes report ID</span>
                    <input
                      id="report-supersedes"
                      className="catalogue-input"
                      inputMode="numeric"
                      value={draft.report_supersedes}
                      onChange={(event) => set("report_supersedes", event.target.value)}
                      disabled={busy}
                    />
                  </label>
                </div>
              </section>
            ) : null}

            <section className="catalogue-card" aria-labelledby="ownership-heading">
              <h2 id="ownership-heading">Ownership and access</h2>

              <div className="catalogue-form-row">
                <label className="catalogue-field" htmlFor="resource-ownership">
                  <span className="catalogue-label">Ownership</span>
                  <select
                    id="resource-ownership"
                    className={inputClass("ownership")}
                    value={draft.ownership}
                    onChange={(event) => set("ownership", event.target.value)}
                    disabled={busy}
                    aria-invalid={fieldErrors.ownership ? true : undefined}
                    aria-describedby={fieldErrors.ownership ? errorId("ownership") : undefined}
                  >
                    <option value="">Select ownership</option>
                    {metadata.ownerships.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                  {fieldErrors.ownership ? (
                    <span id={errorId("ownership")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.ownership}
                    </span>
                  ) : null}
                  <span className="catalogue-help">
                    Licensed digital is the usual default for licensed or vendor-hosted e-books and
                    online resources; Library owned is for items the library owns outright.
                  </span>
                </label>

                <div className="catalogue-field">
                  <div className="category-label-row">
                    <label className="catalogue-label" htmlFor="resource-category">
                      Category
                    </label>
                    <button
                      type="button"
                      className={`category-config-btn${showCategoryManager ? " is-open" : ""}`}
                      onClick={() => setShowCategoryManager((open) => !open)}
                    >
                      <Icon
                        name={showCategoryManager ? "close" : "sliders"}
                        className="resource-files-icon"
                        width={14}
                        height={14}
                      />
                      {showCategoryManager ? "Hide category settings" : "Configure categories"}
                    </button>
                  </div>
                  <select
                    id="resource-category"
                    className={inputClass("category")}
                    value={draft.category}
                    onChange={(event) => set("category", event.target.value)}
                    disabled={busy}
                    aria-invalid={fieldErrors.category ? true : undefined}
                    aria-describedby={fieldErrors.category ? errorId("category") : undefined}
                  >
                    <option value="">Select a category</option>
                    {dedupeOptions(
                      metadata.category_options ?? metadata.categories,
                      draft.category
                    ).map((option) => {
                      const retired =
                        "active" in option &&
                        option.active === false &&
                        draft.category !== option.value
                      return (
                        <option key={option.value} value={option.value} disabled={retired}>
                          {option.label}
                          {retired ? " — retired" : ""}
                        </option>
                      )
                    })}
                  </select>
                  {fieldErrors.category ? (
                    <span id={errorId("category")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.category}
                    </span>
                  ) : null}
                </div>
              </div>

              <div className="catalogue-field">
                <span id="resource-access-label" className="catalogue-label">
                  Access level
                </span>
                <div
                  className="catalogue-toggles"
                  role="group"
                  aria-labelledby="resource-access-label"
                >
                  {metadata.access_levels.map((option) => (
                    <button
                      key={option.value}
                      type="button"
                      className={`catalogue-toggle ${
                        draft.access_level === option.value ? "active" : ""
                      }`}
                      aria-pressed={draft.access_level === option.value}
                      onClick={() => setAccessLevel(option.value as AccessLevel)}
                      disabled={busy}
                    >
                      {option.label}
                    </button>
                  ))}
                </div>
                {fieldErrors.access_level ? (
                  <span id={errorId("access_level")} className="catalogue-error" role="alert">
                    ⚠ {fieldErrors.access_level}
                  </span>
                ) : null}
                <span className="catalogue-help">
                  Access level is the catalogue tier: whether the record appears publicly and which
                  reader group may open it. Public resources appear in search for everyone; Staff
                  only is visible to e-book staff.
                </span>
              </div>

              {isEbook ? (
                <label className="catalogue-field" htmlFor="resource-access-scope">
                  <span className="catalogue-label">
                    Access scope <span className="catalogue-asterisk">*</span>
                  </span>
                  <select
                    id="resource-access-scope"
                    className={inputClass("access_scope")}
                    value={draft.ebook.access_scope}
                    onChange={(event) => setAccessScope(event.target.value)}
                    disabled={busy}
                    aria-invalid={fieldErrors.access_scope ? true : undefined}
                    aria-describedby={
                      fieldErrors.access_scope ? errorId("access_scope") : undefined
                    }
                  >
                    <option value="">Select an access scope</option>
                    {(metadata.access_scopes ?? []).map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                  <span className="catalogue-help">
                    Access scope is the e-book licence/permission setting controlling who may read
                    the digital copy (for example public, registered members or on-campus only). It
                    maps to the Access level above, and the two stay in sync when either changes.
                  </span>
                  {fieldErrors.access_scope ? (
                    <span id={errorId("access_scope")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.access_scope}
                    </span>
                  ) : null}
                </label>
              ) : null}
            </section>
          </form>

          {showCategoryManager ? (
            <CategoryManager
              onChanged={refreshMetadata}
              onClose={() => setShowCategoryManager(false)}
            />
          ) : null}
        </div>

        <aside className="catalogue-form-sidebar" aria-label="Resource details">
          <section className="catalogue-info-card catalogue-info-green">
            <h2>Resource identifier</h2>
            <p className="catalogue-identifier">{editingIdentifier ?? "Assigned on save"}</p>
            <p>
              The system gives each resource a permanent identifier. It never changes, even when the
              record is edited.
            </p>
          </section>

          <section className="catalogue-info-card">
            <h2>Status</h2>
            <dl className="catalogue-status-list">
              <div>
                <dt>State</dt>
                <dd>{statusLabel}</dd>
              </div>
              <div>
                <dt>Created by</dt>
                <dd>{editingCreatedBy ?? (editingId === null ? "You" : "Unknown")}</dd>
              </div>
              <div>
                <dt>Last changed by</dt>
                <dd>{editingUpdatedBy ?? editingCreatedBy ?? "—"}</dd>
              </div>
              <div>
                <dt>Last saved</dt>
                <dd>{formatTimestamp(editingUpdatedAt)}</dd>
              </div>
              <div>
                <dt>Search index</dt>
                <dd>
                  <span className={`catalogue-index catalogue-index-${editingIndexStatus}`}>
                    {editingId === null ? "Not indexed" : INDEX_STATUS_LABELS[editingIndexStatus]}
                  </span>
                  {editingIndexStatus === "indexed" ? (
                    <span className="catalogue-index-time">
                      {formatTimestamp(editingIndexedAt)}
                    </span>
                  ) : null}
                </dd>
              </div>
            </dl>
            {editingId !== null &&
            (editingStatus === "draft" || editingStatus === "pending_review") ? (
              <button
                type="button"
                className="catalogue-btn catalogue-btn-primary catalogue-publish-btn"
                onClick={() => void onPublish()}
                disabled={busy}
              >
                {publishing ? "Publishing…" : "Publish record"}
              </button>
            ) : null}
            {editingId !== null && editingStatus === "draft" ? (
              <button
                type="button"
                className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
                onClick={() => void onStatusAction("submit")}
                disabled={busy}
              >
                {workflowBusy === "submit" ? "Submitting…" : "Submit for review"}
              </button>
            ) : null}
            {editingId !== null && editingStatus !== "archived" ? (
              <button
                type="button"
                className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
                onClick={() => void onStatusAction("archive")}
                disabled={busy}
              >
                {workflowBusy === "archive" ? "Archiving…" : "Archive record"}
              </button>
            ) : null}
            {editingId !== null && editingStatus === "archived" ? (
              <button
                type="button"
                className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
                onClick={() => void onStatusAction("restore")}
                disabled={busy}
              >
                {workflowBusy === "restore" ? "Restoring…" : "Restore to draft"}
              </button>
            ) : null}
          </section>

          <ResourceFiles
            resource={editingResource}
            allowedFormats={allowedFormats}
            showDigital={selectedType?.is_digital ?? true}
            defaultFormat={draft.digital_format}
            watermarkRequired={draft.digital_watermark_required}
            onChange={(updated) => {
              setEditingResource(updated)
              setEditingUpdatedBy(updated.updated_by_name)
              setEditingUpdatedAt(updated.updated_at)
              void load()
            }}
          />

          <section className="catalogue-info-card">
            <h2>Before you save</h2>
            <p>
              Check the title and type are correct. You can edit the other details later, and the
              identifier will stay the same.
            </p>
          </section>
        </aside>
      </div>

      <section
        className="catalogue-card catalogue-list-card"
        aria-labelledby="catalogue-list-heading"
      >
        <div className="catalogue-list-header">
          <div>
            <h2 id="catalogue-list-heading">Catalogue resources</h2>
            <p>Draft, pending review, published and archived e-book records.</p>
          </div>
          <button
            type="button"
            className="catalogue-btn catalogue-btn-outline"
            onClick={() => requestLeave(clearDraft)}
            disabled={busy || (editingId === null && !dirty)}
          >
            New resource
          </button>
        </div>

        {resources === null ? <p>Loading...</p> : null}
        {resources && resources.length === 0 ? <p>No catalogue resources yet.</p> : null}
        {resources && resources.length > 0 ? (
          <div className="catalogue-table-wrap">
            <table className="catalogue-table">
              <thead>
                <tr>
                  <th scope="col">Identifier</th>
                  <th scope="col">Title</th>
                  <th scope="col">Creator</th>
                  <th scope="col">Type</th>
                  <th scope="col">Published</th>
                  <th scope="col">Status</th>
                  <th scope="col">Search index</th>
                  <th scope="col">Access</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {resources.map((resource) => (
                  <tr key={resource.id}>
                    <td>
                      <code>{resource.identifier}</code>
                    </td>
                    <td>{resource.title}</td>
                    <td>{resource.creator || "—"}</td>
                    <td>{resource.resource_type_label || resource.resource_type}</td>
                    <td>{resource.publication_date || "—"}</td>
                    <td>
                      <span className={`catalogue-status catalogue-status-${resource.status}`}>
                        {resource.status_label ||
                          RESOURCE_STATUS_LABELS[resource.status] ||
                          resource.status}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`catalogue-index catalogue-index-${resource.index_status}`}
                        title={resource.index_error || undefined}
                      >
                        {indexStatusLabel(resource)}
                      </span>
                    </td>
                    <td>{resource.access_level_label || resource.access_level}</td>
                    <td>
                      <button
                        type="button"
                        className="catalogue-btn catalogue-btn-small catalogue-btn-outline"
                        onClick={() => requestEdit(resource)}
                        disabled={loadingResource === resource.id || busy}
                      >
                        {loadingResource === resource.id ? "Loading…" : "Edit"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>

      {pendingLeave ? (
        <div className="catalogue-modal-overlay">
          <div
            className="catalogue-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="unsaved-title"
          >
            <div className="catalogue-modal-icon" aria-hidden="true">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
                <line x1="12" y1="9" x2="12" y2="13" />
                <line x1="12" y1="17" x2="12.01" y2="17" />
              </svg>
            </div>
            <h2 id="unsaved-title">You have unsaved changes</h2>
            <p>
              If you leave now, the edits to this resource will be lost.{" "}
              {editingIdentifier ? (
                <>
                  The identifier <strong>{editingIdentifier}</strong> stays the same either way.
                </>
              ) : (
                "The identifier will be assigned when you save."
              )}
            </p>
            <div className="catalogue-modal-actions">
              <button
                type="button"
                className="catalogue-btn catalogue-btn-outline"
                onClick={keepEditing}
              >
                Keep editing
              </button>
              <button
                type="button"
                className="catalogue-btn catalogue-btn-danger"
                onClick={discardAndLeave}
              >
                Discard changes
              </button>
              <button
                type="button"
                className="catalogue-btn catalogue-btn-primary"
                onClick={() => void saveAndLeave()}
                disabled={saving}
              >
                {saving ? "Saving…" : "Save and leave"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )
}
