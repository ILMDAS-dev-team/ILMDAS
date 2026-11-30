"use client"

import { FormEvent, useCallback, useEffect, useState } from "react"
import { ApiRequestError, errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import {
  checkDuplicateMember,
  createMember,
  fetchMember,
  fetchMembers,
  MEMBER_STATUSES,
  MEMBER_STATUS_LABELS,
  updateMember,
  type Member,
  type MemberInput,
  type MemberStatus,
} from "@/lib/members"
import { fetchPlans, type Plan } from "@/lib/membership"

type Draft = {
  first_name: string
  last_name: string
  email: string
  phone: string
  category: string
  status: MemberStatus
}

const EMPTY_DRAFT: Draft = {
  first_name: "",
  last_name: "",
  email: "",
  phone: "",
  category: "",
  status: "active",
}

const DUPLICATE_MESSAGE =
  "A member with matching details may already exist. Confirm that this is a different person."

function toDraft(member: Member): Draft {
  return {
    first_name: member.first_name,
    last_name: member.last_name,
    email: member.email,
    phone: member.phone,
    category: member.category,
    status: member.status,
  }
}

function toInput(draft: Draft, confirmDuplicate: boolean): MemberInput {
  return {
    first_name: draft.first_name.trim(),
    last_name: draft.last_name.trim(),
    email: draft.email.trim(),
    phone: draft.phone.trim(),
    category: draft.category,
    status: draft.status,
    confirm_duplicate: confirmDuplicate,
  }
}

export function MemberRegistry() {
  const [members, setMembers] = useState<Member[] | null>(null)
  const [plans, setPlans] = useState<Plan[] | null>(null)
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [duplicate, setDuplicate] = useState(false)
  const [saving, setSaving] = useState(false)
  const [loadingMember, setLoadingMember] = useState<number | null>(null)
  const [success, setSuccess] = useState<{ member: Member; updated: boolean } | null>(null)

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
    fetchPlans()
      .then(setPlans)
      .catch(() => setPlans([]))
  }, [load])

  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }))
    setDuplicate(false)
  }

  function reset() {
    setEditingId(null)
    setDraft(EMPTY_DRAFT)
    setFieldErrors({})
    setDuplicate(false)
    setError(null)
  }

  async function startEdit(member: Member) {
    setLoadingMember(member.id)
    setError(null)
    setDuplicate(false)
    try {
      const full = await fetchMember(member.id)
      setEditingId(member.id)
      setDraft(toDraft(full))
      setFieldErrors({})
      setSuccess(null)
    } catch (caught) {
      setError(errorMessage(caught, "Could not load this member."))
    } finally {
      setLoadingMember(null)
    }
  }

  async function submit(confirmDuplicate: boolean) {
    setError(null)
    setFieldErrors({})
    setDuplicate(false)

    const clientErrors: FieldErrors = {}
    if (!draft.first_name.trim()) clientErrors.first_name = "Enter a first name."
    if (!draft.last_name.trim()) clientErrors.last_name = "Enter a last name."
    if (!draft.category) clientErrors.category = "Choose a category."
    setFieldErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) return

    setSaving(true)
    try {
      const input = toInput(draft, confirmDuplicate)
      const updated = editingId !== null
      const saved =
        editingId === null ? await createMember(input) : await updateMember(editingId, input)
      setSuccess({ member: saved, updated })
      reset()
      await load()
    } catch (caught) {
      if (caught instanceof ApiRequestError && caught.status === 409) {
        setDuplicate(true)
      }
      setFieldErrors(errorFields(caught))
      setError(errorMessage(caught, "The member could not be saved."))
    } finally {
      setSaving(false)
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void submit(false)
  }

  function text(key: "first_name" | "last_name" | "email" | "phone", label: string, type = "text") {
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
    <section aria-labelledby="members-heading">
      <h2 id="members-heading">Members</h2>

      {success ? (
        <p role="status">
          {success.updated ? "Member updated." : "Member registered."} Member number{" "}
          {success.member.member_number}, digital ID {success.member.digital_id}.
        </p>
      ) : null}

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
                <td>{member.category}</td>
                <td>{MEMBER_STATUS_LABELS[member.status]}</td>
                <td>{member.email || "—"}</td>
                <td>{member.phone || "—"}</td>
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

      {duplicate ? (
        <div role="alert">
          <p>{DUPLICATE_MESSAGE}</p>
          <button type="button" onClick={() => void submit(true)} disabled={saving}>
            Register anyway
          </button>{" "}
          <button type="button" onClick={() => setDuplicate(false)} disabled={saving}>
            Go back
          </button>
        </div>
      ) : null}

      <form
        onSubmit={onSubmit}
        aria-label={editingId === null ? "New member" : "Edit member"}
        noValidate
      >
        <h3>{editingId === null ? "Register a member" : `Edit ${draft.first_name}`}</h3>
        {text("first_name", "First name")}
        {text("last_name", "Last name")}
        {text("email", "Email", "email")}
        {text("phone", "Phone", "tel")}
        <label>
          Category
          <select
            value={draft.category}
            onChange={(event) => set("category", event.target.value)}
            disabled={saving}
            aria-invalid={fieldErrors.category ? true : undefined}
          >
            <option value="">Choose…</option>
            {(plans ?? []).map((plan) => (
              <option key={plan.slug} value={plan.slug}>
                {plan.name}
              </option>
            ))}
          </select>
          {fieldErrors.category ? <span role="alert">{fieldErrors.category}</span> : null}
        </label>
        <label>
          Member status
          <select
            value={draft.status}
            onChange={(event) => set("status", event.target.value as MemberStatus)}
            disabled={saving}
          >
            {MEMBER_STATUSES.map((value) => (
              <option key={value} value={value}>
                {MEMBER_STATUS_LABELS[value]}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" disabled={saving} aria-busy={saving}>
          {saving ? "Saving…" : editingId === null ? "Register member" : "Save member"}
        </button>
        {editingId !== null ? (
          <button type="button" onClick={reset} disabled={saving}>
            Cancel
          </button>
        ) : null}
      </form>

      {duplicate ? null : (
        <p>
          <button
            type="button"
            onClick={() =>
              void checkDuplicateMember({
                first_name: draft.first_name,
                last_name: draft.last_name,
                email: draft.email,
                phone: draft.phone,
              })
                .then((result) => setDuplicate(result.duplicate))
                .catch(() => undefined)
            }
            disabled={saving}
          >
            Check for a duplicate
          </button>
        </p>
      )}
    </section>
  )
}
