"use client"

import Link from "next/link"
import { useEffect, useState, type ReactNode } from "react"
import { AccessPanel } from "@/components/AccessPanel"
import { SampleDataNotice } from "@/components/CatalogueBrowser"
import { ItemCover, ItemTag } from "@/components/ItemCard"
import { useLanguage } from "@/context/LanguageContext"
import { ApiRequestError } from "@/lib/apiErrors"
import {
  DEFAULT_FILTERS,
  catalogueHref,
  fetchItem,
  type CatalogueItemDetail,
} from "@/lib/publicCatalogue"

type State =
  | { status: "loading" }
  | { status: "missing" }
  | { status: "error" }
  | { status: "ready"; item: CatalogueItemDetail }

/** One catalogue item (adapted from the Figma Book details frame) with its access panel. */
export function ItemDetail({ id }: { id: number }) {
  const { t } = useLanguage()
  const [state, setState] = useState<State>({ status: "loading" })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let current = true
    setState({ status: "loading" })
    fetchItem(id)
      .then((item) => {
        if (current) setState({ status: "ready", item })
      })
      .catch((error: unknown) => {
        if (!current) return
        const missing = error instanceof ApiRequestError && error.status === 404
        setState({ status: missing ? "missing" : "error" })
      })
    return () => {
      current = false
    }
  }, [id, attempt])

  if (state.status !== "ready") {
    return (
      <div className="catalogue">
        <SampleDataNotice />
        <div className="catalogue-message" role={state.status === "loading" ? "status" : "alert"}>
          {state.status === "loading" ? <p>{t("catalogue.detail.loading")}</p> : null}
          {state.status === "missing" ? <h1>{t("catalogue.detail.notFound")}</h1> : null}
          {state.status === "error" ? (
            <>
              <h1>{t("catalogue.detail.error")}</h1>
              <button
                type="button"
                className="button button--dark"
                onClick={() => setAttempt((value) => value + 1)}
              >
                {t("catalogue.error.retry")}
              </button>
            </>
          ) : null}
          {state.status !== "loading" ? (
            <Link className="text-link" href="/catalogue">
              {t("catalogue.detail.back")}
            </Link>
          ) : null}
        </div>
      </div>
    )
  }

  const { item } = state
  const formatHref = item.format ? catalogueHref({ ...DEFAULT_FILTERS, format: item.format }) : null
  const details: [string, ReactNode][] = [
    [t("catalogue.detail.type"), t(`catalogue.type.${item.resource_type}`)],
    [t("catalogue.detail.language"), t(`catalogue.language.${item.language}`)],
    [
      t("catalogue.detail.category"),
      <Link
        key="category"
        href={catalogueHref({
          ...DEFAULT_FILTERS,
          format: item.format ?? "all",
          category: item.category,
        })}
      >
        {t(`catalogue.category.${item.category}`)}
      </Link>,
    ],
    [t("catalogue.detail.published"), item.publication_year || "—"],
    [t("catalogue.detail.identifier"), item.identifier],
  ]

  return (
    <div className="catalogue">
      <SampleDataNotice />
      <nav className="catalogue-breadcrumb" aria-label={t("catalogue.breadcrumb")}>
        <ol>
          <li>
            <Link href="/catalogue">{t("catalogue.title")}</Link>
          </li>
          {item.format && formatHref ? (
            <li>
              <Link href={formatHref}>{t(`catalogue.format.${item.format}`)}</Link>
            </li>
          ) : null}
          <li>
            <span aria-current="page" lang={item.language}>
              {item.title}
            </span>
          </li>
        </ol>
      </nav>

      <article className="catalogue-detail">
        <ItemCover item={item} large />
        <div className="catalogue-detail-main">
          <ItemTag item={item} />
          <h1 lang={item.language}>{item.title}</h1>
          <p className="catalogue-detail-byline">
            {[item.creator, item.publication_year].filter(Boolean).join(" · ")}
          </p>
          {item.description ? (
            <p className="catalogue-detail-description" lang={item.language}>
              {item.description}
            </p>
          ) : (
            <p className="catalogue-detail-description">{t("catalogue.detail.noDescription")}</p>
          )}
          <h2>{t("catalogue.detail.details")}</h2>
          <dl className="catalogue-detail-list">
            {details.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        <AccessPanel item={item} />
      </article>
    </div>
  )
}
