"use client"

import { useCallback, useEffect, useId, useState } from "react"
import Link from "next/link"
import { StaffIcon } from "@/components/StaffIcon"
import { errorMessage } from "@/lib/apiErrors"
import { PROJECT_ORGANISATION } from "@/lib/brand"
import { fetchStaffDashboard, type DashboardFormatKey, type StaffDashboard } from "@/lib/dashboard"

const numberFormatter = new Intl.NumberFormat("en")

function formatNumber(value: number): string {
  return numberFormatter.format(value)
}

const statDefinitions: {
  key: DashboardFormatKey
  label: string
  description: string
  icon: string
  primary?: boolean
}[] = [
  {
    key: "books",
    label: "Total books",
    description: "E-books and books in the collection",
    icon: "book",
    primary: true,
  },
  {
    key: "video",
    label: "Total videos",
    description: "Talks, films & conversations",
    icon: "video",
  },
  {
    key: "audio",
    label: "Total audio",
    description: "Oral histories & recordings",
    icon: "audio",
  },
  {
    key: "journals",
    label: "Total journals",
    description: "Research & publications",
    icon: "journal",
  },
]

const exploreLinks = [
  {
    title: "Read e-books",
    description: "Find your next digital read.",
    href: "/catalogue?format=books",
    icon: "book",
  },
  {
    title: "Watch videos",
    description: "Discover talks and cultural films.",
    href: "/catalogue?format=video",
    icon: "video",
  },
  {
    title: "Listen to audio",
    description: "Explore voices and oral histories.",
    href: "/catalogue?format=audio",
    icon: "audio",
  },
]

const collectionLinks: Record<DashboardFormatKey, { href: string; cta: string }> = {
  books: { href: "/catalogue?format=books", cta: "Browse e-books" },
  video: { href: "/catalogue?format=video", cta: "Browse videos" },
  audio: { href: "/catalogue?format=audio", cta: "Browse audio" },
  journals: { href: "/catalogue?format=journals", cta: "Browse journals" },
  archives: { href: "/catalogue?format=archives", cta: "Browse archives" },
}

const formatIcons: Record<DashboardFormatKey, string> = {
  books: "book",
  video: "video",
  audio: "audio",
  journals: "journal",
  archives: "archive",
}

const collectionTones = ["green", "gold", "sage", "light-sage", "sage"]
const membershipTones = ["#1b5e4c", "#c99f45", "#98b5a8", "#dbe4e1", "#6d9e8a", "#cbd5e1"]

const chart = {
  width: 560,
  height: 220,
  left: 40,
  right: 16,
  top: 18,
  bottom: 30,
}

/** A readable axis step, so live totals never produce fractional tick labels. */
function niceStep(value: number): number {
  if (!Number.isFinite(value) || value <= 0) return 1
  const exponent = Math.floor(Math.log10(value))
  const fraction = value / 10 ** exponent
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10
  return nice * 10 ** exponent
}

function formatUpdatedAt(value: string): string {
  const updated = new Date(value)
  if (Number.isNaN(updated.getTime())) return "just now"
  return updated.toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  })
}

function Sparkline({ values }: { values: number[] }) {
  const width = 100
  const height = 30
  const max = Math.max(...values, 1)
  const step = width / Math.max(values.length - 1, 1)
  const points = values
    .map((value, index) => `${index * step},${height - (value / max) * (height - 4) - 2}`)
    .join(" ")

  return (
    <svg className="ldash-sparkline" viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" />
    </svg>
  )
}

export function LibraryDashboard() {
  const [data, setData] = useState<StaffDashboard | null>(null)
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(true)
  // React ids contain colons; strip them so the SVG paint reference is unambiguous.
  const gradientId = `ldash-loans-${useId().replace(/:/g, "")}`

  const loadDashboard = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      setData(await fetchStaffDashboard())
    } catch (requestError) {
      setError(errorMessage(requestError, "Could not load the library dashboard."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadDashboard()
  }, [loadDashboard])

  const header = (
    <div className="ldash-page-header">
      <div>
        <h1 id="library-dashboard-title">Library dashboard</h1>
        <p>Discover the knowledge in your digital collection.</p>
      </div>
    </div>
  )

  if (loading && !data) {
    return (
      <section className="library-dashboard" aria-labelledby="library-dashboard-title">
        {header}
        <div className="ldash-state" role="status">
          <span className="ldash-loader" aria-hidden="true" />
          <strong>Loading live library data</strong>
          <span>Reading the latest catalogue and membership totals.</span>
        </div>
      </section>
    )
  }

  if (error && !data) {
    return (
      <section className="library-dashboard" aria-labelledby="library-dashboard-title">
        {header}
        <div className="ldash-state ldash-state--error" role="alert">
          <strong>The dashboard could not be loaded</strong>
          <span>{error}</span>
          <button type="button" className="ldash-retry" onClick={() => void loadDashboard()}>
            Try again
          </button>
        </div>
      </section>
    )
  }

  if (!data) {
    return null
  }

  const formatByKey = (key: DashboardFormatKey) =>
    data.catalogue.formats.find((item) => item.key === key)
  const countFor = (key: DashboardFormatKey) => formatByKey(key)?.count ?? 0
  const currentMonth = data.catalogue.monthly[data.catalogue.monthly.length - 1]
  const formats = data.catalogue.formats
  const maxFormatCount = Math.max(...formats.map((item) => item.count), 1)
  const collection = formats.map((item, index) => ({
    ...item,
    percent: Math.round((item.count / maxFormatCount) * 100),
    tone: collectionTones[index % collectionTones.length],
  }))

  const stats = statDefinitions.map((stat) => ({
    ...stat,
    value: countFor(stat.key),
    trend: `${currentMonth?.[stat.key] ?? 0} added this month`,
    sparkline: data.catalogue.monthly.map((month) => month[stat.key]),
  }))

  const membershipTotal = data.membership.total
  const activeMemberLabel = `${formatNumber(data.membership.active)} active ${
    data.membership.active === 1 ? "member" : "members"
  }`
  const membershipMix = data.membership.statuses.map((status, index) => ({
    ...status,
    percent: membershipTotal > 0 ? (status.count / membershipTotal) * 100 : 0,
    tone: membershipTones[index % membershipTones.length],
  }))
  let membershipCursor = 0
  const donutStops = membershipMix
    .filter((item) => item.count > 0)
    .map((item) => {
      const start = membershipCursor
      membershipCursor += item.percent
      return `${item.tone} ${start}% ${membershipCursor}%`
    })
  const donutBackground = donutStops.length
    ? `conic-gradient(${donutStops.join(", ")})`
    : "conic-gradient(#e2e8f0 0% 100%)"

  const loanMonths = data.circulation.monthly
  const loanRawMax = Math.max(...loanMonths.map((item) => Math.max(item.loans, item.previous)), 0)
  const loanStep = niceStep(Math.max(loanRawMax / 4, 1))
  const chartMax = loanStep * 4
  const yTicks = [0, loanStep, loanStep * 2, loanStep * 3, loanStep * 4]
  const innerWidth = chart.width - chart.left - chart.right
  const innerHeight = chart.height - chart.top - chart.bottom
  const point = (item: (typeof loanMonths)[number], index: number, value: number) => ({
    ...item,
    x: chart.left + (index * innerWidth) / Math.max(loanMonths.length - 1, 1),
    y: chart.top + innerHeight - (value / chartMax) * innerHeight,
  })
  const loanPoints = loanMonths.map((item, index) => point(item, index, item.loans))
  const previousPoints = loanMonths.map((item, index) => point(item, index, item.previous))
  const loanLine = loanPoints
    .map((item, index) => `${index === 0 ? "M" : "L"}${item.x},${item.y}`)
    .join(" ")
  const previousLine = previousPoints
    .map((item, index) => `${index === 0 ? "M" : "L"}${item.x},${item.y}`)
    .join(" ")
  const loanArea = loanPoints.length
    ? `${loanLine} L${loanPoints[loanPoints.length - 1].x},${
        chart.height - chart.bottom
      } L${loanPoints[0].x},${chart.height - chart.bottom} Z`
    : ""
  const latestLoan = loanMonths[loanMonths.length - 1]
  const hasLoanActivity = data.circulation.recorded

  const registeredBooks = data.catalogue.monthly
  const registeredMax = Math.max(...registeredBooks.map((item) => item.books), 1)
  const registeredTotal = data.catalogue.books_added_last_six_months

  const healthItems = [
    {
      label: "Items on loan",
      value: data.circulation.loans,
      percent: data.catalogue.total
        ? Math.min(100, Math.round((data.circulation.loans / data.catalogue.total) * 100))
        : 0,
      tone: "green",
      note: hasLoanActivity ? "Active loans" : "No loan records yet",
    },
    {
      label: "Overdue",
      value: data.circulation.overdue,
      percent: data.circulation.loans
        ? Math.min(100, Math.round((data.circulation.overdue / data.circulation.loans) * 100))
        : 0,
      tone: "gold",
      note: hasLoanActivity ? "Needs follow-up" : "No loan records yet",
    },
    {
      label: "Holds ready",
      value: data.circulation.holds,
      percent: 0,
      tone: "sage",
      note: hasLoanActivity ? "Awaiting pickup" : "No loan records yet",
    },
  ]

  return (
    <section className="library-dashboard" aria-labelledby="library-dashboard-title">
      {header}

      <section className="ldash-stats" aria-label="Collection totals">
        {stats.map((card) => (
          <article
            key={card.label}
            className={`ldash-stat${card.primary ? " ldash-stat--primary" : ""}`}
          >
            <div className="ldash-stat-head">
              <span className="ldash-stat-icon">
                <StaffIcon name={card.icon} />
              </span>
              <span className="ldash-trend">
                <StaffIcon name="trend" />
                {card.trend}
              </span>
            </div>
            <p className="ldash-stat-label">{card.label}</p>
            <p className="ldash-stat-value">{formatNumber(card.value)}</p>
            <p className="ldash-stat-desc">{card.description}</p>
            <Sparkline values={card.sparkline} />
          </article>
        ))}
      </section>

      <section className="ldash-middle" aria-label="Collection overview and quick links">
        <article className="ldash-card">
          <div className="ldash-card-split">
            <div>
              <h2>Collection overview</h2>
              <p className="ldash-card-sub">A live snapshot of your digital library by format.</p>
            </div>
            <div className="ldash-total">
              <strong>{formatNumber(data.catalogue.total)}</strong>
              <span>total resources</span>
            </div>
          </div>

          <div className="ldash-progress-list">
            {collection.map((item) => (
              <div key={item.key} className="ldash-progress-item">
                <div className="ldash-progress-labels">
                  <span>{item.label}</span>
                  <strong>{formatNumber(item.count)}</strong>
                </div>
                <div className="ldash-track">
                  <div
                    className={`ldash-fill ldash-fill--${item.tone}`}
                    style={{ width: `${item.percent}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </article>

        <article className="ldash-card ldash-explore">
          <h2>Explore the library</h2>
          <div className="ldash-explore-links">
            {exploreLinks.map((link) => (
              <Link key={link.href} className="ldash-explore-link" href={link.href}>
                <span className="ldash-explore-icon">
                  <StaffIcon name={link.icon} />
                </span>
                <span>
                  <span className="ldash-explore-title">
                    {link.title} <span aria-hidden="true">→</span>
                  </span>
                  <span className="ldash-explore-sub">{link.description}</span>
                </span>
              </Link>
            ))}
          </div>
        </article>
      </section>

      <section className="ldash-analytics" aria-labelledby="ldash-activity-title">
        <div className="ldash-section-heading">
          <div>
            <span className="ldash-kicker">Library pulse</span>
            <h2 id="ldash-activity-title">Loans, registrations & membership</h2>
          </div>
          <span className="ldash-section-meta">Live data · {activeMemberLabel}</span>
        </div>

        <div className="ldash-analytics-grid">
          <article className="ldash-card ldash-chart-card">
            <div className="ldash-chart-header">
              <div>
                <h3>Loans over the last six months</h3>
                <p className="ldash-card-sub">Monthly circulation across every collection.</p>
              </div>
              <span className="ldash-chart-badge">
                {hasLoanActivity ? `${formatNumber(data.circulation.loans)} total` : "Not started"}
              </span>
            </div>

            {hasLoanActivity ? (
              <svg
                className="ldash-chart"
                viewBox={`0 0 ${chart.width} ${chart.height}`}
                role="img"
                aria-label={`Loans per month: ${loanMonths
                  .map((item) => `${item.label} ${item.loans}`)
                  .join(", ")}`}
              >
                <defs>
                  <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#2f8c72" stopOpacity="0.32" />
                    <stop offset="100%" stopColor="#2f8c72" stopOpacity="0.02" />
                  </linearGradient>
                </defs>
                {yTicks.map((tick) => {
                  const y = chart.top + innerHeight - (tick / chartMax) * innerHeight
                  return (
                    <g key={tick}>
                      <line
                        x1={chart.left}
                        y1={y}
                        x2={chart.width - chart.right}
                        y2={y}
                        stroke="#edf2f0"
                        strokeWidth="1"
                      />
                      <text x={chart.left - 10} y={y + 4} textAnchor="end" className="ldash-axis">
                        {tick}
                      </text>
                    </g>
                  )
                })}
                <path d={loanArea} fill={`url(#${gradientId})`} />
                <path
                  d={previousLine}
                  fill="none"
                  stroke="#cbd5e1"
                  strokeWidth="1.8"
                  strokeDasharray="5 5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <path
                  d={loanLine}
                  fill="none"
                  stroke="#1b5e4c"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                {loanPoints.map((item) => (
                  <g key={item.month}>
                    <circle
                      cx={item.x}
                      cy={item.y}
                      r="4.5"
                      fill="#fff"
                      stroke="#1b5e4c"
                      strokeWidth="2.5"
                    />
                    <text
                      x={item.x}
                      y={chart.height - 8}
                      textAnchor="middle"
                      className="ldash-axis"
                    >
                      {item.label}
                    </text>
                  </g>
                ))}
              </svg>
            ) : (
              <div className="ldash-chart-empty" role="status">
                <StaffIcon name="circulation" />
                <strong>No loans recorded yet</strong>
                <span>Loan activity will appear here once circulation starts.</span>
              </div>
            )}

            <div className="ldash-chart-footer">
              <div>
                <span className="ldash-chart-stat">
                  {formatNumber(hasLoanActivity ? (latestLoan?.loans ?? 0) : 0)}
                </span>
                <span className="ldash-chart-caption">
                  {hasLoanActivity
                    ? `loans in ${latestLoan?.label ?? "the latest month"}`
                    : "no loan records"}
                </span>
              </div>
              <div className="ldash-chart-legend">
                <span>
                  <span className="ldash-dot ldash-dot--green" /> Loans
                </span>
                <span>
                  <span className="ldash-dot ldash-dot--light" /> Previous period
                </span>
              </div>
            </div>
          </article>

          <article className="ldash-card ldash-membership">
            <div className="ldash-chart-header">
              <div>
                <h3>Membership mix</h3>
                <p className="ldash-card-sub">Member accounts by current status.</p>
              </div>
            </div>

            <div className="ldash-donut-wrap">
              <div
                className="ldash-donut"
                style={{ background: donutBackground }}
                role="img"
                aria-label={`Membership mix: ${membershipMix
                  .map((item) => `${item.count} ${item.label.toLowerCase()}`)
                  .join(", ")}`}
              >
                <div className="ldash-donut-center">
                  <strong>{formatNumber(membershipTotal)}</strong>
                  <span>members</span>
                </div>
              </div>
            </div>

            <ul className="ldash-membership-list">
              {membershipMix.map((item) => (
                <li key={item.code}>
                  <span className="ldash-membership-label">
                    <span className="ldash-dot" style={{ background: item.tone }} /> {item.label}
                  </span>
                  <strong>{formatNumber(item.count)}</strong>
                </li>
              ))}
            </ul>
          </article>
        </div>

        <div className="ldash-mini-grid">
          <article className="ldash-card ldash-mini">
            <div className="ldash-mini-head">
              <div>
                <h3>Registered books</h3>
                <p className="ldash-mini-value">{formatNumber(registeredTotal)}</p>
                <p className="ldash-mini-note">New titles added in the last six months</p>
              </div>
              <span className="ldash-mini-icon">
                <StaffIcon name="book" />
              </span>
            </div>
            <div
              className="ldash-bars"
              role="img"
              aria-label={`Registered books per month: ${registeredBooks
                .map((item) => `${item.label} ${item.books}`)
                .join(", ")}`}
            >
              {registeredBooks.map((item) => (
                <div key={item.month} className="ldash-bar-col">
                  <div className="ldash-bar-track">
                    <span
                      className="ldash-bar"
                      style={{ height: `${(item.books / registeredMax) * 100}%` }}
                    />
                  </div>
                  <span className="ldash-bar-label">{item.label}</span>
                </div>
              ))}
            </div>
          </article>

          <article className="ldash-card ldash-mini">
            <div className="ldash-mini-head">
              <div>
                <h3>Circulation health</h3>
                <p className="ldash-mini-value">{formatNumber(data.circulation.loans)}</p>
                <p className="ldash-mini-note">
                  {hasLoanActivity ? "Items currently on loan" : "Loan tracking is not active yet"}
                </p>
              </div>
              <span className="ldash-mini-icon">
                <StaffIcon name="circulation" />
              </span>
            </div>
            <ul className="ldash-health-list">
              {healthItems.map((item) => (
                <li key={item.label}>
                  <div className="ldash-health-labels">
                    <span>{item.label}</span>
                    <strong>{formatNumber(item.value)}</strong>
                  </div>
                  <div className="ldash-meter-track">
                    <span
                      className={`ldash-meter-fill ldash-fill--${item.tone}`}
                      style={{ width: `${item.percent}%` }}
                    />
                  </div>
                  <span className="ldash-health-note">{item.note}</span>
                </li>
              ))}
            </ul>
          </article>
        </div>
      </section>

      <section className="ldash-card ldash-table-card" aria-labelledby="ldash-collections-title">
        <h2 id="ldash-collections-title">Your collections</h2>
        <p className="ldash-card-sub">Jump straight into a format or scan the live totals.</p>

        <div className="ldash-table-wrap">
          <table className="ldash-table">
            <caption className="visually-hidden">Resources by format</caption>
            <thead>
              <tr>
                <th scope="col">Format</th>
                <th scope="col">Resources</th>
                <th scope="col" className="ldash-right">
                  Explore
                </th>
              </tr>
            </thead>
            <tbody>
              {formats.map((item) => {
                const link = collectionLinks[item.key]
                return (
                  <tr key={item.key}>
                    <td>
                      <span className="ldash-format">
                        <span className="ldash-format-icon">
                          <StaffIcon name={formatIcons[item.key]} />
                        </span>
                        {item.label}
                      </span>
                    </td>
                    <td>{formatNumber(item.count)}</td>
                    <td className="ldash-right">
                      <Link href={link.href}>
                        {link.cta} <span aria-hidden="true">→</span>
                      </Link>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>

      <footer className="ldash-footer">
        <div>ILMDAS / {PROJECT_ORGANISATION}</div>
        <div className="ldash-live">
          <span className="ldash-live-dot" aria-hidden="true" />
          Live data · Updated {formatUpdatedAt(data.generated_at)}
        </div>
      </footer>
    </section>
  )
}
