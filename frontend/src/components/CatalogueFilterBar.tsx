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

/** The filters the menus form doesn't own, carried along as hidden fields. */
function hiddenFields(filters: CatalogueFilters): Record<string, string> {
  return {
    format: filters.format === "all" ? "" : filters.format,
    q: filters.q,
    language: filters.language,
    access: filters.access,
  }
}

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
      {/*
        A plain GET form, so the menus work without JavaScript and a menu change
        never moves the page on its own (keyboard and screen-reader users choose,
        then press Apply). With JavaScript the submit goes through the router for
        clean URLs. The key resets the menus when the URL changes.
      */}
      <form
        key={`${filters.category}|${filters.sort}`}
        className="catalogue-selects"
        action="/catalogue"
        method="get"
        onSubmit={(event) => {
          event.preventDefault()
          const data = new FormData(event.currentTarget)
          router.push(
            catalogueHref(filters, {
              category: String(data.get("category") ?? "") as CatalogueFilters["category"],
              sort: String(data.get("sort") ?? "recent") as CatalogueFilters["sort"],
            })
          )
        }}
      >
        {Object.entries(hiddenFields(filters)).map(([name, value]) =>
          value ? <input key={name} type="hidden" name={name} value={value} /> : null
        )}
        <label className="catalogue-select">
          <span>{t("catalogue.filter.category")}</span>
          <select name="category" defaultValue={filters.category}>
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
          <select name="sort" defaultValue={filters.sort}>
            {SORTS.map((sort) => (
              <option key={sort} value={sort}>
                {t(`catalogue.sort.${sort}`)}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="catalogue-apply">
          {t("catalogue.apply")}
        </button>
        {hasActiveFilters(filters) ? (
          <Link
            className="text-link"
            href={catalogueHref({ ...DEFAULT_FILTERS, format: filters.format })}
          >
            {t("catalogue.clear")}
          </Link>
        ) : null}
      </form>
    </section>
  )
}
