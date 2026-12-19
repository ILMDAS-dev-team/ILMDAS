"use client"

import Link from "next/link"
import { Icon } from "@/components/Icon"
import { useLanguage } from "@/context/LanguageContext"
import {
  CATEGORIES,
  catalogueHref,
  configuredLabel,
  fill,
  type CatalogueFacets,
  type CatalogueFilters,
  type PublicCategoryOption,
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
  options = null,
}: {
  filters: CatalogueFilters
  counts: CatalogueFacets["categories"] | null
  options?: PublicCategoryOption[] | null
}) {
  const { t } = useLanguage()
  if (!counts) return null
  const categories = (
    options && options.length > 0
      ? options.filter((option) => option.active !== false)
      : CATEGORIES.map((code) => ({ value: code, label: code, active: true }))
  ).map((option) => ({ code: option.value, label: option.label }))
  return (
    <section className="catalogue-subjects" aria-labelledby="catalogue-subjects-title">
      <h2 id="catalogue-subjects-title">{t("catalogue.subjects.title")}</h2>
      <ul>
        {categories.map(({ code: category, label }) => {
          const count = counts[category as keyof typeof counts] ?? 0
          const body = (
            <>
              <Icon name={CATEGORY_ICONS[category] ?? "layers"} width={22} height={22} />
              <strong>{configuredLabel(t, "catalogue.category", category, label)}</strong>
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
                <Link
                  className="catalogue-subject"
                  href={catalogueHref(filters, {
                    category: category as CatalogueFilters["category"],
                  })}
                >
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
