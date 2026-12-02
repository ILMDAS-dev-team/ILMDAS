"use client"

import { FormEvent, useCallback, useEffect, useState } from "react"
import { errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import {
  ACCESS_LEVELS,
  ACCESS_LEVEL_LABELS,
  createResource,
  fetchResource,
  fetchResources,
  RESOURCE_TYPES,
  RESOURCE_TYPE_LABELS,
  updateResource,
  type AccessLevel,
  type Resource,
  type ResourceInput,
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
}

const EMPTY_DRAFT: Draft = {
  title: "",
  creator: "",
  resource_type: "",
  publication_date: "",
  language: "",
  ownership: "",
  category: "",
  access_level: "public",
}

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
  }
}

function toInput(draft: Draft): ResourceInput {
  return {
    title: draft.title.trim(),
    creator: draft.creator.trim(),
    resource_type: draft.resource_type as ResourceType,
    publication_date: draft.publication_date || null,
    language: draft.language.trim(),
    ownership: draft.ownership.trim(),
    category: draft.category.trim(),
    access_level: draft.access_level,
  }
}

function draftErrors(draft: Draft): FieldErrors {
  const errors: FieldErrors = {}
  if (!draft.title.trim()) errors.title = "Enter a title."
  if (!draft.resource_type) errors.resource_type = "Choose a resource type."
  return errors
}

export function ResourceRegistry() {
  const [resources, setResources] = useState<Resource[] | null>(null)
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT)
  const [baseline, setBaseline] = useState(snapshot(EMPTY_DRAFT))
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editingIdentifier, setEditingIdentifier] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [loadingResource, setLoadingResource] = useState<number | null>(null)
  const [success, setSuccess] = useState<{ resource: Resource; updated: boolean } | null>(null)

  const dirty = snapshot(draft) !== baseline

  function confirmDiscard(): boolean {
    if (!dirty) return true
    return window.confirm("You have unsaved changes. Leave without saving them?")
  }

  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ""
    }
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [dirty])

  const load = useCallback(async () => {
    setError(null)
    try {
      setResources(await fetchResources())
    } catch (caught) {
      setError(errorMessage(caught, "Could not load catalogue resources."))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }))
  }

  function clearDraft() {
    setEditingId(null)
    setEditingIdentifier(null)
    setDraft(EMPTY_DRAFT)
    setBaseline(snapshot(EMPTY_DRAFT))
    setFieldErrors({})
    setError(null)
  }

  function reset() {
    if (!confirmDiscard()) return
    clearDraft()
  }

  async function startEdit(resource: Resource) {
    if (!confirmDiscard()) return
    setLoadingResource(resource.id)
    setError(null)
    try {
      const full = await fetchResource(resource.id)
      const next = toDraft(full)
      setEditingId(full.id)
      setEditingIdentifier(full.identifier)
      setDraft(next)
      setBaseline(snapshot(next))
      setFieldErrors({})
      setSuccess(null)
    } catch (caught) {
      setError(errorMessage(caught, "Could not load this resource."))
    } finally {
      setLoadingResource(null)
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setFieldErrors({})
    setSuccess(null)

    const clientErrors = draftErrors(draft)
    setFieldErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) return

    setSaving(true)
    try {
      const input = toInput(draft)
      const updated = editingId !== null
      const saved =
        editingId === null ? await createResource(input) : await updateResource(editingId, input)
      setSuccess({ resource: saved, updated })
      clearDraft()
      await load()
    } catch (caught) {
      setFieldErrors(errorFields(caught))
      setError(errorMessage(caught, "The resource could not be saved."))
    } finally {
      setSaving(false)
    }
  }

  function text(
    key: "title" | "creator" | "language" | "ownership" | "category",
    label: string,
    type = "text"
  ) {
    return (
      <label>
        {label}
        <input
          type={type}
          value={draft[key]}
          onChange={(event) => set(key, event.target.value)}
          disabled={saving}
          aria-invalid={fieldErrors[key] ? true : undefined}
        />
        {fieldErrors[key] ? <span role="alert">{fieldErrors[key]}</span> : null}
      </label>
    )
  }

  return (
    <section aria-labelledby="resources-heading">
      <h2 id="resources-heading">Catalogue resources</h2>
      <p>Catalogue fields are provisional for now; e-book records are the current focus.</p>

      {success ? (
        <p role="status">
          {success.updated ? "Catalogue record updated." : "Catalogue record created."} Identifier{" "}
          {success.resource.identifier}.
        </p>
      ) : null}

      {error ? <p role="alert">{error}</p> : null}
      {resources === null && !error ? <p>Loading...</p> : null}
      {resources && resources.length === 0 && !error ? <p>No catalogue resources yet.</p> : null}
      {resources && resources.length > 0 ? (
        <table>
          <thead>
            <tr>
              <th scope="col">Identifier</th>
              <th scope="col">Title</th>
              <th scope="col">Creator</th>
              <th scope="col">Type</th>
              <th scope="col">Published</th>
              <th scope="col">Language</th>
              <th scope="col">Ownership</th>
              <th scope="col">Category</th>
              <th scope="col">Access</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {resources.map((resource) => (
              <tr key={resource.id}>
                <td>{resource.identifier}</td>
                <td>{resource.title}</td>
                <td>{resource.creator || "—"}</td>
                <td>{resource.resource_type_label || resource.resource_type}</td>
                <td>{resource.publication_date || "—"}</td>
                <td>{resource.language || "—"}</td>
                <td>{resource.ownership || "—"}</td>
                <td>{resource.category || "—"}</td>
                <td>{resource.access_level_label || resource.access_level}</td>
                <td>
                  <button
                    type="button"
                    onClick={() => void startEdit(resource)}
                    disabled={loadingResource === resource.id || saving}
                  >
                    Edit
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <form
        onSubmit={onSubmit}
        aria-label={editingId === null ? "New resource" : "Edit resource"}
        noValidate
      >
        <h3>{editingId === null ? "Create a resource" : `Edit ${draft.title || "resource"}`}</h3>
        {editingIdentifier ? (
          <p>
            Identifier <strong>{editingIdentifier}</strong> (cannot be changed)
          </p>
        ) : null}

        {text("title", "Title")}
        <label>
          Resource type
          <select
            value={draft.resource_type}
            onChange={(event) => set("resource_type", event.target.value as ResourceType | "")}
            disabled={saving}
            aria-invalid={fieldErrors.resource_type ? true : undefined}
          >
            <option value="">Choose…</option>
            {RESOURCE_TYPES.map((value) => (
              <option key={value} value={value}>
                {RESOURCE_TYPE_LABELS[value]}
              </option>
            ))}
          </select>
          {fieldErrors.resource_type ? <span role="alert">{fieldErrors.resource_type}</span> : null}
        </label>

        {text("creator", "Creator")}

        <label>
          Publication date
          <input
            type="date"
            value={draft.publication_date}
            onChange={(event) => set("publication_date", event.target.value)}
            disabled={saving}
            aria-invalid={fieldErrors.publication_date ? true : undefined}
          />
          {fieldErrors.publication_date ? (
            <span role="alert">{fieldErrors.publication_date}</span>
          ) : null}
        </label>

        {text("language", "Language")}
        {text("ownership", "Ownership")}
        {text("category", "Category")}

        <label>
          Access level
          <select
            value={draft.access_level}
            onChange={(event) => set("access_level", event.target.value as AccessLevel)}
            disabled={saving}
            aria-invalid={fieldErrors.access_level ? true : undefined}
          >
            {ACCESS_LEVELS.map((value) => (
              <option key={value} value={value}>
                {ACCESS_LEVEL_LABELS[value]}
              </option>
            ))}
          </select>
          {fieldErrors.access_level ? <span role="alert">{fieldErrors.access_level}</span> : null}
        </label>

        <button type="submit" disabled={saving} aria-busy={saving}>
          {saving ? "Saving…" : editingId === null ? "Create resource" : "Save resource"}
        </button>
        {editingId !== null ? (
          <button type="button" onClick={reset} disabled={saving}>
            Cancel
          </button>
        ) : null}
      </form>
    </section>
  )
}
