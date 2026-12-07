"use client"

import Link from "next/link"
import { Icon } from "@/components/Icon"
import { useLanguage } from "@/context/LanguageContext"
import {
  CATEGORIES,
  catalogueHref,
  fill,
  type CatalogueFacets,
  type CatalogueFilters,
} from "@/lib/publicCatalogue"

const CATEGORY_ICONS: Record<string, string> = {
  computer_science: "digital",
  history: "archive",
  literature: "book",
  science: "research",
  social_sciences: "community",
  reference: "search",
  other: "layers",
}

/** Subject cards on the Books tab (Figma E-books frame), with counts or "Coming soon". */
export function CategoryGrid({
  filters,
  counts,
}: {
  filters: CatalogueFilters
  counts: CatalogueFacets["categories"] | null
}) {
  const { t } = useLanguage()
  if (!counts) return null
  return (
    <section className="catalogue-subjects" aria-labelledby="catalogue-subjects-title">
      <h2 id="catalogue-subjects-title">{t("catalogue.subjects.title")}</h2>
      <ul>
        {CATEGORIES.map((category) => {
          const count = counts[category]
          const body = (
            <>
              <Icon name={CATEGORY_ICONS[category]} width={22} height={22} />
              <strong>{t(`catalogue.category.${category}`)}</strong>
              <span>
                {count > 0
                  ? fill(t("catalogue.subjects.count"), { count })
                  : t("catalogue.subjects.soon")}
              </span>
            </>
          )
          return (
            <li key={category}>
              {count > 0 ? (
                <Link className="catalogue-subject" href={catalogueHref(filters, { category })}>
                  {body}
                </Link>
              ) : (
                <div className="catalogue-subject catalogue-subject--empty">{body}</div>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
