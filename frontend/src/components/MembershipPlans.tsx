"use client"

import Link from "next/link"
import { ChangeEvent, useCallback, useEffect, useState } from "react"
import { useAuth } from "@/context/AuthContext"
import { errorMessage } from "@/lib/apiErrors"
import {
  fetchMyMembership,
  fetchPlans,
  isOpenRequest,
  REQUEST_STATUS_LABELS,
  requestPlan,
  uploadDocument,
  type MembershipRequest,
  type MyMembership,
  type Plan,
} from "@/lib/membership"

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString()
}

function durationLabel(months: number): string {
  if (months % 12 === 0) {
    const years = months / 12
    return years === 1 ? "1 year" : `${years} years`
  }
  return months === 1 ? "1 month" : `${months} months`
}

function OpenRequestPanel({
  request,
  onChanged,
}: {
  request: MembershipRequest
  onChanged: () => Promise<void>
}) {
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function onFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    setError(null)
    try {
      await uploadDocument(request.id, file)
      await onChanged()
    } catch (caught) {
      setError(errorMessage(caught, "The document could not be uploaded."))
    } finally {
      setUploading(false)
      event.target.value = ""
    }
  }

  return (
    <div>
      <p>
        You requested the <strong>{request.plan.name}</strong> plan ({request.currency}{" "}
        {request.amount}). Status: <strong>{REQUEST_STATUS_LABELS[request.status]}</strong>.
      </p>
      {request.status === "awaiting_payment" ? (
        <p>Pay at the library desk. Staff will record the payment and review your request.</p>
      ) : null}
      {request.status === "awaiting_approval" ? (
        <p>Your payment is recorded. Staff will review your request soon.</p>
      ) : null}

      {request.plan.requires_documents ? (
        <div>
          <p>This plan needs supporting documents, such as an ID card (PDF, JPEG or PNG).</p>
          {request.documents.length > 0 ? (
            <ul aria-label="Uploaded documents">
              {request.documents.map((document) => (
                <li key={document.id}>{document.original_name}</li>
              ))}
            </ul>
          ) : null}
          <label>
            Upload a document{" "}
            <input
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              onChange={onFile}
              disabled={uploading}
            />
          </label>
          {uploading ? <p>Uploading…</p> : null}
        </div>
      ) : null}
      {error ? <p role="alert">{error}</p> : null}
    </div>
  )
}

/** What a current member can do about renewing (ILMDAS-547). */
function RenewalNote({ membership }: { membership: MyMembership }) {
  const { subscription, upcoming_subscription: upcoming, renewal } = membership
  if (!subscription) return null
  if (upcoming) {
    return (
      <p>
        You have renewed: your <strong>{upcoming.plan.name}</strong> plan starts on{" "}
        {formatDate(upcoming.starts_at)}.
      </p>
    )
  }
  if (renewal.can_renew) {
    return (
      <p>
        You can renew now. Your new period starts on {formatDate(subscription.ends_at)}, when this
        one ends.
      </p>
    )
  }
  return renewal.opens_at ? <p>You can renew from {formatDate(renewal.opens_at)}.</p> : null
}

function MyMembershipPanel({
  membership,
  onChanged,
  onRequest,
  requesting,
}: {
  membership: MyMembership
  onChanged: () => Promise<void>
  onRequest: (plan: Plan) => Promise<void>
  requesting: string | null
}) {
  const open = membership.requests.find(isOpenRequest)
  const latest = membership.requests[0]
  const { last_plan: lastPlan, last_ended_at: lastEndedAt } = membership.renewal

  return (
    <section aria-labelledby="my-membership-heading">
      <h2 id="my-membership-heading">My membership</h2>
      {membership.subscription && membership.member?.is_active_member === false ? (
        <p>
          Your membership on the <strong>{membership.subscription.plan.name}</strong> plan is{" "}
          {membership.member.status_name.toLowerCase()}, so member services are not available.
          Please contact the library.
        </p>
      ) : membership.subscription ? (
        <>
          <p>
            You are a member on the <strong>{membership.subscription.plan.name}</strong> plan until{" "}
            {formatDate(membership.subscription.ends_at)}.
          </p>
          {open ? (
            <OpenRequestPanel request={open} onChanged={onChanged} />
          ) : (
            <RenewalNote membership={membership} />
          )}
        </>
      ) : open ? (
        <OpenRequestPanel request={open} onChanged={onChanged} />
      ) : lastEndedAt ? (
        <div>
          {latest?.status === "rejected" ? (
            <p>Your last request was not approved: {latest.rejection_reason}</p>
          ) : null}
          <p>
            Your membership ended on {formatDate(lastEndedAt)}. Free books stay open to you.
            {lastPlan ? " Renew your plan, or choose a free plan below." : " Choose a plan below."}
          </p>
          {lastPlan ? (
            <button
              type="button"
              className="button button--dark"
              onClick={() => void onRequest(lastPlan)}
              disabled={!membership.renewal.can_renew || requesting !== null}
              aria-busy={requesting === lastPlan.slug}
            >
              {requesting === lastPlan.slug ? "Requesting…" : `Renew ${lastPlan.name}`}
            </button>
          ) : null}
        </div>
      ) : latest?.status === "rejected" ? (
        <p>
          Your last request was not approved: {latest.rejection_reason} You can request a plan again
          below.
        </p>
      ) : (
        <p>You don&apos;t have a membership yet. Choose a plan below.</p>
      )}
    </section>
  )
}

// Public plan list with the signed-in account's own membership (ILMDAS-553, ILMDAS-554).
export function MembershipPlans() {
  const { user, loading: authLoading } = useAuth()
  const [plans, setPlans] = useState<Plan[] | null>(null)
  const [membership, setMembership] = useState<MyMembership | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [requesting, setRequesting] = useState<string | null>(null)

  const loadMembership = useCallback(async () => {
    try {
      setMembership(await fetchMyMembership())
    } catch (caught) {
      setError(errorMessage(caught, "Could not load your membership."))
    }
  }, [])

  useEffect(() => {
    fetchPlans()
      .then(setPlans)
      .catch((caught) => setError(errorMessage(caught, "Could not load membership plans.")))
  }, [])

  useEffect(() => {
    if (authLoading) return
    if (user) {
      void loadMembership()
    } else {
      setMembership(null)
    }
  }, [authLoading, user, loadMembership])

  async function onRequest(plan: Plan) {
    setRequesting(plan.slug)
    setError(null)
    try {
      await requestPlan(plan.slug)
      await loadMembership()
    } catch (caught) {
      setError(errorMessage(caught, "Could not request this plan."))
    } finally {
      setRequesting(null)
    }
  }

  // The server says when a plan can be requested: a guest, a member whose plan ended,
  // or a current member in their renewal window, with no request in progress.
  const busy = membership !== null && !membership.renewal.can_renew
  const lastPlanSlug = membership?.renewal.last_plan?.slug
  // The plan they had first, then free plans, then the rest (ILMDAS-547).
  const orderedPlans =
    plans === null
      ? null
      : [...plans].sort(
          (a, b) =>
            Number(b.slug === lastPlanSlug) - Number(a.slug === lastPlanSlug) ||
            Number(b.is_free) - Number(a.is_free)
        )

  function buttonLabel(plan: Plan): string {
    if (requesting === plan.slug) return "Requesting…"
    if (plan.slug === lastPlanSlug) return "Renew this plan"
    if (plan.is_free) return plan.requires_documents ? "Request free plan" : "Start free plan"
    return "Request this plan"
  }

  return (
    <section className="simple-page">
      <h1>Membership</h1>
      <p>
        Free books are open to everyone. Members also read the members-only books in their
        plan&apos;s subjects, borrow items and use member-only services. Free plans without
        documents start at once; for other plans, pay at the library (if there is a fee) and staff
        will activate your membership.
      </p>

      {error ? <p role="alert">{error}</p> : null}

      {!authLoading && !user ? (
        <p>
          <Link href="/register">Create an account</Link> or{" "}
          <Link href="/login?next=/membership">sign in</Link> to request a membership.
        </p>
      ) : null}

      {user && membership ? (
        <MyMembershipPanel
          membership={membership}
          onChanged={loadMembership}
          onRequest={onRequest}
          requesting={requesting}
        />
      ) : null}

      <h2>Plans</h2>
      {plans === null && !error ? <p>Loading plans…</p> : null}
      {plans !== null && plans.length === 0 ? <p>No membership plans are available yet.</p> : null}
      {orderedPlans !== null && orderedPlans.length > 0 ? (
        <ul className="card-grid card-grid--three" aria-label="Membership plans">
          {orderedPlans.map((plan) => (
            <li key={plan.id} className="content-card">
              <h3>{plan.name}</h3>
              <p>
                <strong>{plan.is_free ? "Free" : plan.price_display}</strong> for{" "}
                {durationLabel(plan.duration_months)}
              </p>
              {plan.description ? <p>{plan.description}</p> : null}
              <ul>
                {plan.covered_subject_labels.length > 0 ? (
                  <li>Members-only books in: {plan.covered_subject_labels.join(", ")}</li>
                ) : null}
                <li>Borrow up to {plan.loan_limit} items at a time</li>
                {plan.restricted_archive_access ? (
                  <li>Access to restricted archive items</li>
                ) : null}
                {plan.requires_documents ? <li>Needs supporting documents</li> : null}
              </ul>
              {plan.benefits ? <p>{plan.benefits}</p> : null}
              {user ? (
                <button
                  type="button"
                  className="button button--dark"
                  onClick={() => void onRequest(plan)}
                  disabled={busy || requesting !== null}
                  aria-busy={requesting === plan.slug}
                >
                  {buttonLabel(plan)}
                </button>
              ) : (
                <Link className="button button--dark" href="/login?next=/membership">
                  Sign in to request
                </Link>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}
