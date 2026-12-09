"use client"

import Link from "next/link"
import { useEffect, useState, type ReactNode } from "react"
import { AccessPanel } from "@/components/AccessPanel"
import { SampleDataNotice } from "@/components/CatalogueBrowser"
import { ItemCover, ItemTag } from "@/components/ItemCard"
import { ArchiveScans } from "@/components/ArchiveScans"
import { MediaPlayer } from "@/components/MediaPlayer"
import { useLanguage } from "@/context/LanguageContext"
import { ApiRequestError } from "@/lib/apiErrors"
import {
  DEFAULT_FILTERS,
  catalogueHref,
  fetchItem,
  playableMedia,
  type CatalogueItemDetail,
} from "@/lib/publicCatalogue"

type State =
  | { status: "loading" }
  | { status: "missing" }
  | { status: "error" }
  | { status: "ready"; item: CatalogueItemDetail }

/**
 * One catalogue item, laid out as the Figma Book details frame for every format: cover,
 * details and the availability card. Video, audio and scans get a full-width player band
 * above them; printed books list their copies on the shelf.
 */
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
  // Scans the reader may open go to the scan viewer; recordings, and scans still locked
  // (which explain why), go to the player band.
  const scans = item.media.filter((m) => m.kind === "image" && m.can_open)
  const playable = playableMedia(item).filter((m) => m.kind !== "image" || scans.length === 0)
  const callNumber = item.copies.find((copy) => copy.call_number)?.call_number
  const rights = item.media.find((m) => m.rights_statement || m.attribution)
  const details: [string, ReactNode][] = [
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
    ...(callNumber ? [[t("catalogue.detail.callNumber"), callNumber] as [string, ReactNode]] : []),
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

      {playable.length > 0 ? <MediaPlayer item={item} media={playable} /> : null}
      {scans.length > 0 ? (
        <ArchiveScans item={item} scans={scans} anchor={playable.length === 0} />
      ) : null}

      <article className="catalogue-detail">
        <ItemCover item={item} large title={item.title} />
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
          {rights ? (
            <p className="catalogue-detail-rights">
              {rights.rights_statement
                ? `${t("catalogue.detail.licence")}: ${rights.rights_statement}`
                : null}
              {rights.rights_statement && (rights.attribution || rights.source_url) ? " · " : null}
              {rights.attribution || rights.source_url ? (
                <>
                  {`${t("catalogue.detail.source")}: `}
                  {rights.source_url ? (
                    <a href={rights.source_url} target="_blank" rel="noopener noreferrer">
                      {rights.attribution || rights.source_url}
                    </a>
                  ) : (
                    rights.attribution
                  )}
                </>
              ) : null}
            </p>
          ) : null}
          {item.copies.length > 0 ? (
            <>
              <h2>{t("catalogue.detail.copies")}</h2>
              <table className="catalogue-copies">
                <thead>
                  <tr>
                    <th scope="col">{t("catalogue.detail.callNumber")}</th>
                    <th scope="col">{t("catalogue.detail.location")}</th>
                    <th scope="col">{t("catalogue.detail.status")}</th>
                  </tr>
                </thead>
                <tbody>
                  {item.copies.map((copy, position) => (
                    <tr key={position}>
                      <td>{copy.call_number || "—"}</td>
                      <td>{copy.location || t("catalogue.detail.askDesk")}</td>
                      <td>
                        <span
                          className={`catalogue-copy-status catalogue-copy-status--${copy.status}`}
                        >
                          {t(`catalogue.copy.${copy.status}`)}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : null}
        </div>
        <AccessPanel item={item} />
      </article>
    </div>
  )
}
