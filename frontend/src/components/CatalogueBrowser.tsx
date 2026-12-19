"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { CatalogueFilterBar } from "@/components/CatalogueFilterBar"
import { CatalogueResults, type ResultsState } from "@/components/CatalogueResults"
import { CategoryGrid } from "@/components/CategoryGrid"
import { FormatTabs } from "@/components/FormatTabs"
import { ItemCover, ItemTag, itemHref, itemMeta } from "@/components/ItemCard"
import { MediaPlayer } from "@/components/MediaPlayer"
import { MembershipBanner } from "@/components/MembershipBanner"
import { SearchBar } from "@/components/SearchBar"
import { useLanguage } from "@/context/LanguageContext"
import { ApiRequestError, errorMessage } from "@/lib/apiErrors"
import {
  CATALOGUE_SOURCE,
  catalogueQueryString,
  fetchFacets,
  fetchItem,
  fetchItems,
  fill,
  hasActiveFilters,
  playableMedia,
  type CatalogueFacets,
  type CatalogueFilters,
  type CatalogueItem,
  type CatalogueItemDetail,
} from "@/lib/publicCatalogue"

/** Reasons a plan would fix: worth showing the membership banner for. */
const PLAN_REASONS = new Set(["sign_in", "no_membership", "not_in_plan"])

export function SampleDataNotice() {
  const { t } = useLanguage()
  if (CATALOGUE_SOURCE !== "sample") return null
  return <p className="catalogue-demo-notice">{t("catalogue.demoData")}</p>
}

function FeaturedItem({ item }: { item: CatalogueItem }) {
  const { t } = useLanguage()
  const [detail, setDetail] = useState<CatalogueItemDetail | null>(null)

  // The list has no file details: load them to play the real recording here.
  useEffect(() => {
    let current = true
    setDetail(null)
    if (!item.has_file) return
    fetchItem(item.id)
      .then((loaded) => {
        if (current) setDetail(loaded)
      })
      .catch(() => {
        // The cover and the link to the details page still work.
      })
    return () => {
      current = false
    }
  }, [item.id, item.has_file])

  const playable = detail ? playableMedia(detail) : []
  return (
    <aside className="catalogue-featured" aria-labelledby="catalogue-featured-title">
      <div className="catalogue-featured-player">
        {detail && playable.length > 0 ? (
          <MediaPlayer item={detail} media={playable} compact />
        ) : (
          <>
            <ItemCover item={item} large />
            {item.has_file ? null : <span>{t("catalogue.previewSoon")}</span>}
          </>
        )}
      </div>
      <div>
        <span className="section-kicker">{t("catalogue.featured")}</span>
        <ItemTag item={item} />
        <h2 id="catalogue-featured-title" lang={item.language}>
          <Link href={itemHref(item)}>{item.title}</Link>
        </h2>
        <p>{itemMeta(item, t)}</p>
      </div>
    </aside>
  )
}

/**
 * The public catalogue: tabs per format, search, filters, results and pages.
 * The URL holds every filter, so links, the back button and sharing all work.
 */
export function CatalogueBrowser({
  filters,
  droppedCategory = null,
}: {
  filters: CatalogueFilters
  droppedCategory?: string | null
}) {
  const { t } = useLanguage()
  const [state, setState] = useState<ResultsState>({ status: "loading" })
  const [facets, setFacets] = useState<CatalogueFacets | null>(null)
  const [attempt, setAttempt] = useState(0)
  const query = catalogueQueryString(filters, { page: filters.page })

  useEffect(() => {
    let current = true
    setState({ status: "loading" })
    fetchItems(filters)
      .then((page) => {
        if (current) setState({ status: "ready", page })
      })
      .catch((error: unknown) => {
        if (!current) return
        setState({
          status: "error",
          message: errorMessage(error, t("catalogue.error.title")),
          badPage: error instanceof ApiRequestError && error.status === 404 && filters.page > 1,
        })
      })
    return () => {
      // A newer search has started: ignore this answer.
      current = false
    }
    // `query` stands for the filters; `t` changes only with the language.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, attempt])

  useEffect(() => {
    let current = true
    fetchFacets(filters.format)
      .then((result) => {
        if (current) setFacets(result)
      })
      .catch(() => {
        // Counts are a nice-to-have: the tabs and subjects still work without them.
      })
    return () => {
      current = false
    }
  }, [filters.format])

  const format = filters.format
  const formatLabel = format === "all" ? t("catalogue.title") : t(`catalogue.format.${format}`)
  const landing = !hasActiveFilters(filters) && filters.page === 1
  const featured =
    landing &&
    filters.sort === "recent" &&
    (format === "video" || format === "audio") &&
    state.status === "ready"
      ? state.page.results[0]
      : undefined
  const showBanner =
    state.status === "ready" &&
    state.page.results.some((item) => !item.access.can_read && PLAN_REASONS.has(item.access.reason))

  return (
    <div className="catalogue">
      <SampleDataNotice />
      <nav className="catalogue-breadcrumb" aria-label={t("catalogue.breadcrumb")}>
        <ol>
          <li>
            <Link href="/">{t("catalogue.home")}</Link>
          </li>
          <li>
            {format === "all" ? (
              <span aria-current="page">{t("catalogue.title")}</span>
            ) : (
              <Link href="/catalogue">{t("catalogue.title")}</Link>
            )}
          </li>
          {format !== "all" ? (
            <li>
              <span aria-current="page">{formatLabel}</span>
            </li>
          ) : null}
        </ol>
      </nav>

      <section className={`catalogue-hero catalogue-hero--${format}`}>
        <div className="catalogue-hero-text">
          <span className="section-kicker">{t("catalogue.title")}</span>
          <h1>{t(`catalogue.hero.${format}.title`)}</h1>
          <p>{t(`catalogue.hero.${format}.text`)}</p>
          <SearchBar
            key={query}
            variant="section"
            label={fill(t("catalogue.searchLabel.format"), { format: formatLabel })}
            placeholder={t("catalogue.searchPlaceholder")}
            buttonLabel={t("catalogue.searchButton")}
            defaultValue={filters.q}
            hiddenFields={{
              format: format === "all" ? "" : format,
              type: filters.type,
              physical: filters.physical,
              digital: filters.digital,
              category: filters.category,
              language: filters.language,
              access: filters.access,
              sort: filters.sort === "recent" ? "" : filters.sort,
            }}
          />
        </div>
        {featured ? <FeaturedItem item={featured} /> : null}
      </section>

      <FormatTabs filters={filters} counts={facets?.formats ?? null} />

      {droppedCategory ? (
        <p className="catalogue-notice" role="status">
          {fill(t("catalogue.droppedCategory"), { category: droppedCategory })}
        </p>
      ) : null}

      <CatalogueFilterBar filters={filters} facets={facets} />

      {format === "books" && landing ? (
        <CategoryGrid
          filters={filters}
          counts={facets?.categories ?? null}
          options={facets?.category_options ?? null}
        />
      ) : null}

      <CatalogueResults
        filters={filters}
        state={state}
        onRetry={() => setAttempt((value) => value + 1)}
      />

      {showBanner ? <MembershipBanner /> : null}
    </div>
  )
}
