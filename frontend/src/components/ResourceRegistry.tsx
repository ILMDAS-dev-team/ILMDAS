"use client"

import { FormEvent, useCallback, useEffect, useRef, useState } from "react"
import { ResourceFiles } from "@/components/ResourceFiles"
import { errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import {
  createResource,
  DEFAULT_METADATA,
  fetchCatalogueMetadata,
  fetchResource,
  fetchResources,
  publishResource,
  retryResourceIndex,
  updateResource,
  type AccessLevel,
  type CatalogueMetadata,
  type IndexStatus,
  type Resource,
  type ResourceInput,
  type ResourceStatus,
  type ResourceType,
} from "@/lib/catalogue"

type Draft = {
  title: string
  creator: string
  resource_type: ResourceType | ""
  publication_date: string
  language: string
  ownership: string
  category: string
  access_level: AccessLevel
  description: string
}

const DESCRIPTION_MAX = 2000

const EMPTY_DRAFT: Draft = {
  title: "",
  creator: "",
  resource_type: "",
  publication_date: "",
  language: "",
  ownership: "library",
  category: "other",
  access_level: "public",
  description: "",
}

const PARTIAL_DATE = /^\d{4}(-\d{2}(-\d{2})?)?$/

function snapshot(draft: Draft): string {
  return JSON.stringify(draft)
}

function toDraft(resource: Resource): Draft {
  return {
    title: resource.title,
    creator: resource.creator,
    resource_type: resource.resource_type,
    publication_date: resource.publication_date ?? "",
    language: resource.language,
    ownership: resource.ownership,
    category: resource.category,
    access_level: resource.access_level,
    description: resource.description ?? "",
  }
}

function toInput(draft: Draft): ResourceInput {
  return {
    title: draft.title.trim(),
    creator: draft.creator.trim(),
    resource_type: draft.resource_type as ResourceType,
    publication_date: draft.publication_date.trim(),
    language: draft.language,
    ownership: draft.ownership,
    category: draft.category,
    access_level: draft.access_level,
    description: draft.description.trim(),
  }
}

function draftErrors(draft: Draft): FieldErrors {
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

export function ResourceRegistry() {
  const [resources, setResources] = useState<Resource[] | null>(null)
  const [metadata, setMetadata] = useState<CatalogueMetadata>(DEFAULT_METADATA)
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT)
  const [baseline, setBaseline] = useState(snapshot(EMPTY_DRAFT))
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
  const [loadingResource, setLoadingResource] = useState<number | null>(null)
  const [success, setSuccess] = useState<{
    resource: Resource
    updated: boolean
    published?: boolean
  } | null>(null)
  const [pendingLeave, setPendingLeave] = useState<{ run: () => void } | null>(null)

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
    setDraft(EMPTY_DRAFT)
    setBaseline(snapshot(EMPTY_DRAFT))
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

    const clientErrors = draftErrors(draft)
    setFieldErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) return null

    setSaving(true)
    try {
      const input = toInput(draft)
      const updated = editingId !== null
      const saved =
        editingId === null ? await createResource(input) : await updateResource(editingId, input)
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

  const busy = saving || publishing || retryingIndex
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
          <span>E-books</span>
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
        <h1>{editingId === null ? "New e-book resource" : "Edit e-book resource"}</h1>
        <p>
          Fields marked <span className="catalogue-asterisk">*</span> are required. Your changes
          save as a draft until you publish.
        </p>
      </div>

      {success ? (
        <div className="catalogue-alert catalogue-alert-success" role="status">
          {success.published
            ? "Catalogue record published."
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

                <label className="catalogue-field" htmlFor="resource-type">
                  <span className="catalogue-label">
                    Resource type <span className="catalogue-asterisk">*</span>
                  </span>
                  <select
                    id="resource-type"
                    className={inputClass("resource_type")}
                    value={draft.resource_type}
                    onChange={(event) =>
                      set("resource_type", event.target.value as ResourceType | "")
                    }
                    disabled={busy}
                    aria-invalid={fieldErrors.resource_type ? true : undefined}
                    aria-describedby={
                      fieldErrors.resource_type ? errorId("resource_type") : undefined
                    }
                  >
                    <option value="">Select a type</option>
                    {metadata.resource_types.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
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
                  <span className="catalogue-label">Publication date</span>
                  <input
                    id="resource-publication-date"
                    className={inputClass("publication_date")}
                    type="text"
                    value={draft.publication_date}
                    onChange={(event) => set("publication_date", event.target.value)}
                    placeholder="YYYY, YYYY-MM or leave blank if unknown"
                    disabled={busy}
                    aria-invalid={fieldErrors.publication_date ? true : undefined}
                    aria-describedby={
                      fieldErrors.publication_date ? errorId("publication_date") : undefined
                    }
                  />
                  <span className="catalogue-help">Only enter what you know.</span>
                  {fieldErrors.publication_date ? (
                    <span id={errorId("publication_date")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.publication_date}
                    </span>
                  ) : null}
                </label>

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
                    {metadata.languages.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                  {fieldErrors.language ? (
                    <span id={errorId("language")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.language}
                    </span>
                  ) : null}
                </label>
              </div>

              <label className="catalogue-field" htmlFor="resource-description">
                <span className="catalogue-label">Description</span>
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
                  Shown on the public record page. {draft.description.trim().length}/
                  {DESCRIPTION_MAX} characters.
                </span>
                {fieldErrors.description ? (
                  <span id={errorId("description")} className="catalogue-error" role="alert">
                    ⚠ {fieldErrors.description}
                  </span>
                ) : null}
              </label>
            </section>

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
                </label>

                <label className="catalogue-field" htmlFor="resource-category">
                  <span className="catalogue-label">Category</span>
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
                    {metadata.categories.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                  {fieldErrors.category ? (
                    <span id={errorId("category")} className="catalogue-error" role="alert">
                      ⚠ {fieldErrors.category}
                    </span>
                  ) : null}
                </label>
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
                      onClick={() => set("access_level", option.value as AccessLevel)}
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
                  Public resources appear in search for everyone. Staff only is visible to e-book
                  staff.
                </span>
              </div>
            </section>
          </form>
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
                <dd>
                  {editingId === null
                    ? "Draft, not saved"
                    : editingStatus === "published"
                      ? "Published"
                      : "Draft"}
                </dd>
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
            {editingId !== null && editingStatus === "draft" ? (
              <button
                type="button"
                className="catalogue-btn catalogue-btn-primary catalogue-publish-btn"
                onClick={() => void onPublish()}
                disabled={busy}
              >
                {publishing ? "Publishing…" : "Publish record"}
              </button>
            ) : null}
          </section>

          <ResourceFiles
            resource={editingResource}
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
            <p>Published and draft e-book records.</p>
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
                        {resource.status_label || resource.status}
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
