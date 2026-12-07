"use client"

/**
 * Member categories and statuses (ILMDAS-33, FR-MEM-003, FR-MEM-007).
 *
 * System administrators add, edit and retire the values here. Values are retired,
 * never deleted. A category has no fee: prices stay on the membership plans. The
 * system statuses (active, suspended, inactive) can be renamed but not retired.
 */

import Link from "next/link"
import { FormEvent, useCallback, useEffect, useState } from "react"
import { RequireRole } from "@/components/RequireRole"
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
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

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
    setSaving(true)
    setError(null)
    setFieldErrors({})
    const input: Record<string, unknown> = {
      name: draft.name.trim(),
      description: draft.description.trim(),
      sort_order: Number(draft.sort_order) || 0,
    }
    if (withCountsAsActive) input.counts_as_active = draft.counts_as_active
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

  async function toggleActive(value: T) {
    setError(null)
    try {
      await update(value.id, { is_active: !value.is_active })
      await reload()
    } catch (caught) {
      setError(errorMessage(caught, `The ${noun} could not be updated.`))
    }
  }

  const editingSystem = values?.some((v) => v.id === editingId && isSystem(v)) ?? false

  return (
    <section aria-labelledby={`${id}-heading`}>
      <h2 id={`${id}-heading`}>{title}</h2>
      <p>{intro}</p>
      {error ? <p role="alert">{error}</p> : null}
      {values === null && !error ? <p>Loading...</p> : null}
      {values && values.length === 0 ? <p>None yet.</p> : null}
      {values && values.length > 0 ? (
        <table>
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
                  <button type="button" onClick={() => startEdit(value)}>
                    Edit
                  </button>{" "}
                  {isSystem(value) ? null : (
                    <button type="button" onClick={() => void toggleActive(value)}>
                      {value.is_active ? "Retire" : "Reactivate"}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <form
        onSubmit={onSave}
        aria-label={editingId === null ? `New ${noun}` : `Edit ${noun}`}
        noValidate
      >
        <h3>{editingId === null ? `New ${noun}` : `Edit ${draft.name}`}</h3>
        <label>
          Code
          <input
            value={draft.code}
            onChange={(event) => set("code", event.target.value)}
            disabled={saving || editingId !== null}
            aria-invalid={fieldErrors.code ? true : undefined}
            aria-describedby={`${id}-code-hint`}
          />
          {fieldErrors.code ? <span role="alert">{fieldErrors.code}</span> : null}
        </label>
        <p id={`${id}-code-hint`}>
          Code: letters, numbers, - and _. It can&apos;t change once saved.
        </p>
        <label>
          Name
          <input
            value={draft.name}
            onChange={(event) => set("name", event.target.value)}
            disabled={saving}
            aria-invalid={fieldErrors.name ? true : undefined}
          />
          {fieldErrors.name ? <span role="alert">{fieldErrors.name}</span> : null}
        </label>
        <label>
          Description
          <textarea
            value={draft.description}
            onChange={(event) => set("description", event.target.value)}
            disabled={saving}
          />
        </label>
        <label>
          Sort order
          <input
            type="number"
            min={0}
            value={draft.sort_order}
            onChange={(event) => set("sort_order", event.target.value)}
            disabled={saving}
          />
        </label>
        {withCountsAsActive ? (
          <label>
            <input
              type="checkbox"
              checked={draft.counts_as_active}
              onChange={(event) => set("counts_as_active", event.target.checked)}
              disabled={saving || editingSystem}
            />
            Counts as an active member
            {fieldErrors.counts_as_active ? (
              <span role="alert">{fieldErrors.counts_as_active}</span>
            ) : null}
          </label>
        ) : null}
        <button type="submit" disabled={saving} aria-busy={saving}>
          {saving ? "Saving…" : `Save ${noun}`}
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

export default function MemberReferenceDataPage() {
  return (
    <RequireRole anyRole={[ROLE_SYSTEM_ADMINISTRATOR]}>
      <section>
        <h1>Member categories and statuses</h1>
        <p>
          <Link href="/staff/membership">Back to membership</Link>
        </p>
        <ValueManager<MemberCategory>
          id="categories"
          title="Member categories"
          noun="category"
          intro="Each membership plan belongs to a category. Fees are set on the plans, not here. A retired category can't be given to new plans or members."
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
