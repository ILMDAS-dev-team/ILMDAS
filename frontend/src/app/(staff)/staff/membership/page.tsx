"use client"

import { FormEvent, useCallback, useEffect, useState } from "react"
import Link from "next/link"
import { MaskedContact } from "@/components/MaskedContact"
import { MemberRegistry } from "@/components/MemberRegistry"
import { RequireRole } from "@/components/RequireRole"
import { RichTextEditor } from "@/components/RichTextEditor"
import { useAuth } from "@/context/AuthContext"
import { errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import {
  approveRequest,
  createPlan,
  fetchManagedPlans,
  fetchRequestQueue,
  openDocument,
  PAYMENT_METHODS,
  recordPayment,
  rejectRequest,
  REQUEST_STATUS_LABELS,
  updatePlan,
  verifyDocument,
  type ManagedPlan,
  type MembershipDocument,
  type PlanInput,
  type RequestStatus,
  type StaffMembershipRequest,
} from "@/lib/membership"
import { DEFAULT_METADATA } from "@/lib/catalogue"
import { fetchCategories, type MemberCategory } from "@/lib/referenceData"
import { cleanRichText } from "@/lib/richText"
import {
  hasAnyRole,
  isSystemAdministrator,
  ROLE_LIBRARIAN,
  ROLE_MANAGER,
  ROLE_SYSTEM_ADMINISTRATOR,
} from "@/lib/roles"
import styles from "./membership.module.css"

const APPROVER_ROLES = [ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR]
const PLAN_MANAGER_ROLES = [ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR]
const STATUSES = Object.keys(REQUEST_STATUS_LABELS) as RequestStatus[]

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

// ---- Approval queue (ILMDAS-554) ----

function RequestActions({
  request,
  onDone,
}: {
  request: StaffMembershipRequest
  onDone: () => Promise<void>
}) {
  const [method, setMethod] = useState(PAYMENT_METHODS[0].value)
  const [reference, setReference] = useState("")
  const [reason, setReason] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      await onDone()
    } catch (caught) {
      setError(errorMessage(caught, "The action could not be completed."))
    } finally {
      setBusy(false)
    }
  }

  function onPayment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!reference.trim()) {
      setError("Enter the receipt or transaction reference.")
      return
    }
    void run(() => recordPayment(request.id, method, reference.trim()))
  }

  function onReject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!reason.trim()) {
      setError("Give a reason for the rejection.")
      return
    }
    void run(() => rejectRequest(request.id, reason.trim()))
  }

  const name = request.user.username
  const open = request.status === "awaiting_payment" || request.status === "awaiting_approval"

  return (
    <div>
      {request.status === "awaiting_payment" ? (
        <form
          onSubmit={onPayment}
          aria-label={`Record payment for ${name}`}
          className={styles.miniForm}
        >
          <label>
            Method
            <select
              value={method}
              onChange={(event) => setMethod(event.target.value)}
              disabled={busy}
            >
              {PAYMENT_METHODS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Reference
            <input
              value={reference}
              onChange={(event) => setReference(event.target.value)}
              disabled={busy}
            />
          </label>
          <button type="submit" className={styles.primaryButton} disabled={busy}>
            Record payment
          </button>
        </form>
      ) : null}
      {request.status === "awaiting_approval" ? (
        <button
          type="button"
          className={styles.primaryButton}
          disabled={busy}
          onClick={() => void run(() => approveRequest(request.id))}
        >
          Approve
        </button>
      ) : null}
      {open ? (
        <form
          onSubmit={onReject}
          aria-label={`Reject request from ${name}`}
          className={styles.miniForm}
        >
          <label>
            Reason
            <input
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              disabled={busy}
            />
          </label>
          <button type="submit" className={styles.secondaryButton} disabled={busy}>
            Reject
          </button>
        </form>
      ) : null}
      {request.status === "rejected" ? <span>{request.rejection_reason}</span> : null}
      {error ? <p role="alert">{error}</p> : null}
    </div>
  )
}

function DocumentList({
  request,
  onDone,
}: {
  request: StaffMembershipRequest
  onDone: () => Promise<void>
}) {
  const [busyId, setBusyId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)

  if (request.documents.length === 0) {
    return <>{request.plan.requires_documents ? "Required, none uploaded" : "Not needed"}</>
  }

  async function run(
    document: MembershipDocument,
    action: () => Promise<unknown>,
    after?: boolean
  ) {
    setBusyId(document.id)
    setError(null)
    try {
      await action()
      if (after) await onDone()
    } catch (caught) {
      setError(errorMessage(caught, "The action could not be completed."))
    } finally {
      setBusyId(null)
    }
  }

  const open = request.status === "awaiting_payment" || request.status === "awaiting_approval"

  return (
    <div>
      <ul className={styles.documentList}>
        {request.documents.map((document) => (
          <li key={document.id}>
            {document.original_name}{" "}
            <button
              type="button"
              className={styles.smallButton}
              disabled={busyId === document.id}
              onClick={() => void run(document, () => openDocument(document))}
              aria-label={`Open ${document.original_name}`}
            >
              Open
            </button>{" "}
            {document.verified_at ? (
              <span className={styles.badge}>Verified</span>
            ) : open ? (
              <button
                type="button"
                className={styles.smallButton}
                disabled={busyId === document.id}
                onClick={() => void run(document, () => verifyDocument(document.id), true)}
                aria-label={`Mark ${document.original_name} as verified`}
              >
                Mark verified
              </button>
            ) : (
              <span>Not verified</span>
            )}
          </li>
        ))}
      </ul>
      {error ? <p role="alert">{error}</p> : null}
    </div>
  )
}

function RequestQueue() {
  const [status, setStatus] = useState<RequestStatus>("awaiting_approval")
  const [requests, setRequests] = useState<StaffMembershipRequest[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const load = useCallback(async (current: RequestStatus) => {
    setLoading(true)
    setError(null)
    try {
      setRequests(await fetchRequestQueue(current))
    } catch (caught) {
      setError(errorMessage(caught, "Could not load membership requests."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load(status)
  }, [status, load])

  return (
    <section className={styles.card} aria-labelledby="queue-heading">
      <h2 id="queue-heading">Membership requests</h2>
      <p>Review paid requests, approve or reject them, and check uploaded documents.</p>
      <label className={styles.filter}>
        Status
        <select value={status} onChange={(event) => setStatus(event.target.value as RequestStatus)}>
          {STATUSES.map((value) => (
            <option key={value} value={value}>
              {REQUEST_STATUS_LABELS[value]}
            </option>
          ))}
        </select>
      </label>

      {error ? <p role="alert">{error}</p> : null}
      {loading ? <p>Loading...</p> : null}
      {requests && !loading && requests.length === 0 ? <p>No requests with this status.</p> : null}
      {requests && !loading && requests.length > 0 ? (
        <div className={styles.tableWrap}>
          <table>
            <thead>
              <tr>
                <th scope="col">Applicant</th>
                <th scope="col">Plan</th>
                <th scope="col">Amount</th>
                <th scope="col">Payment</th>
                <th scope="col">Documents</th>
                <th scope="col">Requested</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {requests.map((request) => (
                <tr key={request.id}>
                  <td>
                    <MaskedContact value={request.user.first_name} />{" "}
                    <MaskedContact value={request.user.last_name} /> ({request.user.username})
                    <br />
                    <MaskedContact value={request.user.email} />
                  </td>
                  <td>{request.plan.name}</td>
                  <td>
                    {request.currency} {request.amount}
                  </td>
                  <td>
                    {request.paid_at
                      ? `${request.payment_method}: ${request.payment_reference}`
                      : "Not paid"}
                  </td>
                  <td>
                    <DocumentList request={request} onDone={() => load(status)} />
                  </td>
                  <td>{new Date(request.created_at).toLocaleDateString()}</td>
                  <td>
                    <RequestActions request={request} onDone={() => load(status)} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  )
}

// ---- Plan management (ILMDAS-553) ----

type PlanDraft = {
  name: string
  slug: string
  category: string
  price: string
  currency: "ETB" | "USD"
  duration_months: string
  loan_limit: string
  loan_period_days: string
  fine_per_day: string
  maximum_fine: string
  requires_documents: boolean
  restricted_archive_access: boolean
  description: string
  benefits: string
  /** Book subjects whose members-only books the plan opens (ILMDAS-547). */
  covered_subjects: string[]
}

const EMPTY_DRAFT: PlanDraft = {
  name: "",
  slug: "",
  category: "",
  price: "",
  currency: "ETB",
  duration_months: "12",
  loan_limit: "0",
  loan_period_days: "14",
  fine_per_day: "0.00",
  maximum_fine: "",
  requires_documents: false,
  restricted_archive_access: false,
  description: "",
  benefits: "",
  covered_subjects: [],
}

function toDraft(plan: ManagedPlan): PlanDraft {
  return {
    name: plan.name,
    slug: plan.slug,
    category: plan.category,
    price: plan.price,
    currency: plan.currency,
    duration_months: String(plan.duration_months),
    loan_limit: String(plan.loan_limit),
    loan_period_days: String(plan.loan_period_days ?? 14),
    fine_per_day: plan.fine_per_day ?? "0.00",
    maximum_fine: plan.maximum_fine ?? "",
    requires_documents: plan.requires_documents,
    restricted_archive_access: plan.restricted_archive_access,
    description: plan.description,
    benefits: plan.benefits,
    covered_subjects: plan.covered_subjects,
  }
}

function toInput(draft: PlanDraft): PlanInput {
  return {
    ...draft,
    description: cleanRichText(draft.description),
    benefits: cleanRichText(draft.benefits),
    duration_months: Number(draft.duration_months),
    loan_limit: Number(draft.loan_limit),
    loan_period_days: Number(draft.loan_period_days),
    fine_per_day: draft.fine_per_day.trim() || "0.00",
    maximum_fine: draft.maximum_fine.trim() || null,
  }
}

function PlanManager() {
  const [plans, setPlans] = useState<ManagedPlan[] | null>(null)
  // Categories still in use, for the plan's category select (ILMDAS-33).
  const [categories, setCategories] = useState<MemberCategory[]>([])
  const [draft, setDraft] = useState<PlanDraft>(EMPTY_DRAFT)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    try {
      setPlans(await fetchManagedPlans())
    } catch (caught) {
      setError(errorMessage(caught, "Could not load plans."))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    fetchCategories(true)
      .then(setCategories)
      .catch((caught) => setError(errorMessage(caught, "Could not load member categories.")))
  }, [])

  function set<K extends keyof PlanDraft>(key: K, value: PlanDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }))
  }

  function toggleSubject(code: string, checked: boolean) {
    setDraft((current) => ({
      ...current,
      covered_subjects: checked
        ? [...current.covered_subjects, code]
        : current.covered_subjects.filter((value) => value !== code),
    }))
  }

  function startEdit(plan: ManagedPlan) {
    setEditingId(plan.id)
    setDraft(toDraft(plan))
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
    try {
      if (editingId === null) {
        await createPlan(toInput(draft))
      } else {
        await updatePlan(editingId, toInput(draft))
      }
      reset()
      await load()
    } catch (caught) {
      setFieldErrors(errorFields(caught))
      setError(errorMessage(caught, "The plan could not be saved."))
    } finally {
      setSaving(false)
    }
  }

  async function toggleActive(plan: ManagedPlan) {
    setError(null)
    try {
      await updatePlan(plan.id, { is_active: !plan.is_active })
      await load()
    } catch (caught) {
      setError(errorMessage(caught, "The plan could not be updated."))
    }
  }

  function input(
    key:
      | "name"
      | "slug"
      | "price"
      | "duration_months"
      | "loan_limit"
      | "loan_period_days"
      | "fine_per_day"
      | "maximum_fine",
    label: string,
    hint?: string
  ) {
    return (
      <label>
        {label}
        <input
          value={draft[key]}
          onChange={(event) => set(key, event.target.value)}
          disabled={saving}
          aria-invalid={fieldErrors[key] ? true : undefined}
        />
        {hint ? <small>{hint}</small> : null}
        {fieldErrors[key] ? <span role="alert">{fieldErrors[key]}</span> : null}
      </label>
    )
  }

  return (
    <section className={styles.card} aria-labelledby="plans-heading">
      <h2 id="plans-heading">Membership plans</h2>
      <p>
        Set fees, duration, the physical loan period, overdue fines and the book subjects each plan
        opens.
      </p>
      {error ? <p role="alert">{error}</p> : null}
      {plans === null && !error ? <p>Loading...</p> : null}
      {plans && plans.length > 0 ? (
        <div className={styles.tableWrap}>
          <table>
            <thead>
              <tr>
                <th scope="col">Plan</th>
                <th scope="col">Category</th>
                <th scope="col">Price</th>
                <th scope="col">Duration</th>
                <th scope="col">Documents</th>
                <th scope="col">Status</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {plans.map((plan) => (
                <tr key={plan.id}>
                  <td>{plan.name}</td>
                  <td>{plan.category_name || plan.category}</td>
                  <td>{plan.is_free ? "Free" : plan.price_display}</td>
                  <td>{plan.duration_months} months</td>
                  <td>{plan.requires_documents ? "Required" : "Not needed"}</td>
                  <td>
                    {!plan.is_active
                      ? "Retired"
                      : plan.category_is_active === false
                        ? "Hidden: category retired"
                        : "Active"}
                  </td>
                  <td>
                    <div className={styles.actionCell}>
                      <button
                        type="button"
                        className={styles.actionButton}
                        onClick={() => startEdit(plan)}
                      >
                        <span className={styles.actionIcon} aria-hidden="true">
                          <PencilIcon />
                        </span>
                        Edit
                      </button>
                      <button
                        type="button"
                        className={`${styles.actionButton} ${
                          plan.is_active ? styles.actionButtonDanger : ""
                        }`}
                        onClick={() => void toggleActive(plan)}
                      >
                        <span className={styles.actionIcon} aria-hidden="true">
                          {plan.is_active ? <TrashIcon /> : <RestoreIcon />}
                        </span>
                        {plan.is_active ? "Retire" : "Reactivate"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <form
        onSubmit={onSave}
        aria-label={editingId === null ? "New plan" : "Edit plan"}
        className={styles.form}
      >
        <h3>{editingId === null ? "New plan" : `Edit ${draft.name}`}</h3>
        <div className={styles.fieldGrid}>
          {input("name", "Name")}
          {input("slug", "Slug")}
          <label>
            Member category
            <select
              value={draft.category}
              onChange={(event) => set("category", event.target.value)}
              disabled={saving}
              aria-invalid={fieldErrors.category ? true : undefined}
            >
              <option value="">Choose a category</option>
              {draft.category && !categories.some((c) => c.code === draft.category) ? (
                // The plan's category was retired, or the list is still loading.
                <option value={draft.category}>{draft.category}</option>
              ) : null}
              {categories.map((category) => (
                <option key={category.code} value={category.code}>
                  {category.name}
                </option>
              ))}
            </select>
            {fieldErrors.category ? <span role="alert">{fieldErrors.category}</span> : null}
          </label>
          {input("price", "Price")}
          <label>
            Currency
            <select
              value={draft.currency}
              onChange={(event) => set("currency", event.target.value as "ETB" | "USD")}
              disabled={saving}
            >
              <option value="ETB">ETB</option>
              <option value="USD">USD</option>
            </select>
          </label>
          {input("duration_months", "Duration (months)")}
          {input("loan_limit", "Loan limit")}
          {input(
            "loan_period_days",
            "Loan period (days)",
            "How long a physical loan lasts before it is due."
          )}
          {input(
            "fine_per_day",
            "Overdue fine per day",
            "Use 0.00 to switch automatic overdue fines off."
          )}
          {input("maximum_fine", "Maximum overdue fine", "Optional cap on the automatic fine.")}
        </div>
        <fieldset aria-describedby="plan-subjects-hint">
          <legend>Book subjects this plan opens</legend>
          <p id="plan-subjects-hint">
            Members on this plan can read the members-only books in these subjects. Public books are
            free for everyone.
          </p>
          {DEFAULT_METADATA.categories.map((subject) => (
            <label key={subject.value} className={styles.checkLabel}>
              <input
                type="checkbox"
                checked={draft.covered_subjects.includes(subject.value)}
                onChange={(event) => toggleSubject(subject.value, event.target.checked)}
                disabled={saving}
              />
              {subject.label}
            </label>
          ))}
          {fieldErrors.covered_subjects ? (
            <span role="alert">{fieldErrors.covered_subjects}</span>
          ) : null}
        </fieldset>
        <label className={styles.checkLabel}>
          <input
            type="checkbox"
            checked={draft.requires_documents}
            onChange={(event) => set("requires_documents", event.target.checked)}
            disabled={saving}
          />
          Requires documents
        </label>
        <label className={styles.checkLabel}>
          <input
            type="checkbox"
            checked={draft.restricted_archive_access}
            onChange={(event) => set("restricted_archive_access", event.target.checked)}
            disabled={saving}
          />
          Restricted archive access
        </label>
        <div className={styles.richField}>
          <span className={styles.formLabel}>Description</span>
          <RichTextEditor
            label="Description"
            placeholder="Describe this plan for guests…"
            value={draft.description}
            onChange={(html) => set("description", html)}
            disabled={saving}
          />
        </div>
        <div className={styles.richField}>
          <span className={styles.formLabel}>Benefits</span>
          <RichTextEditor
            label="Benefits"
            placeholder="List the extra benefits of this plan…"
            value={draft.benefits}
            onChange={(html) => set("benefits", html)}
            disabled={saving}
          />
        </div>
        <div className={styles.formActions}>
          {editingId !== null ? (
            <button
              type="button"
              className={styles.secondaryButton}
              onClick={reset}
              disabled={saving}
            >
              Cancel
            </button>
          ) : null}
          <button type="submit" className={styles.primaryButton} disabled={saving}>
            {saving ? "Saving…" : "Save plan"}
          </button>
        </div>
      </form>
    </section>
  )
}

function MembershipWorkspace() {
  const { user } = useAuth()
  return (
    <section className={styles.page}>
      <header className={styles.pageHeader}>
        <div>
          <h1>Membership</h1>
          <p>Manage members, approval requests and the plans guests can choose.</p>
        </div>
        {isSystemAdministrator(user) ? (
          <Link href="/staff/membership/reference-data" className={styles.headerAction}>
            Manage member categories and statuses
          </Link>
        ) : null}
      </header>
      <div className={`${styles.card} ${styles.embedded}`}>
        <MemberRegistry />
      </div>
      <RequestQueue />
      {hasAnyRole(user, PLAN_MANAGER_ROLES) ? <PlanManager /> : null}
    </section>
  )
}

export default function MembershipStaffPage() {
  return (
    <RequireRole anyRole={APPROVER_ROLES}>
      <MembershipWorkspace />
    </RequireRole>
  )
}
