"use client"

/**
 * Member categories and statuses (ILMDAS-33, FR-MEM-003, FR-MEM-007).
 *
 * System administrators add, edit and retire the values here. Values are retired,
 * never deleted. A category has no fee: prices stay on the membership plans. The
 * system statuses (active, suspended, inactive) can be renamed but not retired.
 *
 * The page is styled with a scoped CSS module so it matches the staff workspace
 * design without touching the shared components or the global stylesheet.
 */

import Link from "next/link"
import { FormEvent, useCallback, useEffect, useId, useState } from "react"
import { RequireRole } from "@/components/RequireRole"
import { RichTextEditor } from "@/components/RichTextEditor"
import { cleanRichText } from "@/lib/richText"
import { errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import {
  createCategory,
  createStatus,
  fetchCategories,
  fetchStatuses,
  updateCategory,
  updateStatus,
  type MemberCategory,
  type MemberStatusValue,
} from "@/lib/referenceData"
import { ROLE_SYSTEM_ADMINISTRATOR } from "@/lib/roles"
import styles from "./reference-data.module.css"

type Value = MemberCategory | MemberStatusValue

type Draft = {
  code: string
  name: string
  description: string
  sort_order: string
  counts_as_active: boolean
}

const EMPTY_DRAFT: Draft = {
  code: "",
  name: "",
  description: "",
  sort_order: "0",
  counts_as_active: false,
}

const CODE_PATTERN = /^[A-Za-z0-9_-]+$/
const CODE_HELP = "Letters, numbers, - and _ It can't change once saved."

type ManagerProps<T extends Value> = {
  id: string
  title: string
  noun: string
  intro: string
  withCountsAsActive?: boolean
  load: () => Promise<T[]>
  create: (input: Record<string, unknown>) => Promise<T>
  update: (id: number, input: Record<string, unknown>) => Promise<T>
}

function isSystem(value: Value): boolean {
  return "is_system" in value && value.is_system
}

function countsAsActive(value: Value): boolean {
  return "counts_as_active" in value && value.counts_as_active
}

// ---- Icons (kept local to this page; no shared icon component is changed) ----

function PencilIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6">
      <path d="M4 16h3.2L16 7.2 12.8 4 4 12.8V16z" strokeLinejoin="round" />
      <path d="M11.5 5.3 14.7 8.5" />
    </svg>
  )
}

function TrashIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6">
      <path d="M4.5 6h11M8 6V4h4v2M6.5 6l.7 10h5.6l.7-10" strokeLinecap="round" />
      <path d="M8.7 9v4M11.3 9v4" strokeLinecap="round" />
    </svg>
  )
}

function RestoreIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6">
      <path d="M4.5 10a5.5 5.5 0 1 0 1.7-4" strokeLinecap="round" />
      <path d="M4 4.5v4h4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function validateDraft<T extends Value>(
  draft: Draft,
  values: T[],
  editingId: number | null
): FieldErrors {
  const errors: FieldErrors = {}
  const code = draft.code.trim()
  if (editingId === null) {
    if (!code) {
      errors.code = "Enter a code."
    } else if (!CODE_PATTERN.test(code)) {
      errors.code = "Use letters, numbers, - and _ only."
    } else if (values.some((value) => value.code.toLowerCase() === code.toLowerCase())) {
      errors.code = "This code is already used."
    }
  }

  const name = draft.name.trim()
  if (!name) {
    errors.name = "Enter a name."
  } else if (
    values.some(
      (value) => value.id !== editingId && value.name.toLowerCase() === name.toLowerCase()
    )
  ) {
    errors.name = "This name is already used."
  }

  const order = draft.sort_order.trim()
  if (!order || !Number.isInteger(Number(order)) || Number(order) < 0) {
    errors.sort_order = "Enter a whole number, 0 or more."
  }

  return errors
}

function ConfirmActionDialog({
  title,
  name,
  description,
  confirmLabel,
  busyLabel,
  busy,
  error,
  onCancel,
  onConfirm,
}: {
  title: string
  name: string
  description: string
  confirmLabel: string
  busyLabel: string
  busy: boolean
  error: string | null
  onCancel: () => void
  onConfirm: () => void
}) {
  const titleId = useId()

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onCancel()
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [onCancel])

  return (
    <div className={styles.modalOverlay} onClick={onCancel}>
      <div
        className={styles.modal}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(event) => event.stopPropagation()}
      >
        <h2 id={titleId}>{title}</h2>
        <p>
          {description} <strong>{name}</strong>?
        </p>
        {error ? (
          <p role="alert" className={styles.error}>
            {error}
          </p>
        ) : null}
        <div className={styles.modalActions}>
          <button
            type="button"
            className={styles.secondaryButton}
            onClick={onCancel}
            disabled={busy}
          >
            Cancel
          </button>
          <button
            type="button"
            className={styles.dangerButton}
            onClick={onConfirm}
            disabled={busy}
            aria-busy={busy}
          >
            {busy ? busyLabel : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}

function ValueManager<T extends Value>({
  id,
  title,
  noun,
  intro,
  withCountsAsActive = false,
  load,
  create,
  update,
}: ManagerProps<T>) {
  const [values, setValues] = useState<T[] | null>(null)
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [confirming, setConfirming] = useState<T | null>(null)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [retiring, setRetiring] = useState(false)
  const [retireError, setRetireError] = useState<string | null>(null)

  const editingSystem =
    editingId !== null &&
    (values?.some((value) => value.id === editingId && isSystem(value)) ?? false)
  const editing = editingId !== null
  const deleteVerb = noun === "status" ? "Delete" : "Retire"

  const reload = useCallback(async () => {
    try {
      setValues(await load())
    } catch (caught) {
      setError(errorMessage(caught, `Could not load ${title.toLowerCase()}.`))
    }
  }, [load, title])

  useEffect(() => {
    void reload()
  }, [reload])

  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }))
  }

  function startEdit(value: T) {
    setEditingId(value.id)
    setDraft({
      code: value.code,
      name: value.name,
      description: value.description,
      sort_order: String(value.sort_order),
      counts_as_active: countsAsActive(value),
    })
    setFieldErrors({})
    setError(null)
  }

  function reset() {
    setEditingId(null)
    setDraft(EMPTY_DRAFT)
    setFieldErrors({})
  }

  async function onSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setFieldErrors({})

    const clientErrors = validateDraft(draft, values ?? [], editingId)
    if (Object.keys(clientErrors).length > 0) {
      setFieldErrors(clientErrors)
      return
    }

    setSaving(true)
    const input: Record<string, unknown> = {
      name: draft.name.trim(),
      description: cleanRichText(draft.description),
      sort_order: Number(draft.sort_order),
    }
    if (withCountsAsActive && !editingSystem) {
      input.counts_as_active = draft.counts_as_active
    }
    try {
      if (editingId === null) {
        await create({ ...input, code: draft.code.trim() })
      } else {
        await update(editingId, input)
      }
      reset()
      await reload()
    } catch (caught) {
      setFieldErrors(errorFields(caught))
      setError(errorMessage(caught, `The ${noun} could not be saved.`))
    } finally {
      setSaving(false)
    }
  }

  async function reactivate(value: T) {
    setError(null)
    try {
      await update(value.id, { is_active: true })
      await reload()
    } catch (caught) {
      setError(errorMessage(caught, `The ${noun} could not be updated.`))
    }
  }

  async function retire(value: T) {
    setRetiring(true)
    setRetireError(null)
    try {
      await update(value.id, { is_active: false })
      setConfirming(null)
      await reload()
    } catch (caught) {
      setRetireError(errorMessage(caught, `The ${noun} could not be updated.`))
    } finally {
      setRetiring(false)
    }
  }

  function startRetire(value: T) {
    setRetireError(null)
    setConfirming(value)
  }

  return (
    <section className={styles.group} aria-labelledby={`${id}-heading`}>
      <div className={styles.card}>
        <div className={styles.cardHeader}>
          <h2 id={`${id}-heading`}>{title}</h2>
          <p>{intro}</p>
        </div>

        {error ? (
          <p role="alert" className={styles.error}>
            {error}
          </p>
        ) : null}
        {values === null && !error ? <p className={styles.notice}>Loading…</p> : null}
        {values && values.length === 0 ? (
          <p className={styles.notice}>None yet. Add the first {noun} below.</p>
        ) : null}
        {values && values.length > 0 ? (
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Code</th>
                  {withCountsAsActive ? <th scope="col">Counts as active</th> : null}
                  <th scope="col">State</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {values.map((value) => (
                  <tr key={value.id}>
                    <td>{value.name}</td>
                    <td>{value.code}</td>
                    {withCountsAsActive ? <td>{countsAsActive(value) ? "Yes" : "No"}</td> : null}
                    <td>
                      {value.is_active ? "In use" : "Retired"}
                      {isSystem(value) ? " (system)" : ""}
                    </td>
                    <td>
                      <div className={styles.actionCell}>
                        <button
                          type="button"
                          className={styles.actionButton}
                          onClick={() => startEdit(value)}
                        >
                          <span className={styles.actionIcon} aria-hidden="true">
                            <PencilIcon />
                          </span>
                          Edit
                        </button>
                        {isSystem(value) ? null : value.is_active ? (
                          <button
                            type="button"
                            className={`${styles.actionButton} ${styles.actionButtonDanger}`}
                            onClick={() => startRetire(value)}
                          >
                            <span className={styles.actionIcon} aria-hidden="true">
                              <TrashIcon />
                            </span>
                            {deleteVerb}
                          </button>
                        ) : (
                          <button
                            type="button"
                            className={styles.actionButton}
                            onClick={() => void reactivate(value)}
                          >
                            <span className={styles.actionIcon} aria-hidden="true">
                              <RestoreIcon />
                            </span>
                            Reactivate
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>

      <div className={`${styles.card} ${styles.formCard}`}>
        <div className={styles.cardHeader}>
          <h2>{editing ? `Edit ${noun}` : `New ${noun}`}</h2>
          {editing ? (
            <p>
              Editing <strong>{draft.name}</strong>. The code can&apos;t change once saved.
            </p>
          ) : null}
        </div>

        <form
          className={styles.form}
          onSubmit={onSave}
          aria-label={editing ? `Edit ${noun}` : `New ${noun}`}
          noValidate
        >
          <div className={styles.formRow}>
            <div className={styles.formGroup}>
              <label htmlFor={`${id}-code`}>Code</label>
              <input
                id={`${id}-code`}
                value={draft.code}
                onChange={(event) => set("code", event.target.value)}
                disabled={saving || editing}
                aria-invalid={fieldErrors.code ? true : undefined}
                aria-describedby={`${id}-code-help`}
                placeholder="e.g. history"
              />
              <p id={`${id}-code-help`} className={styles.helpText}>
                {CODE_HELP}
              </p>
              {fieldErrors.code ? (
                <span role="alert" className={styles.fieldError}>
                  {fieldErrors.code}
                </span>
              ) : null}
            </div>

            <div className={styles.formGroup}>
              <label htmlFor={`${id}-name`}>Name</label>
              <input
                id={`${id}-name`}
                value={draft.name}
                onChange={(event) => set("name", event.target.value)}
                disabled={saving}
                aria-invalid={fieldErrors.name ? true : undefined}
                placeholder="e.g. History"
              />
              {fieldErrors.name ? (
                <span role="alert" className={styles.fieldError}>
                  {fieldErrors.name}
                </span>
              ) : null}
            </div>

            <div className={styles.formGroup}>
              <label htmlFor={`${id}-sort`}>Sort order</label>
              <input
                id={`${id}-sort`}
                type="number"
                min={0}
                step={1}
                value={draft.sort_order}
                onChange={(event) => set("sort_order", event.target.value)}
                disabled={saving}
                aria-invalid={fieldErrors.sort_order ? true : undefined}
              />
              {fieldErrors.sort_order ? (
                <span role="alert" className={styles.fieldError}>
                  {fieldErrors.sort_order}
                </span>
              ) : null}
            </div>
          </div>

          <div className={styles.formGroup}>
            <span className={styles.formLabel}>Description</span>
            <RichTextEditor
              label="Description"
              placeholder="Describe this value for staff…"
              value={draft.description}
              onChange={(html) => set("description", html)}
              disabled={saving}
            />
          </div>

          {withCountsAsActive ? (
            <div className={styles.checkboxGroup}>
              <label htmlFor={`${id}-counts`}>
                <input
                  id={`${id}-counts`}
                  type="checkbox"
                  checked={draft.counts_as_active}
                  onChange={(event) => set("counts_as_active", event.target.checked)}
                  disabled={saving || editingSystem}
                />
                Counts as an active member
              </label>
              {editingSystem ? (
                <p className={styles.helpText}>
                  A system status&apos;s meaning can&apos;t change, but its name can.
                </p>
              ) : null}
              {fieldErrors.counts_as_active ? (
                <span role="alert" className={styles.fieldError}>
                  {fieldErrors.counts_as_active}
                </span>
              ) : null}
            </div>
          ) : null}

          <div className={styles.formActions}>
            {editing ? (
              <button
                type="button"
                className={styles.secondaryButton}
                onClick={reset}
                disabled={saving}
              >
                Cancel
              </button>
            ) : null}
            <button
              type="submit"
              className={styles.primaryButton}
              disabled={saving}
              aria-busy={saving}
            >
              {saving ? "Saving…" : `Save ${noun}`}
            </button>
          </div>
        </form>
      </div>

      {confirming ? (
        <ConfirmActionDialog
          title={`${deleteVerb} ${noun}?`}
          name={confirming.name}
          description={
            noun === "status"
              ? "This status is kept for history but removed from use (soft delete). It can be restored later:"
              : "A retired category can't be given to new plans or members. It can be reactivated later:"
          }
          confirmLabel={deleteVerb}
          busyLabel={noun === "status" ? "Deleting…" : "Retiring…"}
          busy={retiring}
          error={retireError}
          onCancel={() => {
            setConfirming(null)
            setRetireError(null)
          }}
          onConfirm={() => void retire(confirming)}
        />
      ) : null}
    </section>
  )
}

export default function MemberReferenceDataPage() {
  return (
    <RequireRole anyRole={[ROLE_SYSTEM_ADMINISTRATOR]}>
      <section className={styles.page} aria-labelledby="reference-data-heading">
        <header className={styles.pageHeader}>
          <div>
            <h1 id="reference-data-heading">Member categories and statuses</h1>
            <p>Each membership plan belongs to a category. Fees are set on the plans, not here.</p>
          </div>
          <Link href="/staff/membership" className={styles.backButton}>
            &larr; Back to membership
          </Link>
        </header>

        <ValueManager<MemberCategory>
          id="categories"
          title="Member categories"
          noun="category"
          intro="A retired category can't be given to new plans or members."
          load={fetchCategories}
          create={createCategory}
          update={updateCategory}
        />
        <ValueManager<MemberStatusValue>
          id="statuses"
          title="Member statuses"
          noun="status"
          intro="A member whose status doesn't count as active is not treated as a member, even within a paid period. System statuses can be renamed but not retired."
          withCountsAsActive
          load={fetchStatuses}
          create={createStatus}
          update={updateStatus}
        />
      </section>
    </RequireRole>
  )
}
