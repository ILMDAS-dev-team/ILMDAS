"use client"

import Link from "next/link"
import { ChangeEvent, useCallback, useEffect, useMemo, useState } from "react"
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
import { startPayment, type MemberPayment } from "@/lib/payments"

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

function RequestProgress({ status }: { status: MembershipRequest["status"] }) {
  const step = status === "awaiting_payment" ? 2 : status === "awaiting_approval" ? 3 : 4
  const steps = ["Requested", "Payment", "Staff review", "Active"]

  return (
    <ol className="membership-stepper" aria-label="Request progress">
      {steps.map((label, index) => {
        const number = index + 1
        const state = number < step ? "done" : number === step ? "current" : "upcoming"
        return (
          <li key={label} className={`membership-step membership-step--${state}`}>
            <span className="membership-step-dot" aria-hidden="true">
              {number < step ? "✓" : number}
            </span>
            <span className="membership-step-label">{label}</span>
          </li>
        )
      })}
    </ol>
  )
}

/**
 * Pay a request online (ILMDAS-63). The server sets the amount; the member sees it before
 * leaving for the provider's page, where any card details are entered.
 */
function PayOnline({ requestId }: { requestId: number }) {
  const [payment, setPayment] = useState<MemberPayment | null>(null)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function start() {
    setStarting(true)
    setError(null)
    try {
      setPayment(await startPayment("membership_request", requestId))
    } catch (caught) {
      setError(errorMessage(caught, "Online payment could not be started."))
    } finally {
      setStarting(false)
    }
  }

  return (
    <div className="membership-upload-box">
      {payment ? (
        <>
          <p className="membership-upload-note">
            You will pay{" "}
            <strong>
              {payment.currency} {payment.amount}
            </strong>{" "}
            on {payment.provider_label}&apos;s secure page. ILMDAS never asks for your card details.
            Reference: {payment.local_reference}.
          </p>
          <a
            className="button button--dark membership-cta-btn"
            href={payment.checkout_url}
            rel="noopener noreferrer"
          >
            Continue to {payment.provider_label}
          </a>
        </>
      ) : (
        <>
          <p className="membership-upload-note">Or pay online with Chapa.</p>
          <button
            type="button"
            className="button button--dark membership-cta-btn"
            onClick={start}
            disabled={starting}
          >
            {starting ? "Starting…" : "Pay online"}
          </button>
        </>
      )}
      {error ? (
        <p className="membership-alert" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  )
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
    <div className="membership-open-request">
      <div className="membership-open-request-top">
        <p>
          You requested the <strong>{request.plan.name}</strong> plan ({request.currency}{" "}
          {request.amount}). Status:{" "}
          <strong className={`membership-badge membership-badge--${request.status}`}>
            {REQUEST_STATUS_LABELS[request.status]}
          </strong>
          .
        </p>
        <RequestProgress status={request.status} />
      </div>

      {request.status === "awaiting_payment" ? (
        <>
          <p className="membership-status-hint">
            Pay at the library desk. Staff will record the payment and review your request.
          </p>
          <PayOnline requestId={request.id} />
        </>
      ) : null}
      {request.status === "awaiting_approval" ? (
        <p className="membership-status-hint">
          Your payment is recorded. Staff will review your request soon.
        </p>
      ) : null}

      {request.plan.requires_documents ? (
        <div className="membership-upload-box">
          <p className="membership-upload-note">
            This plan needs supporting documents, such as an ID card (PDF, JPEG or PNG).
          </p>
          {request.documents.length > 0 ? (
            <ul className="membership-doc-list" aria-label="Uploaded documents">
              {request.documents.map((document) => (
                <li key={document.id} className="membership-doc-pill">
                  <span aria-hidden="true">📄</span> {document.original_name}
                </li>
              ))}
            </ul>
          ) : null}
          <label className="membership-file-label">
            <span>Upload a document</span>
            <input
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              onChange={onFile}
              disabled={uploading}
            />
          </label>
          {uploading ? <p className="membership-uploading">Uploading…</p> : null}
        </div>
      ) : null}
      {error ? (
        <p className="membership-alert" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  )
}

/** What a current member can do about renewing (ILMDAS-547). */
function RenewalNote({ membership }: { membership: MyMembership }) {
  const { subscription, upcoming_subscription: upcoming, renewal } = membership
  if (!subscription) return null
  if (upcoming) {
    return (
      <p className="membership-status-hint membership-status-hint--good">
        You have renewed: your <strong>{upcoming.plan.name}</strong> plan starts on{" "}
        {formatDate(upcoming.starts_at)}.
      </p>
    )
  }
  if (renewal.can_renew) {
    return (
      <p className="membership-status-hint membership-status-hint--warn">
        You can renew now. Your new period starts on {formatDate(subscription.ends_at)}, when this
        one ends.
      </p>
    )
  }
  return renewal.opens_at ? (
    <p className="membership-status-hint">You can renew from {formatDate(renewal.opens_at)}.</p>
  ) : null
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

  const statusTone =
    membership.subscription && membership.member?.is_active_member === false
      ? "suspended"
      : membership.subscription
        ? "active"
        : open
          ? "pending"
          : "neutral"

  return (
    <section
      className={`membership-status-card membership-status-card--${statusTone}`}
      aria-labelledby="my-membership-heading"
    >
      <div className="membership-status-header">
        <h2 id="my-membership-heading">My membership</h2>
        {membership.subscription && membership.member?.is_active_member !== false ? (
          <span className="membership-pill membership-pill--active">Active member</span>
        ) : null}
      </div>

      {membership.subscription && membership.member?.is_active_member === false ? (
        <p className="membership-status-copy">
          Your membership on the <strong>{membership.subscription.plan.name}</strong> plan is{" "}
          {membership.member.status_name.toLowerCase()}, so member services are not available.
          Please contact the library.
        </p>
      ) : membership.subscription ? (
        <>
          <p className="membership-status-copy">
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
        <div className="membership-ended-box">
          {latest?.status === "rejected" ? (
            <p className="membership-alert">
              Your last request was not approved: {latest.rejection_reason}
            </p>
          ) : null}
          <p className="membership-status-copy">
            Your membership ended on {formatDate(lastEndedAt)}. Free books stay open to you.
            {lastPlan ? " Renew your plan, or choose a free plan below." : " Choose a plan below."}
          </p>
          {lastPlan ? (
            <button
              type="button"
              className="button button--dark membership-cta-btn"
              onClick={() => void onRequest(lastPlan)}
              disabled={!membership.renewal.can_renew || requesting !== null}
              aria-busy={requesting === lastPlan.slug}
            >
              {requesting === lastPlan.slug ? "Requesting…" : `Renew ${lastPlan.name}`}
            </button>
          ) : null}
        </div>
      ) : latest?.status === "rejected" ? (
        <p className="membership-alert">
          Your last request was not approved: {latest.rejection_reason} You can request a plan again
          below.
        </p>
      ) : (
        <p className="membership-status-copy">
          You don&apos;t have a membership yet. Choose a plan below.
        </p>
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
  const [filter, setFilter] = useState<string>("all")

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
  const currentPlanSlug = membership?.subscription?.plan.slug

  // The plan they had first, then free plans, then the rest (ILMDAS-547).
  const orderedPlans = useMemo(
    () =>
      plans === null
        ? null
        : [...plans].sort(
            (a, b) =>
              Number(b.slug === lastPlanSlug) - Number(a.slug === lastPlanSlug) ||
              Number(b.is_free) - Number(a.is_free)
          ),
    [plans, lastPlanSlug]
  )

  const categories = useMemo(() => {
    if (!orderedPlans) return []
    const seen = new Map<string, string>()
    for (const plan of orderedPlans) {
      if (plan.category && plan.category_name && !seen.has(plan.category)) {
        seen.set(plan.category, plan.category_name)
      }
    }
    return Array.from(seen.entries()).map(([code, name]) => ({ code, name }))
  }, [orderedPlans])

  const filteredPlans = useMemo(() => {
    if (!orderedPlans) return null
    if (filter === "all") return orderedPlans
    if (filter === "free") return orderedPlans.filter((plan) => plan.is_free)
    if (filter === "paid") return orderedPlans.filter((plan) => !plan.is_free)
    return orderedPlans.filter((plan) => plan.category === filter)
  }, [orderedPlans, filter])

  function buttonLabel(plan: Plan): string {
    if (requesting === plan.slug) return "Requesting…"
    if (plan.slug === lastPlanSlug) return "Renew this plan"
    if (plan.is_free) return plan.requires_documents ? "Request free plan" : "Start free plan"
    return "Request this plan"
  }

  return (
    <article className="membership-page">
      <header className="membership-hero">
        <div className="membership-hero-inner">
          <span className="membership-hero-badge">IQQO &amp; ILMDAS Membership</span>
          <h1>Membership</h1>
          <p className="membership-hero-lead">
            Free books are open to everyone. Members also read the members-only books in their
            plan&apos;s subjects, borrow items and use member-only services. Free plans without
            documents start at once; for other plans, pay at the library (if there is a fee) and
            staff will activate your membership.
          </p>

          <div className="membership-highlights" aria-label="How membership works">
            <div className="membership-highlight-item">
              <span className="membership-highlight-num">01</span>
              <div>
                <strong>Choose your plan</strong>
                <span>Pick a free or paid tier tailored to your reading needs.</span>
              </div>
            </div>
            <div className="membership-highlight-item">
              <span className="membership-highlight-num">02</span>
              <div>
                <strong>Verify &amp; settle</strong>
                <span>Upload required ID or pay at the library desk if applicable.</span>
              </div>
            </div>
            <div className="membership-highlight-item">
              <span className="membership-highlight-num">03</span>
              <div>
                <strong>Read &amp; borrow</strong>
                <span>Unlock covered subjects, loans, and archive access.</span>
              </div>
            </div>
          </div>

          {!authLoading && !user ? (
            <div className="membership-guest-banner">
              <p>
                <Link className="membership-guest-link" href="/register">
                  Create an account
                </Link>{" "}
                or{" "}
                <Link className="membership-guest-link" href="/login?next=/plans">
                  sign in
                </Link>{" "}
                to request a membership.
              </p>
            </div>
          ) : null}
        </div>
      </header>

      <div className="membership-body">
        {error ? (
          <p className="membership-alert membership-alert--global" role="alert">
            {error}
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

        <section className="membership-plans-section" aria-labelledby="membership-plans-heading">
          <div className="membership-plans-toolbar">
            <div>
              <h2 id="membership-plans-heading">Plans</h2>
              {filteredPlans ? (
                <p className="membership-plans-count">
                  Showing {filteredPlans.length} of {orderedPlans?.length ?? 0} plans
                </p>
              ) : null}
            </div>

            {orderedPlans && orderedPlans.length > 1 ? (
              <div
                className="membership-filter-bar"
                role="group"
                aria-label="Filter membership plans"
              >
                <button
                  type="button"
                  className={`membership-filter-pill${filter === "all" ? " is-active" : ""}`}
                  onClick={() => setFilter("all")}
                  aria-pressed={filter === "all"}
                >
                  All plans
                </button>
                {orderedPlans.some((p) => p.is_free) ? (
                  <button
                    type="button"
                    className={`membership-filter-pill${filter === "free" ? " is-active" : ""}`}
                    onClick={() => setFilter("free")}
                    aria-pressed={filter === "free"}
                  >
                    Free
                  </button>
                ) : null}
                {orderedPlans.some((p) => !p.is_free) ? (
                  <button
                    type="button"
                    className={`membership-filter-pill${filter === "paid" ? " is-active" : ""}`}
                    onClick={() => setFilter("paid")}
                    aria-pressed={filter === "paid"}
                  >
                    Paid
                  </button>
                ) : null}
                {categories.length > 1
                  ? categories.map((cat) => (
                      <button
                        key={cat.code}
                        type="button"
                        className={`membership-filter-pill${filter === cat.code ? " is-active" : ""}`}
                        onClick={() => setFilter(cat.code)}
                        aria-pressed={filter === cat.code}
                      >
                        {cat.name}
                      </button>
                    ))
                  : null}
              </div>
            ) : null}
          </div>

          {plans === null && !error ? (
            <div className="membership-loading-state">
              <p>Loading plans…</p>
              <div className="membership-skeleton-grid" aria-hidden="true">
                <div className="membership-skeleton-card" />
                <div className="membership-skeleton-card" />
                <div className="membership-skeleton-card" />
              </div>
            </div>
          ) : null}

          {plans !== null && plans.length === 0 ? (
            <p className="membership-empty">No membership plans are available yet.</p>
          ) : null}

          {filteredPlans !== null &&
          filteredPlans.length === 0 &&
          orderedPlans &&
          orderedPlans.length > 0 ? (
            <div className="membership-empty">
              <p>No plans match this filter.</p>
              <button
                type="button"
                className="membership-filter-pill is-active"
                onClick={() => setFilter("all")}
              >
                Show all plans
              </button>
            </div>
          ) : null}

          {filteredPlans !== null && filteredPlans.length > 0 ? (
            <ul className="membership-plans-grid" aria-label="Membership plans">
              {filteredPlans.map((plan) => {
                const isPrevious = plan.slug === lastPlanSlug
                const isCurrent = plan.slug === currentPlanSlug
                const cardClass = [
                  "membership-plan-card",
                  plan.is_free ? "membership-plan-card--free" : "",
                  isPrevious ? "membership-plan-card--featured" : "",
                  isCurrent ? "membership-plan-card--current" : "",
                ]
                  .filter(Boolean)
                  .join(" ")

                return (
                  <li key={plan.id} className={cardClass}>
                    <div className="membership-plan-top">
                      <div className="membership-plan-badges">
                        {plan.category_name ? (
                          <span className="membership-plan-category">{plan.category_name}</span>
                        ) : null}
                        {isCurrent ? (
                          <span className="membership-plan-tag membership-plan-tag--current">
                            Current plan
                          </span>
                        ) : isPrevious ? (
                          <span className="membership-plan-tag membership-plan-tag--featured">
                            Previous plan
                          </span>
                        ) : plan.is_free ? (
                          <span className="membership-plan-tag membership-plan-tag--free">
                            Instant start
                          </span>
                        ) : null}
                      </div>

                      <h3>{plan.name}</h3>

                      <p className="membership-plan-price">
                        <strong>{plan.is_free ? "Free" : plan.price_display}</strong>{" "}
                        <span className="membership-plan-duration">
                          for {durationLabel(plan.duration_months)}
                        </span>
                      </p>

                      {plan.description ? (
                        <p className="membership-plan-desc">{plan.description}</p>
                      ) : null}
                    </div>

                    <ul className="membership-plan-features">
                      {plan.covered_subject_labels.length > 0 ? (
                        <li>Members-only books in: {plan.covered_subject_labels.join(", ")}</li>
                      ) : null}
                      <li>Borrow up to {plan.loan_limit} items at a time</li>
                      {plan.restricted_archive_access ? (
                        <li>Access to restricted archive items</li>
                      ) : null}
                      {plan.requires_documents ? <li>Needs supporting documents</li> : null}
                    </ul>

                    {plan.benefits ? (
                      <p className="membership-plan-benefits">{plan.benefits}</p>
                    ) : null}

                    <div className="membership-plan-action">
                      {user ? (
                        <button
                          type="button"
                          className="button button--dark membership-cta-btn"
                          onClick={() => void onRequest(plan)}
                          disabled={busy || requesting !== null}
                          aria-busy={requesting === plan.slug}
                        >
                          {buttonLabel(plan)}
                        </button>
                      ) : (
                        <Link
                          className="button button--dark membership-cta-btn"
                          href="/login?next=/plans"
                        >
                          Sign in to request
                        </Link>
                      )}
                    </div>
                  </li>
                )
              })}
            </ul>
          ) : null}
        </section>
      </div>
    </article>
  )
}
