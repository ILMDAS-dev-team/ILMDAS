"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useLanguage } from "@/context/LanguageContext"
import {
  ACCESS_FILTERS,
  CATEGORIES,
  DEFAULT_FILTERS,
  FALLBACK_TYPE_OPTIONS,
  ITEM_LANGUAGES,
  SORTS,
  catalogueHref,
  configuredLabel,
  hasActiveFilters,
  type CatalogueFacets,
  type CatalogueFilters,
} from "@/lib/publicCatalogue"

/** The filters the menus form doesn't own, carried along as hidden fields. */
function hiddenFields(filters: CatalogueFilters): Record<string, string> {
  return {
    format: filters.format === "all" ? "" : filters.format,
    q: filters.q,
    type: filters.type,
    physical: filters.physical,
    digital: filters.digital,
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

/** Availability, access and language chips, and configured type, subject and sort menus. */
export function CatalogueFilterBar({
  filters,
  facets = null,
}: {
  filters: CatalogueFilters
  facets?: CatalogueFacets | null
}) {
  const { t } = useLanguage()
  const router = useRouter()
  const typeOptions =
    facets?.resource_types?.filter((option) => option.active !== false) ?? FALLBACK_TYPE_OPTIONS
  const categoryOptions =
    facets?.category_options?.filter((option) => option.active !== false) ??
    CATEGORIES.map((code) => ({
      value: code,
      label: configuredLabel(t, "catalogue.category", code, code),
      code,
      name: code,
      active: true,
      sort_order: 0,
    }))
  const availability = filters.physical ? "physical" : filters.digital ? "digital" : ""

  return (
    <section className="catalogue-filters" aria-label={t("catalogue.filtersLabel")}>
      <ChipGroup
        label={t("catalogue.filter.format")}
        current={availability}
        hrefFor={(value) =>
          catalogueHref(filters, {
            physical: value === "physical" ? "1" : "",
            digital: value === "digital" ? "1" : "",
          })
        }
        options={[
          { value: "", label: t("catalogue.filter.anyFormat") },
          { value: "physical", label: t("catalogue.filter.physical") },
          { value: "digital", label: t("catalogue.filter.digital") },
        ]}
      />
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
        key={`${filters.type}|${filters.category}|${filters.sort}`}
        className="catalogue-selects"
        action="/catalogue"
        method="get"
        onSubmit={(event) => {
          event.preventDefault()
          const data = new FormData(event.currentTarget)
          router.push(
            catalogueHref(filters, {
              type: String(data.get("type") ?? ""),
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
          <span>{t("catalogue.filter.type")}</span>
          <select name="type" defaultValue={filters.type}>
            <option value="">{t("catalogue.filter.anyType")}</option>
            {typeOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {configuredLabel(t, "catalogue.type", option.value, option.label)}
              </option>
            ))}
          </select>
        </label>
        <label className="catalogue-select">
          <span>{t("catalogue.filter.category")}</span>
          <select name="category" defaultValue={filters.category}>
            <option value="">{t("catalogue.filter.anyCategory")}</option>
            {categoryOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {configuredLabel(t, "catalogue.category", option.value, option.label)}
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
