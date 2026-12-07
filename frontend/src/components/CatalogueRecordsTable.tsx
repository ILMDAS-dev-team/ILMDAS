"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { Icon } from "@/components/Icon"
import { useLanguage } from "@/context/LanguageContext"
import {
  fetchResources,
  deleteResource,
  searchRecords,
  getUniquePublicationYears,
  type BibliographicRecord,
  type ResourceType,
  type ResourceStatus,
  type CatalogueFilters,
  RESOURCE_TYPE_LABELS,
} from "@/lib/catalogue"

type Column = {
  key: keyof BibliographicRecord | "actions"
  label: string
  sortable?: boolean
  width?: string
}

const COLUMNS: Column[] = [
  { key: "title", label: "Title", sortable: true },
  { key: "author", label: "Author / Contributor", sortable: true },
  { key: "resource_type", label: "Resource Type", sortable: true },
  { key: "isbn_issn", label: "ISBN / ISSN" },
  { key: "publisher", label: "Publisher" },
  { key: "publication_year", label: "Year", sortable: true },
  { key: "ddc_classification", label: "DDC", sortable: true },
  { key: "status", label: "Status", sortable: true },
  { key: "actions", label: "Actions", sortable: false },
]

export function CatalogueRecordsTable() {
  const { t } = useLanguage()
  const [records, setRecords] = useState<BibliographicRecord[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [filters, setFilters] = useState<CatalogueFilters>({
    search: "",
    sort_by: "updated_at",
    sort_order: "desc",
    page: 1,
    page_size: 20,
  })
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [showDeleteConfirm, setShowDeleteConfirm] = useState<number | null>(null)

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

  const publicationYears = useMemo(() => getUniquePublicationYears(records ?? []), [records])

  const result = useMemo(() => {
    if (!records) return { records: [], total: 0, page: 1, page_size: 20, total_pages: 1 }
    return searchRecords(records, filters)
  }, [records, filters])

  const handleSearch = useCallback((value: string) => {
    setFilters((prev) => ({ ...prev, search: value, page: 1 }))
  }, [])

  const handleFilterChange = useCallback(
    <K extends keyof CatalogueFilters>(key: K, value: CatalogueFilters[K]) => {
      setFilters((prev) => ({ ...prev, [key]: value, page: 1 }))
    },
    []
  )

  const handleSort = useCallback(
    (
      key:
        "title" | "author" | "publication_year" | "ddc_classification" | "created_at" | "updated_at"
    ) => {
      setFilters((prev) => ({
        ...prev,
        sort_by: key,
        sort_order: prev.sort_by === key && prev.sort_order === "asc" ? "desc" : "asc",
      }))
    },
    []
  )

  const handlePageChange = useCallback((page: number) => {
    setFilters((prev) => ({ ...prev, page }))
  }, [])

  const handleDelete = useCallback(async (id: number) => {
    setDeletingId(id)
    try {
      await deleteResource(id)
      setRecords((prev) => prev?.filter((r) => r.id !== id) ?? null)
      setShowDeleteConfirm(null)
    } catch (error) {
      console.error("Failed to delete record:", error)
    } finally {
      setDeletingId(null)
    }
  }, [])

  if (loading) {
    return (
      <div className="catalogue-table-loading">
        <div className="catalogue-skeleton-table">
          <div className="catalogue-skeleton-row catalogue-skeleton-header">
            {[1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => (
              <div key={i} className="catalogue-skeleton-cell" />
            ))}
          </div>
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="catalogue-skeleton-row">
              {[1, 2, 3, 4, 5, 6, 7, 8, 9].map((j) => (
                <div key={j} className="catalogue-skeleton-cell" />
              ))}
            </div>
          ))}
        </div>
      </div>
    )
  }

  const { records: displayedRecords, total, page, page_size, total_pages } = result

  return (
    <section className="catalogue-records-section" aria-labelledby="records-heading">
      <div className="catalogue-section-header">
        <div>
          <h2 id="records-heading">{t("catalogue.records.title")}</h2>
          <p>{t("catalogue.records.subtitle")}</p>
        </div>
        <button
          type="button"
          className="catalogue-btn catalogue-btn-primary"
          onClick={() => (window.location.href = "/staff/catalogue?view=create")}
        >
          <Icon name="book" width={16} height={16} />
          {t("catalogue.records.createNew")}
        </button>
      </div>

      <div className="catalogue-toolbar">
        <div className="catalogue-search-wrapper">
          <Icon name="search" width={18} height={18} className="catalogue-search-icon" />
          <input
            type="search"
            className="catalogue-search-input"
            placeholder={t("catalogue.records.searchPlaceholder")}
            value={filters.search ?? ""}
            onChange={(e) => handleSearch(e.target.value)}
            aria-label={t("catalogue.records.searchLabel")}
          />
        </div>

        <div className="catalogue-filters">
          <select
            className="catalogue-filter-select"
            value={filters.resource_type ?? ""}
            onChange={(e) =>
              handleFilterChange("resource_type", (e.target.value as ResourceType) || undefined)
            }
            aria-label={t("catalogue.records.filterType")}
          >
            <option value="">{t("catalogue.records.allTypes")}</option>
            <option value="book">{RESOURCE_TYPE_LABELS.book}</option>
            <option value="ebook">{RESOURCE_TYPE_LABELS.ebook}</option>
            <option value="journal">{RESOURCE_TYPE_LABELS.journal}</option>
            <option value="article">{RESOURCE_TYPE_LABELS.article}</option>
            <option value="audiobook">{RESOURCE_TYPE_LABELS.audiobook}</option>
            <option value="thesis">{RESOURCE_TYPE_LABELS.thesis}</option>
            <option value="report">{RESOURCE_TYPE_LABELS.report}</option>
            <option value="manuscript">{RESOURCE_TYPE_LABELS.manuscript}</option>
            <option value="map">{RESOURCE_TYPE_LABELS.map}</option>
            <option value="audiovisual">{RESOURCE_TYPE_LABELS.audiovisual}</option>
            <option value="digital_object">{RESOURCE_TYPE_LABELS.digital_object}</option>
            <option value="other">{RESOURCE_TYPE_LABELS.other}</option>
          </select>

          <select
            className="catalogue-filter-select"
            value={filters.publication_year ?? ""}
            onChange={(e) => handleFilterChange("publication_year", e.target.value || undefined)}
            aria-label={t("catalogue.records.filterYear")}
          >
            <option value="">{t("catalogue.records.allYears")}</option>
            {publicationYears.map((year) => (
              <option key={year} value={year}>
                {year}
              </option>
            ))}
          </select>

          <select
            className="catalogue-filter-select"
            value={filters.status ?? ""}
            onChange={(e) =>
              handleFilterChange("status", (e.target.value as ResourceStatus) || undefined)
            }
            aria-label={t("catalogue.records.filterStatus")}
          >
            <option value="">{t("catalogue.records.allStatuses")}</option>
            <option value="draft">{t("catalogue.status.draft")}</option>
            <option value="published">{t("catalogue.status.published")}</option>
            <option value="archived">{t("catalogue.status.archived")}</option>
          </select>
        </div>
      </div>

      <div className="catalogue-table-wrapper">
        {displayedRecords.length === 0 ? (
          <div className="catalogue-empty-state">
            <Icon name="book" width={48} height={48} className="catalogue-empty-icon" />
            <h3>
              {filters.search ? t("catalogue.records.noResults") : t("catalogue.records.noRecords")}
            </h3>
            <p>
              {filters.search
                ? t("catalogue.records.noResultsDesc")
                : t("catalogue.records.noRecordsDesc")}
            </p>
            {filters.search && (
              <button
                type="button"
                className="catalogue-btn catalogue-btn-outline"
                onClick={() => handleSearch("")}
              >
                {t("catalogue.records.clearSearch")}
              </button>
            )}
          </div>
        ) : (
          <>
            <table className="catalogue-table" role="grid">
              <thead>
                <tr>
                  {COLUMNS.map((col) => (
                    <th
                      key={col.key as string}
                      scope="col"
                      style={{ width: col.width }}
                      className={col.sortable ? "catalogue-th-sortable" : ""}
                      onClick={
                        col.sortable
                          ? () =>
                              handleSort(
                                col.key as
                                  | "title"
                                  | "author"
                                  | "publication_year"
                                  | "ddc_classification"
                                  | "created_at"
                                  | "updated_at"
                              )
                          : undefined
                      }
                      aria-sort={
                        col.sortable && filters.sort_by === col.key
                          ? filters.sort_order === "asc"
                            ? "ascending"
                            : "descending"
                          : undefined
                      }
                    >
                      <div className="catalogue-th-content">
                        <span>{col.label}</span>
                        {col.sortable && filters.sort_by === col.key && (
                          <Icon
                            name={filters.sort_order === "asc" ? "up" : "arrow"}
                            width={14}
                            height={14}
                            className="catalogue-sort-icon"
                          />
                        )}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {displayedRecords.map((record) => (
                  <tr key={record.id}>
                    <td className="catalogue-td-title">
                      <div className="catalogue-title-cell">
                        <strong>{record.title}</strong>
                        {record.subtitle && (
                          <span className="catalogue-subtitle">: {record.subtitle}</span>
                        )}
                      </div>
                    </td>
                    <td>
                      <div className="catalogue-author-cell">
                        <span>{record.author}</span>
                        {record.additional_contributors && (
                          <span className="catalogue-additional-contributors">et al.</span>
                        )}
                      </div>
                    </td>
                    <td>
                      <span className="catalogue-type-badge">{record.resource_type_label}</span>
                    </td>
                    <td>{record.isbn_issn ?? "—"}</td>
                    <td>{record.publisher ?? "—"}</td>
                    <td>{record.publication_year ?? "—"}</td>
                    <td>
                      <code className="catalogue-ddc-code">{record.ddc_classification ?? "—"}</code>
                      {record.ddc_description && (
                        <span className="catalogue-ddc-desc" title={record.ddc_description}>
                          {record.ddc_description.length > 30
                            ? record.ddc_description.substring(0, 30) + "…"
                            : record.ddc_description}
                        </span>
                      )}
                    </td>
                    <td>
                      <span className={`catalogue-status catalogue-status-${record.status}`}>
                        {record.status_label}
                      </span>
                    </td>
                    <td>
                      <div className="catalogue-actions">
                        <button
                          type="button"
                          className="catalogue-btn catalogue-btn-sm catalogue-btn-outline"
                          onClick={() =>
                            (window.location.href = `/staff/catalogue?view=detail&id=${record.id}`)
                          }
                          aria-label={`${t("catalogue.records.viewRecord")} ${record.title}`}
                        >
                          <Icon name="search" width={14} height={14} />
                        </button>
                        <button
                          type="button"
                          className="catalogue-btn catalogue-btn-sm catalogue-btn-outline"
                          onClick={() =>
                            (window.location.href = `/staff/catalogue?view=edit&id=${record.id}`)
                          }
                          aria-label={`${t("catalogue.records.editRecord")} ${record.title}`}
                        >
                          <Icon name="book" width={14} height={14} />
                        </button>
                        <button
                          type="button"
                          className="catalogue-btn catalogue-btn-sm catalogue-btn-danger"
                          onClick={() => setShowDeleteConfirm(record.id)}
                          disabled={deletingId === record.id}
                          aria-label={`${t("catalogue.records.deleteRecord")} ${record.title}`}
                        >
                          <Icon
                            name={deletingId === record.id ? "play" : "close"}
                            width={14}
                            height={14}
                          />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {total_pages > 1 && (
              <nav
                className="catalogue-pagination"
                aria-label={t("catalogue.records.paginationLabel")}
              >
                <button
                  type="button"
                  className="catalogue-btn catalogue-btn-sm catalogue-btn-outline"
                  onClick={() => handlePageChange(page - 1)}
                  disabled={page <= 1}
                  aria-label={t("catalogue.records.previousPage")}
                >
                  <Icon
                    name="arrow"
                    width={14}
                    height={14}
                    style={{ transform: "rotate(180deg)" }}
                  />
                </button>
                <span className="catalogue-pagination-info" aria-live="polite">
                  {t("catalogue.records.pageInfo")
                    .replace("{page}", String(page))
                    .replace("{totalPages}", String(total_pages))
                    .replace("{total}", String(total))
                    .replace("{start}", String((page - 1) * page_size + 1))
                    .replace("{end}", String(Math.min(page * page_size, total)))}
                </span>
                <button
                  type="button"
                  className="catalogue-btn catalogue-btn-sm catalogue-btn-outline"
                  onClick={() => handlePageChange(page + 1)}
                  disabled={page >= total_pages}
                  aria-label={t("catalogue.records.nextPage")}
                >
                  <Icon name="arrow" width={14} height={14} />
                </button>
              </nav>
            )}
          </>
        )}
      </div>

      {showDeleteConfirm && (
        <div className="catalogue-modal-overlay" onClick={() => setShowDeleteConfirm(null)}>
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
            <h2 id="delete-confirm-title">{t("catalogue.records.confirmDeleteTitle")}</h2>
            <p>{t("catalogue.records.confirmDeleteDesc")}</p>
            <p className="catalogue-modal-record-title">
              <strong>{displayedRecords.find((r) => r.id === showDeleteConfirm)?.title}</strong>
            </p>
            <div className="catalogue-modal-actions">
              <button
                type="button"
                className="catalogue-btn catalogue-btn-outline"
                onClick={() => setShowDeleteConfirm(null)}
              >
                {t("catalogue.records.cancel")}
              </button>
              <button
                type="button"
                className="catalogue-btn catalogue-btn-danger"
                onClick={() => handleDelete(showDeleteConfirm)}
                disabled={deletingId === showDeleteConfirm}
              >
                {deletingId === showDeleteConfirm
                  ? t("catalogue.records.deleting")
                  : t("catalogue.records.confirmDelete")}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
