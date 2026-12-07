"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useLanguage } from "@/context/LanguageContext"
import {
  ACCESS_FILTERS,
  CATEGORIES,
  DEFAULT_FILTERS,
  ITEM_LANGUAGES,
  SORTS,
  catalogueHref,
  hasActiveFilters,
  type CatalogueFilters,
} from "@/lib/publicCatalogue"

type ChipOption = { value: string; label: string }

function ChipGroup({
  label,
  options,
  current,
  hrefFor,
}: {
  label: string
  options: ChipOption[]
  current: string
  hrefFor: (value: string) => string
}) {
  return (
    <div className="catalogue-chip-group" role="group" aria-label={label}>
      <span className="catalogue-filter-label" aria-hidden="true">
        {label}
      </span>
      {options.map((option) => (
        <Link
          key={option.value || "any"}
          className="catalogue-chip"
          href={hrefFor(option.value)}
          aria-current={current === option.value ? "true" : undefined}
        >
          {option.label}
        </Link>
      ))}
    </div>
  )
}

/** Access and language chips, subject and sort menus, and "Clear filters". */
export function CatalogueFilterBar({ filters }: { filters: CatalogueFilters }) {
  const { t } = useLanguage()
  const router = useRouter()

  return (
    <section className="catalogue-filters" aria-label={t("catalogue.filtersLabel")}>
      <ChipGroup
        label={t("catalogue.filter.access")}
        current={filters.access}
        hrefFor={(value) => catalogueHref(filters, { access: value as CatalogueFilters["access"] })}
        options={[
          { value: "", label: t("catalogue.filter.anyAccess") },
          ...ACCESS_FILTERS.map((value) => ({ value, label: t(`catalogue.filter.${value}`) })),
        ]}
      />
      <ChipGroup
        label={t("catalogue.filter.language")}
        current={filters.language}
        hrefFor={(value) =>
          catalogueHref(filters, { language: value as CatalogueFilters["language"] })
        }
        options={[
          { value: "", label: t("catalogue.filter.anyLanguage") },
          ...ITEM_LANGUAGES.map((value) => ({ value, label: t(`catalogue.language.${value}`) })),
        ]}
      />
      <div className="catalogue-selects">
        <label className="catalogue-select">
          <span>{t("catalogue.filter.category")}</span>
          <select
            value={filters.category}
            onChange={(event) =>
              router.push(
                catalogueHref(filters, {
                  category: event.target.value as CatalogueFilters["category"],
                })
              )
            }
          >
            <option value="">{t("catalogue.filter.anyCategory")}</option>
            {CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {t(`catalogue.category.${category}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="catalogue-select">
          <span>{t("catalogue.sort")}</span>
          <select
            value={filters.sort}
            onChange={(event) =>
              router.push(
                catalogueHref(filters, { sort: event.target.value as CatalogueFilters["sort"] })
              )
            }
          >
            {SORTS.map((sort) => (
              <option key={sort} value={sort}>
                {t(`catalogue.sort.${sort}`)}
              </option>
            ))}
          </select>
        </label>
        {hasActiveFilters(filters) ? (
          <Link
            className="text-link"
            href={catalogueHref({ ...DEFAULT_FILTERS, format: filters.format })}
          >
            {t("catalogue.clear")}
          </Link>
        ) : null}
      </div>
    </section>
  )
}
