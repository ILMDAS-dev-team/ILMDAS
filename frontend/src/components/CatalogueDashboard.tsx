"use client"

import { useEffect, useState } from "react"
import Link from "next/link"
import { Icon } from "@/components/Icon"
import { useLanguage } from "@/context/LanguageContext"
import { fetchResources, type BibliographicRecord } from "@/lib/catalogue"

type StatCardProps = {
  title: string
  value: number
  icon: string
  color: string
  bgColor: string
  href?: string
}

function StatCard({ title, value, icon, color, bgColor, href }: StatCardProps) {
  return (
    <article
      className="catalogue-stat-card"
      style={{ "--stat-color": color, "--stat-bg": bgColor } as React.CSSProperties}
    >
      {href ? (
        <Link href={href} className="catalogue-stat-link">
          <div className="catalogue-stat-icon">
            <Icon name={icon} width={24} height={24} />
          </div>
          <div className="catalogue-stat-content">
            <p className="catalogue-stat-value">{value.toLocaleString()}</p>
            <p className="catalogue-stat-label">{title}</p>
          </div>
        </Link>
      ) : (
        <>
          <div className="catalogue-stat-icon">
            <Icon name={icon} width={24} height={24} />
          </div>
          <div className="catalogue-stat-content">
            <p className="catalogue-stat-value">{value.toLocaleString()}</p>
            <p className="catalogue-stat-label">{title}</p>
          </div>
        </>
      )}
    </article>
  )
}

type RecentRecordCardProps = {
  record: BibliographicRecord
  onClick: () => void
}

function RecentRecordCard({ record, onClick }: RecentRecordCardProps) {
  return (
    <article
      className="catalogue-recent-card"
      onClick={onClick}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === "Enter" && onClick()}
    >
      <div className="catalogue-recent-main">
        <h4 className="catalogue-recent-title">{record.title}</h4>
        <p className="catalogue-recent-author">{record.author}</p>
        <div className="catalogue-recent-meta">
          <span className="catalogue-recent-type">{record.resource_type_label}</span>
          <span className="catalogue-recent-year">{record.publication_year}</span>
        </div>
      </div>
      <div className="catalogue-recent-side">
        <code className="catalogue-recent-id">{record.identifier}</code>
        <span className={`catalogue-status catalogue-status-${record.status}`}>
          {record.status_label}
        </span>
      </div>
    </article>
  )
}

export function CatalogueDashboard() {
  const { t } = useLanguage()
  const [records, setRecords] = useState<BibliographicRecord[] | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const data = await fetchResources()
        setRecords(data)
      } catch {
        setRecords([])
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [])

  if (loading) {
    return (
      <div className="catalogue-dashboard-loading">
        <div className="catalogue-skeleton-grid">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="catalogue-skeleton-card" />
          ))}
        </div>
        <div className="catalogue-skeleton-grid catalogue-skeleton-grid--recent">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="catalogue-skeleton-recent" />
          ))}
        </div>
      </div>
    )
  }

  const totalRecords = records?.length ?? 0
  const books = records?.filter((r) => r.resource_type === "book").length ?? 0
  const journals = records?.filter((r) => r.resource_type === "journal").length ?? 0
  const digitalResources =
    records?.filter((r) =>
      ["ebook", "audiobook", "digital_object", "audiovisual"].includes(r.resource_type)
    ).length ?? 0

  const now = new Date()
  const thirtyDaysAgo = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000)
  const recentlyAdded = records?.filter((r) => new Date(r.created_at) >= thirtyDaysAgo).length ?? 0

  const sortedByCreated = [...(records ?? [])].sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  )
  const sortedByUpdated = [...(records ?? [])].sort(
    (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
  )

  const recentAdded = sortedByCreated.slice(0, 5)
  const recentUpdated = sortedByUpdated.slice(0, 5)

  return (
    <div className="catalogue-dashboard">
      <header className="catalogue-dashboard-header">
        <div>
          <h1>{t("catalogue.dashboard.title")}</h1>
          <p>{t("catalogue.dashboard.subtitle")}</p>
        </div>
        <Link
          href="/staff/catalogue?view=records"
          className="catalogue-btn catalogue-btn-primary catalogue-dashboard-action"
        >
          <Icon name="arrow" width={16} height={16} />
          {t("catalogue.dashboard.browseCatalogue")}
        </Link>
      </header>

      <section className="catalogue-stats-grid" aria-labelledby="stats-heading">
        <h2 id="stats-heading" className="visually-hidden">
          {t("catalogue.dashboard.statsHeading")}
        </h2>
        <StatCard
          title={t("catalogue.dashboard.totalRecords")}
          value={totalRecords}
          icon="book"
          color="var(--staff-green)"
          bgColor="var(--staff-green-soft)"
          href="/staff/catalogue?view=records"
        />
        <StatCard
          title={t("catalogue.dashboard.books")}
          value={books}
          icon="book"
          color="#3b82f6"
          bgColor="#dbeafe"
          href="/staff/catalogue?view=records&type=book"
        />
        <StatCard
          title={t("catalogue.dashboard.journals")}
          value={journals}
          icon="archive"
          color="#8b5cf6"
          bgColor="#ede9fe"
          href="/staff/catalogue?view=records&type=journal"
        />
        <StatCard
          title={t("catalogue.dashboard.digitalResources")}
          value={digitalResources}
          icon="digital"
          color="#f59e0b"
          bgColor="#fef3c7"
          href="/staff/catalogue?view=records&type=digital"
        />
        <StatCard
          title={t("catalogue.dashboard.recentlyAdded")}
          value={recentlyAdded}
          icon="play"
          color="#ec4899"
          bgColor="#fce7f3"
        />
      </section>

      <div className="catalogue-dashboard-grid">
        <section className="catalogue-dashboard-section" aria-labelledby="recent-added-heading">
          <div className="catalogue-dashboard-section-header">
            <h2 id="recent-added-heading">{t("catalogue.dashboard.recentlyAddedRecords")}</h2>
            <Link href="/staff/catalogue?view=records&sort=created_at" className="catalogue-link">
              {t("catalogue.dashboard.viewAll")}
              <Icon name="arrow" width={14} height={14} />
            </Link>
          </div>
          {recentAdded.length > 0 ? (
            <div className="catalogue-recent-list">
              {recentAdded.map((record) => (
                <RecentRecordCard
                  key={record.id}
                  record={record}
                  onClick={() => {
                    window.location.href = `/staff/catalogue?view=detail&id=${record.id}`
                  }}
                />
              ))}
            </div>
          ) : (
            <p className="catalogue-empty">{t("catalogue.dashboard.noRecentRecords")}</p>
          )}
        </section>

        <section className="catalogue-dashboard-section" aria-labelledby="recent-updated-heading">
          <div className="catalogue-dashboard-section-header">
            <h2 id="recent-updated-heading">{t("catalogue.dashboard.recentlyUpdatedRecords")}</h2>
            <Link href="/staff/catalogue?view=records&sort=updated_at" className="catalogue-link">
              {t("catalogue.dashboard.viewAll")}
              <Icon name="arrow" width={14} height={14} />
            </Link>
          </div>
          {recentUpdated.length > 0 ? (
            <div className="catalogue-recent-list">
              {recentUpdated.map((record) => (
                <RecentRecordCard
                  key={record.id}
                  record={record}
                  onClick={() => {
                    window.location.href = `/staff/catalogue?view=detail&id=${record.id}`
                  }}
                />
              ))}
            </div>
          ) : (
            <p className="catalogue-empty">{t("catalogue.dashboard.noRecentRecords")}</p>
          )}
        </section>
      </div>

      <div className="catalogue-dashboard-actions">
        <Link
          href="/staff/catalogue?view=create"
          className="catalogue-btn catalogue-btn-primary catalogue-btn-lg"
        >
          <Icon name="book" width={20} height={20} />
          {t("catalogue.dashboard.createNewRecord")}
        </Link>
        <Link
          href="/staff/catalogue?view=records"
          className="catalogue-btn catalogue-btn-outline catalogue-btn-lg"
        >
          <Icon name="search" width={20} height={20} />
          {t("catalogue.dashboard.browseCatalogue")}
        </Link>
      </div>
    </div>
  )
}
