"use client"

import { FormEvent, useCallback, useEffect, useState } from "react"
import { Icon } from "@/components/Icon"
import { errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import {
  createManagedCategory,
  fetchManagedCategories,
  updateManagedCategory,
  type ManagedCategory,
} from "@/lib/catalogue"

type CategoryDraft = {
  code: string
  name: string
  ddc_reference: string
  parent: string
  sort_order: string
  active: boolean
}

const EMPTY_DRAFT: CategoryDraft = {
  code: "",
  name: "",
  ddc_reference: "",
  parent: "",
  sort_order: "0",
  active: true,
}

function slugifyCode(name: string): string {
  return name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 60)
}

function uniqueCategoryCode(name: string, existing: Set<string>): string {
  const base = slugifyCode(name) || "category"
  if (!existing.has(base)) return base
  let suffix = 2
  while (existing.has(`${base}_${suffix}`)) {
    suffix += 1
  }
  return `${base}_${suffix}`
}

/**
 * Staff panel for configuring catalogue categories/subjects via
 * `/api/v1/catalogue/manage/categories/`.
 */
export function CategoryManager({
  onChanged,
  onClose,
}: {
  onChanged: () => Promise<void> | void
  onClose: () => void
}) {
  const [categories, setCategories] = useState<ManagedCategory[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [draft, setDraft] = useState<CategoryDraft>(EMPTY_DRAFT)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setCategories(await fetchManagedCategories())
    } catch (caught) {
      setError(errorMessage(caught, "Could not load categories."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  function startNew() {
    setEditingId(null)
    setDraft(EMPTY_DRAFT)
    setFieldErrors({})
    setError(null)
  }

  function startEdit(item: ManagedCategory) {
    setEditingId(item.id)
    setDraft({
      code: item.code,
      name: item.name,
      ddc_reference: item.ddc_reference ?? "",
      parent: item.parent !== null ? String(item.parent) : "",
      sort_order: String(item.sort_order ?? 0),
      active: item.active,
    })
    setFieldErrors({})
    setError(null)
    setStatus(null)
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setStatus(null)

    const existingCodes = new Set(categories.map((item) => item.code.toLowerCase()))
    const errors: FieldErrors = {}
    const name = draft.name.trim()
    const code =
      editingId === null ? uniqueCategoryCode(name, existingCodes) : draft.code.trim().toLowerCase()
    if (!name) errors.name = "Enter a category name."
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) return

    const sortOrder = Number.parseInt(draft.sort_order.trim() || "0", 10)
    const payload = {
      name,
      ddc_reference: draft.ddc_reference.trim(),
      parent: draft.parent ? Number(draft.parent) : null,
      sort_order: Number.isFinite(sortOrder) ? sortOrder : 0,
      active: draft.active,
    }

    setSaving(true)
    try {
      if (editingId === null) {
        await createManagedCategory({ code, ...payload })
        setStatus(`Category "${name}" added.`)
      } else {
        await updateManagedCategory(editingId, payload)
        setStatus(`Category "${name}" updated.`)
      }
      startNew()
      await load()
      await onChanged()
    } catch (caught) {
      setFieldErrors(errorFields(caught))
      setError(errorMessage(caught, "The category could not be saved."))
    } finally {
      setSaving(false)
    }
  }

  async function toggleActive(item: ManagedCategory) {
    setSaving(true)
    setError(null)
    setStatus(null)
    try {
      await updateManagedCategory(item.id, { active: !item.active })
      setStatus(`Category "${item.name}" ${item.active ? "retired" : "activated"}.`)
      await load()
      await onChanged()
    } catch (caught) {
      setError(errorMessage(caught, "Could not update category status."))
    } finally {
      setSaving(false)
    }
  }

  const parentChoices = categories.filter((item) => item.id !== editingId)

  return (
    <section
      className="catalogue-info-card category-manager"
      aria-labelledby="category-manager-heading"
    >
      <div className="category-manager-header">
        <div className="category-manager-title-wrap">
          <span className="category-manager-badge" aria-hidden="true">
            <Icon name="tag" width={18} height={18} />
          </span>
          <div>
            <h2 id="category-manager-heading">Configure categories</h2>
            <p className="catalogue-help">
              Add, rename, reorder or retire catalogue categories. Active categories appear in the
              Category dropdown.
            </p>
          </div>
        </div>
        <button
          type="button"
          className="catalogue-btn catalogue-btn-outline catalogue-btn-small resource-files-btn"
          onClick={onClose}
        >
          <Icon name="close" className="resource-files-icon" width={14} height={14} />
          Close
        </button>
      </div>

      {error ? (
        <p className="catalogue-error" role="alert">
          {error}
        </p>
      ) : null}
      {status ? (
        <p className="resource-files-message" role="status">
          {status}
        </p>
      ) : null}

      <form className="category-manager-form" onSubmit={onSubmit} noValidate>
        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="category-mgr-name">
            <span className="catalogue-label">
              Category name <span className="catalogue-asterisk">*</span>
            </span>
            <input
              id="category-mgr-name"
              className="catalogue-input"
              type="text"
              value={draft.name}
              onChange={(event) => {
                const name = event.target.value
                const existingCodes = new Set(categories.map((item) => item.code.toLowerCase()))
                setDraft((current) => ({
                  ...current,
                  name,
                  code:
                    editingId === null
                      ? name.trim()
                        ? uniqueCategoryCode(name, existingCodes)
                        : ""
                      : current.code,
                }))
              }}
              placeholder="e.g. Oromo Literature"
              disabled={saving}
            />
            {fieldErrors.name ? (
              <span className="catalogue-error" role="alert">
                ⚠ {fieldErrors.name}
              </span>
            ) : null}
          </label>

          <label className="catalogue-field" htmlFor="category-mgr-code">
            <span className="catalogue-label">System code</span>
            <input
              id="category-mgr-code"
              className="catalogue-input category-code-input"
              type="text"
              value={draft.code}
              placeholder="Assigned automatically from name"
              readOnly
              disabled={saving}
            />
            <span className="catalogue-help">
              Generated automatically as a unique identifier; cannot be changed after creation.
            </span>
            {fieldErrors.code ? (
              <span className="catalogue-error" role="alert">
                ⚠ {fieldErrors.code}
              </span>
            ) : null}
          </label>
        </div>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="category-mgr-ddc">
            <span className="catalogue-label">DDC reference (optional)</span>
            <input
              id="category-mgr-ddc"
              className="catalogue-input"
              type="text"
              value={draft.ddc_reference}
              onChange={(event) =>
                setDraft((current) => ({ ...current, ddc_reference: event.target.value }))
              }
              placeholder="e.g. 893.5 or 963"
              disabled={saving}
            />
            <span className="catalogue-help">
              Dewey Decimal Classification number (e.g. 900 History, 893.5 Cushitic/Oromo
              literature).
            </span>
          </label>

          <label className="catalogue-field" htmlFor="category-mgr-parent">
            <span className="catalogue-label">Parent category</span>
            <select
              id="category-mgr-parent"
              className="catalogue-input"
              value={draft.parent}
              onChange={(event) =>
                setDraft((current) => ({ ...current, parent: event.target.value }))
              }
              disabled={saving}
            >
              <option value="">None (top-level)</option>
              {parentChoices.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="category-manager-row">
          <label className="catalogue-field" htmlFor="category-mgr-sort">
            <span className="catalogue-label">Sort order</span>
            <input
              id="category-mgr-sort"
              className="catalogue-input"
              type="number"
              value={draft.sort_order}
              onChange={(event) =>
                setDraft((current) => ({ ...current, sort_order: event.target.value }))
              }
              disabled={saving}
            />
          </label>

          <label className="category-manager-active">
            <input
              type="checkbox"
              checked={draft.active}
              onChange={(event) =>
                setDraft((current) => ({ ...current, active: event.target.checked }))
              }
              disabled={saving}
            />
            <span>Active (visible in Category dropdown)</span>
          </label>
        </div>

        <div className="resource-files-actions">
          <button
            type="submit"
            className="catalogue-btn catalogue-btn-primary catalogue-btn-small"
            disabled={saving}
          >
            {saving ? "Saving…" : editingId === null ? "Add category" : "Update category"}
          </button>
          {editingId !== null ? (
            <button
              type="button"
              className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
              onClick={startNew}
              disabled={saving}
            >
              Cancel edit
            </button>
          ) : null}
        </div>
      </form>

      {loading ? (
        <p className="catalogue-help">Loading categories…</p>
      ) : categories.length === 0 ? (
        <p className="catalogue-help">No configured categories yet.</p>
      ) : (
        <ul className="category-manager-list" aria-label="Configured categories">
          {categories.map((item) => (
            <li
              key={item.id}
              className={`category-manager-item${item.active ? " is-active" : " is-retired"}`}
            >
              <div className="category-manager-item-info">
                <strong>{item.name}</strong>
                <code className="category-code-pill">{item.code}</code>
                {item.ddc_reference ? (
                  <span className="category-ddc-pill">DDC {item.ddc_reference}</span>
                ) : null}
                <span
                  className={`resource-files-status ${
                    item.active ? "resource-files-status-complete" : "resource-files-status-failed"
                  }`}
                >
                  {item.active ? "Active" : "Retired"}
                </span>
              </div>
              <div className="resource-files-actions">
                <button
                  type="button"
                  className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
                  onClick={() => startEdit(item)}
                  disabled={saving}
                >
                  Edit
                </button>
                <button
                  type="button"
                  className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
                  onClick={() => void toggleActive(item)}
                  disabled={saving}
                >
                  {item.active ? "Retire" : "Activate"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
