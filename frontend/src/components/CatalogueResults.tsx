"use client"

import Link from "next/link"
import { ItemCard } from "@/components/ItemCard"
import { useLanguage } from "@/context/LanguageContext"
import {
  DEFAULT_FILTERS,
  catalogueHref,
  fill,
  hasActiveFilters,
  type CatalogueFilters,
  type CataloguePage,
} from "@/lib/publicCatalogue"

export type ResultsState =
  | { status: "loading" }
  | { status: "error"; message: string; badPage: boolean }
  | { status: "ready"; page: CataloguePage }

/** Page numbers to show: all when few, otherwise the first, last and those around the current. */
export function pageNumbers(current: number, total: number): (number | "gap")[] {
  if (total <= 7) return Array.from({ length: total }, (_, index) => index + 1)
  const pages = new Set([1, total, current - 1, current, current + 1])
  const sorted = [...pages].filter((page) => page >= 1 && page <= total).sort((a, b) => a - b)
  const result: (number | "gap")[] = []
  sorted.forEach((page, index) => {
    if (index > 0 && page - sorted[index - 1] > 1) result.push("gap")
    result.push(page)
  })
  return result
}

export function Pagination({ filters, page }: { filters: CatalogueFilters; page: CataloguePage }) {
  const { t } = useLanguage()
  if (page.total_pages <= 1) return null
  return (
    <nav className="catalogue-pagination" aria-label={t("catalogue.pagination")}>
      {page.previous ? (
        <Link href={catalogueHref(filters, { page: page.previous })} rel="prev">
          {t("catalogue.pagination.previous")}
        </Link>
      ) : null}
      <ul>
        {pageNumbers(page.page, page.total_pages).map((number, index) =>
          number === "gap" ? (
            <li key={`gap-${index}`} aria-hidden="true">
              …
            </li>
          ) : (
            <li key={number}>
              <Link
                href={catalogueHref(filters, { page: number })}
                aria-current={number === page.page ? "page" : undefined}
                aria-label={fill(t("catalogue.pagination.page"), { page: number })}
              >
                {number}
              </Link>
            </li>
          )
        )}
      </ul>
      {page.next ? (
        <Link href={catalogueHref(filters, { page: page.next })} rel="next">
          {t("catalogue.pagination.next")}
        </Link>
      ) : null}
    </nav>
  )
}

export function CatalogueResults({
  filters,
  state,
  onRetry,
}: {
  filters: CatalogueFilters
  state: ResultsState
  onRetry: () => void
}) {
  const { t } = useLanguage()
  const heading = hasActiveFilters(filters) ? t("catalogue.results.title") : t("catalogue.latest")
  const clearHref = catalogueHref({ ...DEFAULT_FILTERS, format: filters.format })

  let summary = ""
  if (state.status === "loading") summary = t("catalogue.loading")
  if (state.status === "ready") {
    const { count, page, total_pages } = state.page
    summary =
      count === 1 ? t("catalogue.results.countOne") : fill(t("catalogue.results.count"), { count })
    if (total_pages > 1) {
      summary += ` · ${fill(t("catalogue.results.page"), { page, total: total_pages })}`
    }
  }

  return (
    <section
      className="catalogue-results"
      aria-labelledby="catalogue-results-title"
      aria-busy={state.status === "loading"}
    >
      <div className="catalogue-results-head">
        <h2 id="catalogue-results-title">{heading}</h2>
        {/* Announced when the results change. */}
        <p className="catalogue-results-count" role="status">
          {summary}
        </p>
      </div>

      {state.status === "loading" ? (
        <ul className="catalogue-grid" aria-hidden="true">
          {Array.from({ length: 6 }, (_, index) => (
            <li key={index} className="catalogue-item-card catalogue-item-card--loading" />
          ))}
        </ul>
      ) : null}

      {state.status === "error" ? (
        <div className="catalogue-message" role="alert">
          {state.badPage ? (
            <>
              <h3>{t("catalogue.badPage.title")}</h3>
              <Link className="button button--dark" href={catalogueHref(filters, { page: 1 })}>
                {t("catalogue.badPage.link")}
              </Link>
            </>
          ) : (
            <>
              <h3>{t("catalogue.error.title")}</h3>
              <p>{state.message}</p>
              <button type="button" className="button button--dark" onClick={onRetry}>
                {t("catalogue.error.retry")}
              </button>
            </>
          )}
        </div>
      ) : null}

      {state.status === "ready" && state.page.count === 0 ? (
        <div className="catalogue-message">
          <h3>{t("catalogue.empty.title")}</h3>
          <p>{t("catalogue.empty.text")}</p>
          {hasActiveFilters(filters) ? (
            <Link className="button button--dark" href={clearHref}>
              {t("catalogue.clear")}
            </Link>
          ) : null}
        </div>
      ) : null}

      {state.status === "ready" && state.page.count > 0 ? (
        <>
          <ul className="catalogue-grid">
            {state.page.results.map((item) => (
              <li key={item.id}>
                <ItemCard item={item} />
              </li>
            ))}
          </ul>
          <Pagination filters={filters} page={state.page} />
        </>
      ) : null}
    </section>
  )
}
