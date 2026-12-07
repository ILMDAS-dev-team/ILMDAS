"use client"

import { useEffect, useState } from "react"
import Link from "next/link"
import { Icon } from "@/components/Icon"
import { useLanguage } from "@/context/LanguageContext"
import { fetchResource, deleteResource, type BibliographicRecord } from "@/lib/catalogue"

export function CatalogueRecordDetails({ recordId }: { recordId: number }) {
  const { t } = useLanguage()
  const [record, setRecord] = useState<BibliographicRecord | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false)

  useEffect(() => {
    async function load() {
      try {
        const data = await fetchResource(recordId)
        setRecord(data)
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load record.")
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [recordId])

  const handleDelete = async () => {
    if (!record) return
    setDeleting(true)
    try {
      await deleteResource(record.id)
      window.location.href = "/staff/catalogue?view=records"
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete record.")
    } finally {
      setDeleting(false)
      setShowDeleteConfirm(false)
    }
  }

  if (loading) {
    return (
      <div className="catalogue-detail-loading">
        <div className="catalogue-skeleton-detail">
          <div className="catalogue-skeleton-header" />
          <div className="catalogue-skeleton-grid">
            {[1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
              <div key={i} className="catalogue-skeleton-field" />
            ))}
          </div>
        </div>
      </div>
    )
  }

  if (error || !record) {
    return (
      <div className="catalogue-detail-error">
        <Icon name="book" width={48} height={48} className="catalogue-error-icon" />
        <h2>{t("catalogue.detail.notFound")}</h2>
        <p>{error ?? t("catalogue.detail.notFoundDesc")}</p>
        <Link href="/staff/catalogue?view=records" className="catalogue-btn catalogue-btn-primary">
          <Icon name="arrow" width={16} height={16} style={{ transform: "rotate(180deg)" }} />
          {t("catalogue.detail.backToList")}
        </Link>
      </div>
    )
  }

  const formatDateTime = (dateString: string | null) => {
    if (!dateString) return "—"
    const date = new Date(dateString)
    return isNaN(date.getTime()) ? dateString : date.toLocaleString()
  }

  return (
    <article className="catalogue-detail">
      <header className="catalogue-detail-header">
        <div className="catalogue-detail-breadcrumbs">
          <Link href="/staff/catalogue?view=dashboard" className="catalogue-breadcrumb">
            <Icon name="book" width={14} height={14} />
            {t("catalogue.dashboard.title")}
          </Link>
          <Icon name="arrow" width={14} height={14} className="catalogue-breadcrumb-sep" />
          <Link href="/staff/catalogue?view=records" className="catalogue-breadcrumb">
            {t("catalogue.records.title")}
          </Link>
          <Icon name="arrow" width={14} height={14} className="catalogue-breadcrumb-sep" />
          <span className="catalogue-breadcrumb-current" aria-current="page">
            {record.title}
          </span>
        </div>

        <div className="catalogue-detail-title-block">
          <div className="catalogue-detail-main">
            <h1>{record.title}</h1>
            {record.subtitle && <h2>{record.subtitle}</h2>}
            <div className="catalogue-detail-meta">
              <span className="catalogue-detail-author">{record.author}</span>
              {record.additional_contributors && (
                <>
                  <span className="catalogue-detail-sep">·</span>
                  <span className="catalogue-detail-contributors">
                    {record.additional_contributors}
                  </span>
                </>
              )}
              <span className="catalogue-detail-sep">·</span>
              <span className="catalogue-detail-type">{record.resource_type_label}</span>
              <span className="catalogue-detail-sep">·</span>
              <span className="catalogue-detail-year">{record.publication_year}</span>
            </div>
          </div>
          <div className="catalogue-detail-id-block">
            <code className="catalogue-detail-identifier">{record.identifier}</code>
            <span
              className={`catalogue-status catalogue-status-${record.status} catalogue-status-lg`}
            >
              {record.status_label}
            </span>
          </div>
        </div>

        <div className="catalogue-detail-actions">
          <Link
            href={`/staff/catalogue?view=edit&id=${record.id}`}
            className="catalogue-btn catalogue-btn-outline"
          >
            <Icon name="book" width={16} height={16} />
            {t("catalogue.detail.edit")}
          </Link>
          <Link
            href="/staff/catalogue?view=records"
            className="catalogue-btn catalogue-btn-outline"
          >
            <Icon name="arrow" width={16} height={16} style={{ transform: "rotate(180deg)" }} />
            {t("catalogue.detail.backToList")}
          </Link>
          <button
            type="button"
            className="catalogue-btn catalogue-btn-danger"
            onClick={() => setShowDeleteConfirm(true)}
            disabled={deleting}
          >
            <Icon name="close" width={16} height={16} />
            {t("catalogue.detail.delete")}
          </button>
        </div>
      </header>

      <div className="catalogue-detail-grid">
        <section className="catalogue-detail-main" aria-labelledby="biblio-heading">
          <h2 id="biblio-heading">{t("catalogue.detail.sections.bibliographic")}</h2>
          <dl className="catalogue-detail-dl">
            {record.isbn_issn && (
              <>
                <dt>{t("catalogue.detail.fields.isbnIssn")}</dt>
                <dd>{record.isbn_issn}</dd>
              </>
            )}
            {record.edition && (
              <>
                <dt>{t("catalogue.detail.fields.edition")}</dt>
                <dd>{record.edition}</dd>
              </>
            )}
            {record.publisher && (
              <>
                <dt>{t("catalogue.detail.fields.publisher")}</dt>
                <dd>{record.publisher}</dd>
              </>
            )}
            {record.place_of_publication && (
              <>
                <dt>{t("catalogue.detail.fields.placeOfPublication")}</dt>
                <dd>{record.place_of_publication}</dd>
              </>
            )}
            <dt>{t("catalogue.detail.fields.language")}</dt>
            <dd>{record.language_label}</dd>
            {record.number_of_pages && (
              <>
                <dt>{t("catalogue.detail.fields.pages")}</dt>
                <dd>
                  {record.number_of_pages} {t("catalogue.detail.fields.pagesSuffix")}
                </dd>
              </>
            )}
            {record.physical_format && (
              <>
                <dt>{t("catalogue.detail.fields.format")}</dt>
                <dd>{record.physical_format}</dd>
              </>
            )}
            {record.dimensions && (
              <>
                <dt>{t("catalogue.detail.fields.dimensions")}</dt>
                <dd>{record.dimensions}</dd>
              </>
            )}
            {record.illustrations && (
              <>
                <dt>{t("catalogue.detail.fields.illustrations")}</dt>
                <dd>{record.illustrations}</dd>
              </>
            )}
            {record.accompanying_materials && (
              <>
                <dt>{t("catalogue.detail.fields.accompanyingMaterials")}</dt>
                <dd>{record.accompanying_materials}</dd>
              </>
            )}
          </dl>
        </section>

        <aside
          className="catalogue-detail-sidebar"
          aria-label={t("catalogue.detail.sections.classificationAndManagement")}
        >
          <section
            className="catalogue-info-card catalogue-info-green"
            aria-labelledby="classification-heading"
          >
            <h2 id="classification-heading">{t("catalogue.detail.sections.classification")}</h2>
            {record.ddc_classification && (
              <div className="catalogue-detail-ddc">
                <code className="catalogue-detail-ddc-code">{record.ddc_classification}</code>
                {record.ddc_description && (
                  <p className="catalogue-detail-ddc-desc">{record.ddc_description}</p>
                )}
              </div>
            )}
            {!record.ddc_classification && (
              <p className="catalogue-empty">{t("catalogue.detail.noClassification")}</p>
            )}
          </section>

          <section className="catalogue-info-card" aria-labelledby="access-heading">
            <h2 id="access-heading">{t("catalogue.detail.sections.access")}</h2>
            <dl className="catalogue-detail-dl catalogue-detail-dl-compact">
              <dt>{t("catalogue.detail.fields.accessLevel")}</dt>
              <dd>
                <span className="catalogue-access-badge">{record.access_level_label}</span>
              </dd>
            </dl>
          </section>

          <section className="catalogue-info-card" aria-labelledby="management-heading">
            <h2 id="management-heading">{t("catalogue.detail.sections.recordManagement")}</h2>
            <dl className="catalogue-detail-dl catalogue-detail-dl-compact">
              <dt>{t("catalogue.detail.fields.createdBy")}</dt>
              <dd>{record.created_by_name ?? t("catalogue.detail.unknown")}</dd>
              <dt>{t("catalogue.detail.fields.createdAt")}</dt>
              <dd>{formatDateTime(record.created_at)}</dd>
              <dt>{t("catalogue.detail.fields.updatedAt")}</dt>
              <dd>{formatDateTime(record.updated_at)}</dd>
              {record.published_at && (
                <>
                  <dt>{t("catalogue.detail.fields.publishedAt")}</dt>
                  <dd>{formatDateTime(record.published_at)}</dd>
                </>
              )}
            </dl>
          </section>
        </aside>
      </div>

      {record.abstract_description && (
        <section className="catalogue-detail-section" aria-labelledby="abstract-heading">
          <h2 id="abstract-heading">{t("catalogue.detail.sections.abstract")}</h2>
          <div className="catalogue-detail-prose">{record.abstract_description}</div>
        </section>
      )}

      {record.notes && (
        <section className="catalogue-detail-section" aria-labelledby="notes-heading">
          <h2 id="notes-heading">{t("catalogue.detail.sections.notes")}</h2>
          <div className="catalogue-detail-prose">{record.notes}</div>
        </section>
      )}

      {record.keywords && (
        <section className="catalogue-detail-section" aria-labelledby="keywords-heading">
          <h2 id="keywords-heading">{t("catalogue.detail.sections.keywords")}</h2>
          <div className="catalogue-keywords">
            {record.keywords.split(",").map((kw, i) => (
              <span key={i} className="catalogue-keyword">
                {kw.trim()}
              </span>
            ))}
          </div>
        </section>
      )}

      {showDeleteConfirm && (
        <div className="catalogue-modal-overlay" onClick={() => setShowDeleteConfirm(false)}>
          <div
            className="catalogue-modal catalogue-modal-confirm"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-labelledby="delete-confirm-title"
          >
            <div className="catalogue-modal-icon catalogue-modal-danger" aria-hidden="true">
              <Icon name="close" width={24} height={24} />
            </div>
            <h2 id="delete-confirm-title">{t("catalogue.detail.confirmDeleteTitle")}</h2>
            <p>{t("catalogue.detail.confirmDeleteDesc")}</p>
            <p className="catalogue-modal-record-title">
              <strong>{record.title}</strong>
            </p>
            <div className="catalogue-modal-actions">
              <button
                type="button"
                className="catalogue-btn catalogue-btn-outline"
                onClick={() => setShowDeleteConfirm(false)}
              >
                {t("catalogue.detail.cancel")}
              </button>
              <button
                type="button"
                className="catalogue-btn catalogue-btn-danger"
                onClick={handleDelete}
                disabled={deleting}
              >
                {deleting ? t("catalogue.detail.deleting") : t("catalogue.detail.confirmDelete")}
              </button>
            </div>
          </div>
        </div>
      )}
    </article>
  )
}
