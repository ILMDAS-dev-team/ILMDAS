"use client"

import { useEffect, useState } from "react"
import { SearchBar } from "@/components/SearchBar"
import { ResourceCard } from "@/components/ResourceCard"
import { SectionHeading } from "@/components/SectionHeading"
import { Icon } from "@/components/Icon"
import { useLanguage } from "@/context/LanguageContext"
import { apiFetch } from "@/lib/api"
import type { CatalogueResource } from "@/lib/website"

type PublicResource = {
  id: number
  identifier: string
  title: string
  subtitle?: string
  creator: string
  resource_type: string
  resource_type_label: string
  edition?: string
  publication_date: string
  publisher?: string
  place_of_publication?: string
  isbn_issn?: string
  language: string
  language_label: string
  number_of_pages?: string
  physical_format?: string
  dimensions?: string
  illustrations?: string
  accompanying_materials?: string
  ddc_classification?: string
  ddc_description?: string
  abstract_description?: string
  thumbnail_path: string
  detail_path: string
  published_at: string | null
}

type PaginatedResponse = {
  results: PublicResource[]
  count: number
  page: number
  page_size: number
  total_pages: number
}

type Filters = {
  search?: string
  resource_type?: string
  publication_year?: string
  sort_by?: string
  sort_order?: "asc" | "desc"
  page?: number
  page_size?: number
}

const DEFAULT_PAGE_SIZE = 20

export function CatalogueLanding() {
  const { t } = useLanguage()
  const [resources, setResources] = useState<CatalogueResource[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [filters, setFilters] = useState<Filters>({
    page: 1,
    page_size: DEFAULT_PAGE_SIZE,
  })

  const fetchResources = async (params: Filters) => {
    setLoading(true)
    setError(null)
    try {
      const searchParams = new URLSearchParams()
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== "") {
          searchParams.set(key, String(value))
        }
      })
      const { response } = await apiFetch(
        `/api/v1/catalogue/public/resources/?${searchParams.toString()}`
      )
      if (!response.ok) {
        throw new Error(`Failed to fetch resources: ${response.status}`)
      }
      const data = (await response.json()) as PaginatedResponse
      const mapped: CatalogueResource[] = data.results.map((r) => ({
        id: r.id,
        identifier: r.identifier,
        title: r.title,
        subtitle: r.subtitle,
        creator: r.creator,
        resourceType: r.resource_type,
        resourceTypeLabel: r.resource_type_label,
        edition: r.edition,
        publicationDate: r.publication_date,
        publisher: r.publisher,
        placeOfPublication: r.place_of_publication,
        isbnIssn: r.isbn_issn,
        language: r.language,
        languageLabel: r.language_label,
        numberOfPages: r.number_of_pages,
        physicalFormat: r.physical_format,
        dimensions: r.dimensions,
        illustrations: r.illustrations,
        accompanyingMaterials: r.accompanying_materials,
        ddcClassification: r.ddc_classification,
        ddcDescription: r.ddc_description,
        abstractDescription: r.abstract_description,
        thumbnailPath: r.thumbnail_path,
        detailPath: r.detail_path,
        publishedAt: r.published_at,
      }))
      setResources(mapped)
      setTotal(data.count)
      setPage(data.page)
      setTotalPages(data.total_pages)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load catalogue")
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchResources(filters)
  }, [filters])

  const handleSearch = (query: string) => {
    setFilters((prev) => ({ ...prev, search: query || undefined, page: 1 }))
  }

  const handleFilterChange = (key: keyof Filters, value: string) => {
    setFilters((prev) => ({ ...prev, [key]: value || undefined, page: 1 }))
  }

  const handlePageChange = (newPage: number) => {
    if (newPage >= 1 && newPage <= totalPages) {
      setFilters((prev) => ({ ...prev, page: newPage }))
    }
  }

  const handleSortChange = (sortBy: string) => {
    setFilters((prev) => ({
      ...prev,
      sort_by: sortBy,
      sort_order: prev.sort_by === sortBy && prev.sort_order === "asc" ? "desc" : "asc",
      page: 1,
    }))
  }

  const resourceTypes = [
    { value: "", label: t("catalogue.records.allTypes") },
    { value: "ebook", label: "E-book" },
    { value: "book", label: "Book" },
    { value: "audiobook", label: "Audiobook" },
    { value: "journal", label: "Journal" },
    { value: "article", label: "Article" },
    { value: "thesis", label: "Thesis" },
    { value: "report", label: "Report" },
    { value: "manuscript", label: "Manuscript" },
    { value: "map", label: "Map" },
    { value: "audiovisual", label: "Audiovisual" },
    { value: "digital_object", label: "Digital object" },
    { value: "other", label: "Other" },
  ]

  const sortOptions = [
    { value: "title", label: t("catalogue.records.sortByTitle") || "Title" },
    {
      value: "publication_date",
      label: t("catalogue.records.sortByPublicationDate") || "Publication date",
    },
    { value: "created_at", label: t("catalogue.records.sortByCreatedAt") || "Date added" },
    {
      value: "ddc_classification",
      label: t("catalogue.records.sortByDDC") || "DDC Classification",
    },
    { value: "creator", label: t("catalogue.records.sortByAuthor") || "Author" },
  ]

  if (loading && resources.length === 0) {
    return (
      <section className="simple-page">
        <h1>{t("nav.catalogue")}</h1>
        <p>{t("catalogue.description")}</p>
        <div className="catalogue-loading">Loading catalogue…</div>
      </section>
    )
  }

  return (
    <section className="simple-page">
      <header className="catalogue-header">
        <h1>{t("nav.catalogue")}</h1>
        <p>{t("catalogue.description")}</p>
      </header>

      <div className="catalogue-toolbar">
        <SearchBar
          label={t("catalogue.searchLabel")}
          placeholder={t("hero.searchPlaceholder")}
          buttonLabel={t("hero.searchButton")}
          variant="section"
          onSearch={handleSearch}
        />

        <div className="catalogue-filters">
          <select
            value={filters.resource_type || ""}
            onChange={(e) => handleFilterChange("resource_type", e.target.value)}
            className="catalogue-filter-select"
            aria-label={t("catalogue.records.filterType")}
          >
            {resourceTypes.map((type) => (
              <option key={type.value} value={type.value}>
                {type.label}
              </option>
            ))}
          </select>

          <select
            value={filters.publication_year || ""}
            onChange={(e) => handleFilterChange("publication_year", e.target.value)}
            className="catalogue-filter-select"
            aria-label={t("catalogue.records.filterYear")}
          >
            <option value="">{t("catalogue.records.allYears")}</option>
            {Array.from({ length: 10 }, (_, i) => new Date().getFullYear() - i).map((year) => (
              <option key={year} value={String(year)}>
                {year}
              </option>
            ))}
          </select>

          <select
            value={filters.sort_by || ""}
            onChange={(e) => handleSortChange(e.target.value)}
            className="catalogue-filter-select"
            aria-label="Sort by"
          >
            {sortOptions.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}{" "}
                {filters.sort_by === opt.value && (filters.sort_order === "asc" ? "↑" : "↓")}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error ? (
        <div className="catalogue-error" role="alert">
          <p>{error}</p>
          <button
            onClick={() => fetchResources(filters)}
            className="catalogue-btn catalogue-btn-primary"
          >
            {t("common.retry") || "Retry"}
          </button>
        </div>
      ) : (
        <>
          {resources.length > 0 ? (
            <div className="catalogue-results">
              <div className="catalogue-results-header">
                <p className="catalogue-results-count">
                  {t("catalogue.records.pageInfo", {
                    page,
                    totalPages,
                    start: (page - 1) * DEFAULT_PAGE_SIZE + 1,
                    end: Math.min(page * DEFAULT_PAGE_SIZE, total),
                    total,
                  }) || `Page ${page} of ${totalPages} · ${total} resources`}
                </p>
              </div>

              <div className="card-grid card-grid--featured">
                {resources.map((resource, index) => (
                  <ResourceCard
                    key={`${resource.identifier}-${index}`}
                    resource={{
                      id: resource.id,
                      title: resource.title,
                      resourceType: resource.resourceType,
                      source: "catalogue",
                      sourceId: resource.identifier,
                      description: resource.abstractDescription || resource.subtitle || "",
                      detailPath: resource.detailPath,
                      thumbnailPath: resource.thumbnailPath,
                      accessStatus: "public",
                    }}
                  />
                ))}
              </div>

              {totalPages > 1 && (
                <nav
                  className="catalogue-pagination"
                  aria-label={t("catalogue.records.paginationLabel")}
                >
                  <button
                    onClick={() => handlePageChange(page - 1)}
                    disabled={page === 1}
                    className="catalogue-btn catalogue-btn-outline"
                    aria-label={t("catalogue.records.previousPage")}
                  >
                    ← {t("catalogue.records.previousPage")}
                  </button>
                  <span className="catalogue-page-info">
                    {t("catalogue.records.pageInfo", { page, totalPages }) ||
                      `Page ${page} of ${totalPages}`}
                  </span>
                  <button
                    onClick={() => handlePageChange(page + 1)}
                    disabled={page === totalPages}
                    className="catalogue-btn catalogue-btn-outline"
                    aria-label={t("catalogue.records.nextPage")}
                  >
                    {t("catalogue.records.nextPage")} →
                  </button>
                </nav>
              )}
            </div>
          ) : (
            <div className="catalogue-empty">
              <Icon name="book" width={64} height={64} />
              <h2>{t("catalogue.records.noRecords") || "No catalogue records found"}</h2>
              <p>
                {t("catalogue.records.noRecordsDesc") || "Try adjusting your search or filters."}
              </p>
            </div>
          )}
        </>
      )}
    </section>
  )
}
