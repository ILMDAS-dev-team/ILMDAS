"use client"

import Link from "next/link"
import { useLanguage } from "@/context/LanguageContext"
import {
  FORMATS,
  catalogueHref,
  type CatalogueFacets,
  type CatalogueFilters,
} from "@/lib/publicCatalogue"

/** The tab row from the Figma Catalogue frames. Tabs are links: the URL holds the state. */
export function FormatTabs({
  filters,
  counts,
}: {
  filters: CatalogueFilters
  counts: CatalogueFacets["formats"] | null
}) {
  const { t } = useLanguage()
  return (
    <nav className="catalogue-tabs" aria-label={t("catalogue.tabsLabel")}>
      <ul>
        {FORMATS.map((format) => {
          const active = filters.format === format
          return (
            <li key={format}>
              <Link
                href={catalogueHref(filters, { format })}
                aria-current={active ? "page" : undefined}
              >
                {t(`catalogue.format.${format}`)}
                {counts ? <span className="catalogue-tab-count">{counts[format]}</span> : null}
              </Link>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
