"use client"

import Link from "next/link"
import { useEffect, useMemo, useRef, useState } from "react"
import { errorMessage } from "@/lib/apiErrors"
import { fetchPlans, type Plan as BackendPlan } from "@/lib/membership"

type PlanFeature = {
  text: string
  subtext?: string
}

type PlanCardModel = {
  id: number
  name: string
  slug: string
  currency: string
  price: string
  amount: string
  period: string
  billingInfo: string
  popular: boolean
  isFree: boolean
  features: PlanFeature[]
}

function formatNumber(raw: string, decimals: number): string {
  const numeric = Number(raw)
  if (!Number.isFinite(numeric)) return raw
  return numeric.toLocaleString("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
}

function durationPeriod(months: number): { period: string; billingInfo: string } {
  if (months === 12) {
    return { period: "/yearly", billingInfo: "Billed yearly" }
  }
  if (months === 1) {
    return { period: "/monthly", billingInfo: "Billed monthly" }
  }
  return { period: `/${months} months`, billingInfo: `Billed every ${months} months` }
}

// Plans may be priced in ETB or USD. Compare them in one currency so the badge
// goes to the most expensive plan by value, not by the raw number.
const USD_TO_ETB_RATE = 130

function priceInEtb(plan: BackendPlan): number {
  if (plan.is_free) return 0
  const amount = Number(plan.price)
  if (!Number.isFinite(amount)) return 0
  return plan.currency === "USD" ? amount * USD_TO_ETB_RATE : amount
}

function highestEtbPlanSlug(plans: BackendPlan[]): string | null {
  const paid = plans.filter((plan) => !plan.is_free)
  if (paid.length === 0) return null

  return paid.reduce((best, plan) => (priceInEtb(plan) > priceInEtb(best) ? plan : best)).slug
}

function toPlanCardModel(plan: BackendPlan, popular: boolean): PlanCardModel {
  const { period, billingInfo } = durationPeriod(plan.duration_months)
  const features: PlanFeature[] = [
    {
      text: `Borrow up to ${plan.loan_limit} ${plan.loan_limit === 1 ? "item" : "items"} at a time`,
    },
  ]

  if (plan.covered_subject_labels.length > 0) {
    features.push({
      text: `Members-only books in: ${plan.covered_subject_labels.join(", ")}`,
    })
  }
  if (plan.restricted_archive_access) {
    features.push({ text: "Access to restricted archive items" })
  }
  if (plan.requires_documents) {
    features.push({ text: "Needs supporting documents" })
  }
  if (plan.benefits) {
    for (const line of plan.benefits
      .split(/\r?\n/)
      .map((item) => item.trim())
      .filter(Boolean)) {
      features.push({ text: line })
    }
  }

  return {
    id: plan.id,
    name: plan.name,
    slug: plan.slug,
    currency: plan.currency,
    price: plan.is_free ? "0" : formatNumber(plan.price, 0),
    amount: formatNumber(plan.price, 2),
    period,
    billingInfo: plan.is_free ? "Free plan" : billingInfo,
    popular,
    isFree: plan.is_free,
    features,
  }
}

const PAYMENT_METHODS = ["telebirr", "CBE Birr", "M-PESA"] as const
type PaymentMethod = (typeof PAYMENT_METHODS)[number]

function CheckIcon() {
  return (
    <svg className="plan-check-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z" />
    </svg>
  )
}

function PaymentModal({ plan, onClose }: { plan: PlanCardModel; onClose: () => void }) {
  const [method, setMethod] = useState<PaymentMethod>("CBE Birr")
  const shellRef = useRef<HTMLDivElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const previousFocus = document.activeElement as HTMLElement | null
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = "hidden"
    closeRef.current?.focus()

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose()
        return
      }
      if (event.key !== "Tab" || !shellRef.current) return

      const focusable = Array.from(
        shellRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])'
        )
      )
      if (focusable.length === 0) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]

      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener("keydown", onKeyDown)
    return () => {
      document.removeEventListener("keydown", onKeyDown)
      document.body.style.overflow = previousOverflow
      previousFocus?.focus()
    }
  }, [onClose])

  return (
    <div className="payment-overlay">
      <div ref={shellRef} className="payment-shell">
        <p className="payment-page-title">ILMDAS &middot; Pay membership fee</p>

        <button
          ref={closeRef}
          type="button"
          className="payment-close"
          aria-label="Close payment dialog"
          onClick={onClose}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>

        <div
          className="payment-modal"
          role="dialog"
          aria-modal="true"
          aria-label={`Pay membership fee for the ${plan.name} plan`}
        >
          <div className="payment-sidebar">
            <div className="payment-chapa-header">
              <h2>Chapa</h2>
              <p>Select your payment method here</p>
            </div>

            <nav className="payment-nav" aria-label="Payment categories">
              <div className="payment-nav-item payment-nav-item--active">
                <span className="payment-nav-icon" aria-hidden="true">
                  <svg viewBox="0 0 24 24">
                    <rect x="2" y="5" width="20" height="14" rx="2" />
                    <line x1="2" y1="10" x2="22" y2="10" />
                  </svg>
                </span>
                <span>Wallets</span>
                <svg className="payment-nav-chevron" viewBox="0 0 24 24" aria-hidden="true">
                  <polyline points="9 18 15 12 9 6" />
                </svg>
              </div>

              <div className="payment-nav-item">
                <span className="payment-nav-icon" aria-hidden="true">
                  <svg viewBox="0 0 24 24">
                    <circle cx="12" cy="12" r="10" />
                    <line x1="2" y1="12" x2="22" y2="12" />
                    <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
                  </svg>
                </span>
                <span>
                  International
                  <br />
                  Payments
                </span>
                <svg className="payment-nav-chevron" viewBox="0 0 24 24" aria-hidden="true">
                  <polyline points="9 18 15 12 9 6" />
                </svg>
              </div>
            </nav>
          </div>

          <div className="payment-content">
            <div className="payment-content-header">
              <div className="payment-brand">
                <div className="payment-brand-logo" aria-hidden="true">
                  <svg viewBox="0 0 24 24">
                    <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
                    <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
                  </svg>
                </div>
                <h3>
                  Subscription for
                  <br />
                  IQQO digital library
                </h3>
              </div>
              <span className="payment-language">EN &or;</span>
            </div>

            <p className="payment-subtitle">Subscription payment for {plan.name}</p>

            <div className="payment-methods" role="group" aria-label="Payment method">
              {PAYMENT_METHODS.map((name) => (
                <button
                  key={name}
                  type="button"
                  className={`payment-method${method === name ? " payment-method--active" : ""}`}
                  aria-pressed={method === name}
                  onClick={() => setMethod(name)}
                >
                  {name}
                </button>
              ))}
            </div>

            <div className="payment-input-group">
              <label htmlFor="payment-phone">Phone Number</label>
              <div className="payment-input-wrapper">
                <input id="payment-phone" type="tel" value="09********" readOnly />
                <svg className="payment-check-icon" viewBox="0 0 24 24" aria-hidden="true">
                  <polyline points="20 6 9 17 4 12" />
                </svg>
              </div>
            </div>

            <button type="button" className="payment-pay">
              Pay {plan.currency} {plan.amount}
            </button>
          </div>
        </div>

        <div className="payment-footer">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
            <path d="M7 11V7a5 5 0 0 1 10 0v4" />
          </svg>
          Secured By Chapa
        </div>
      </div>
    </div>
  )
}

function planFromSearch(plans: PlanCardModel[]): PlanCardModel | null {
  if (typeof window === "undefined") return null
  const requested = new URLSearchParams(window.location.search).get("plan")
  if (!requested) return null
  return plans.find((plan) => plan.slug === requested.toLowerCase()) ?? null
}

/** Public plan comparison with the Chapa-style payment step, backed by /api/v1/membership/plans/. */
export function MembershipPlanSelection() {
  const [rawPlans, setRawPlans] = useState<BackendPlan[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [selectedPlan, setSelectedPlan] = useState<PlanCardModel | null>(null)

  const plans = useMemo(() => {
    if (!Array.isArray(rawPlans)) return []
    const popularSlug = rawPlans.length > 1 ? highestEtbPlanSlug(rawPlans) : null
    return rawPlans.map((plan) => toPlanCardModel(plan, plan.slug === popularSlug))
  }, [rawPlans])

  useEffect(() => {
    let active = true
    fetchPlans()
      .then((data) => {
        if (!active) return
        setRawPlans(Array.isArray(data) ? data : [])
      })
      .catch((caught) => {
        if (!active) return
        setError(errorMessage(caught, "Could not load membership plans."))
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (plans.length === 0) return
    setSelectedPlan(planFromSearch(plans))
  }, [plans])

  function openPayment(plan: PlanCardModel) {
    setSelectedPlan(plan)
    const url = new URL(window.location.href)
    url.searchParams.set("plan", plan.slug)
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`)
  }

  function closePayment() {
    setSelectedPlan(null)
    if (window.location.search) {
      const url = new URL(window.location.href)
      url.searchParams.delete("plan")
      window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`)
    }
  }

  return (
    <div className="plan-selection">
      <header className="plan-hero">
        <h1 className="plan-hero-title">Choose Your Membership Plan</h1>
        <p>Select a subscription plan to access all member features of IQQO digital library</p>
      </header>

      {error ? (
        <p role="alert" className="membership-alert">
          {error}
        </p>
      ) : null}

      {rawPlans === null && !error ? <p>Loading plans…</p> : null}

      {rawPlans !== null && plans.length === 0 ? (
        <p>No membership plans are available yet.</p>
      ) : null}

      {plans.length > 0 ? (
        <section className="plan-cards" aria-label="Membership plans">
          {plans.map((plan) => (
            <div
              key={plan.slug}
              className={`plan-card${plan.popular ? " plan-card--popular" : ""}`}
              aria-labelledby={`plan-${plan.slug}-name`}
            >
              {plan.popular ? <div className="plan-badge">MOST POPULAR</div> : null}

              <div className="plan-card-header">
                <h2 id={`plan-${plan.slug}-name`} className="plan-name">
                  {plan.name}
                </h2>
                <div className="plan-price-wrapper">
                  <span className="plan-currency">{plan.currency}</span>
                  <span className="plan-price">{plan.price}</span>
                  <span className="plan-period">{plan.period}</span>
                </div>
                <p className="plan-billing-info">{plan.billingInfo}</p>
              </div>

              <div className="plan-card-divider" />

              <ul className="plan-features">
                {plan.features.map((feature) => (
                  <li key={feature.text}>
                    <CheckIcon />
                    <span>
                      {feature.text}
                      {feature.subtext ? (
                        <>
                          <br />
                          <span className="plan-feature-subtext">{feature.subtext}</span>
                        </>
                      ) : null}
                    </span>
                  </li>
                ))}
              </ul>

              <button
                type="button"
                className={`plan-button${plan.popular ? " plan-button--solid" : ""}`}
                onClick={() => openPayment(plan)}
              >
                Subscribe Now
              </button>
            </div>
          ))}
        </section>
      ) : null}

      <div className="plan-back">
        <Link className="plan-back-button" href="/login">
          <svg className="plan-arrow-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <path d="M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.41-1.41L7.83 13H20v-2z" />
          </svg>
          Back to Login
        </Link>
      </div>

      {selectedPlan ? <PaymentModal plan={selectedPlan} onClose={closePayment} /> : null}
    </div>
  )
}
