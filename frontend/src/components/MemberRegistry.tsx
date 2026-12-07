"use client"

import { FormEvent, useCallback, useEffect, useState } from "react"
import { MaskedContact } from "@/components/MaskedContact"
import { errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import {
  fetchMember,
  fetchMembers,
  updateMember,
  type Member,
  type MemberUpdate,
} from "@/lib/members"
import { fetchStatuses, type MemberStatusValue } from "@/lib/referenceData"

type Editing = {
  member: Member
  draft: MemberUpdate
}

function toDraft(member: Member): MemberUpdate {
  return {
    first_name: member.first_name,
    last_name: member.last_name,
    email: member.email,
    phone: member.phone,
    status: member.status,
  }
}

function draftErrors(draft: MemberUpdate): FieldErrors {
  const errors: FieldErrors = {}
  if (!draft.first_name.trim()) errors.first_name = "Enter a first name."
  return errors
}

/**
 * The staff member register (ILMDAS-32). Members are created by approving a paid
 * membership request, so this panel lists them and edits a member's profile and
 * status; it never creates one.
 */
export function MemberRegistry() {
  const [members, setMembers] = useState<Member[] | null>(null)
  // Statuses still in use, for the status select (ILMDAS-33).
  const [statuses, setStatuses] = useState<MemberStatusValue[]>([])
  const [editing, setEditing] = useState<Editing | null>(null)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [loadingMember, setLoadingMember] = useState<number | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  const load = useCallback(async () => {
    setError(null)
    try {
      setMembers(await fetchMembers())
    } catch (caught) {
      setError(errorMessage(caught, "Could not load members."))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    fetchStatuses(true)
      .then(setStatuses)
      .catch((caught) => setError(errorMessage(caught, "Could not load member statuses.")))
  }, [])

  function set<K extends keyof MemberUpdate>(key: K, value: MemberUpdate[K]) {
    setEditing((current) =>
      current ? { ...current, draft: { ...current.draft, [key]: value } } : current
    )
  }

  function cancel() {
    setEditing(null)
    setFieldErrors({})
    setError(null)
  }

  async function startEdit(member: Member) {
    setLoadingMember(member.id)
    setError(null)
    try {
      // The list masks contact details; the detail response has the full values.
      const full = await fetchMember(member.id)
      setEditing({ member: full, draft: toDraft(full) })
      setFieldErrors({})
      setSuccess(null)
    } catch (caught) {
      setError(errorMessage(caught, "Could not load this member."))
    } finally {
      setLoadingMember(null)
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!editing) return
    setError(null)

    const clientErrors = draftErrors(editing.draft)
    setFieldErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) return

    setSaving(true)
    try {
      const { draft } = editing
      const saved = await updateMember(editing.member.id, {
        first_name: draft.first_name.trim(),
        last_name: draft.last_name.trim(),
        email: draft.email.trim(),
        phone: draft.phone.trim(),
        status: draft.status,
      })
      setSuccess(`Member ${saved.member_number} updated.`)
      setEditing(null)
      await load()
    } catch (caught) {
      setFieldErrors(errorFields(caught))
      setError(errorMessage(caught, "The member could not be saved."))
    } finally {
      setSaving(false)
    }
  }

  function text(key: "first_name" | "last_name" | "email" | "phone", label: string, type = "text") {
    if (!editing) return null
    return (
      <label>
        {label}
        <input
          type={type}
          value={editing.draft[key]}
          onChange={(event) => set(key, event.target.value)}
          disabled={saving}
          aria-invalid={fieldErrors[key] ? true : undefined}
        />
        {fieldErrors[key] ? <span role="alert">{fieldErrors[key]}</span> : null}
      </label>
    )
  }

  return (
    <section aria-labelledby="members-heading">
      <h2 id="members-heading">Members</h2>
      <p>
        A member record, with its member number and digital ID, is created when a paid membership
        request is approved in the queue below.
      </p>

      {success ? <p role="status">{success}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      {members === null && !error ? <p>Loading...</p> : null}
      {members && members.length === 0 && !error ? <p>No members yet.</p> : null}
      {members && members.length > 0 ? (
        <table>
          <thead>
            <tr>
              <th scope="col">Member number</th>
              <th scope="col">Name</th>
              <th scope="col">Category</th>
              <th scope="col">Status</th>
              <th scope="col">Email</th>
              <th scope="col">Phone</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {members.map((member) => (
              <tr key={member.id}>
                <td>{member.member_number}</td>
                <td>
                  {member.first_name} {member.last_name}
                </td>
                <td>{member.category_name || member.category}</td>
                <td>{member.status_name || member.status}</td>
                <td>
                  <MaskedContact value={member.email} />
                </td>
                <td>
                  <MaskedContact value={member.phone} />
                </td>
                <td>
                  <button
                    type="button"
                    onClick={() => void startEdit(member)}
                    disabled={loadingMember === member.id}
                  >
                    Edit
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      {editing ? (
        <form onSubmit={onSubmit} aria-label="Edit member" noValidate>
          <h3>Edit {editing.member.member_number}</h3>
          <p>
            Category: {editing.member.category_name || editing.member.category}. Digital ID{" "}
            {editing.member.digital_id}. The category follows the approved plan&apos;s category.
          </p>
          {text("first_name", "First name")}
          {text("last_name", "Last name")}
          {text("email", "Email", "email")}
          {text("phone", "Phone", "tel")}
          <label>
            Member status
            <select
              value={editing.draft.status}
              onChange={(event) => set("status", event.target.value)}
              disabled={saving}
              aria-invalid={fieldErrors.status ? true : undefined}
            >
              {statuses.some((value) => value.code === editing.member.status) ? null : (
                // Not loaded yet, or retired: keep the member's current status as it is.
                <option value={editing.member.status}>
                  {editing.member.status_name || editing.member.status}
                  {statuses.length > 0 ? " (retired)" : ""}
                </option>
              )}
              {statuses.map((value) => (
                <option key={value.code} value={value.code}>
                  {value.name}
                  {value.counts_as_active ? "" : " (not an active member)"}
                </option>
              ))}
            </select>
            {fieldErrors.status ? <span role="alert">{fieldErrors.status}</span> : null}
          </label>
          <button type="submit" disabled={saving} aria-busy={saving}>
            {saving ? "Saving…" : "Save member"}
          </button>
          <button type="button" onClick={cancel} disabled={saving}>
            Cancel
          </button>
        </form>
      ) : null}
    </section>
  )
}
