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
  configuredLabel,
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
  const yesNo = (value: boolean | null | undefined): string | null =>
    value === null || value === undefined
      ? null
      : value
        ? t("catalogue.detail.yes")
        : t("catalogue.detail.no")
  const ebookRows: [string, ReactNode][] = []
  const addRow = (label: string, value: ReactNode) => ebookRows.push([label, value])
  if (item.publisher) addRow(t("catalogue.detail.publisher"), item.publisher)
  if (item.place_of_publication) {
    addRow(t("catalogue.detail.placeOfPublication"), item.place_of_publication)
  }
  if (item.series_name) addRow(t("catalogue.detail.seriesName"), item.series_name)
  if (item.series_volume) addRow(t("catalogue.detail.seriesVolume"), item.series_volume)
  if (item.target_audience) addRow(t("catalogue.detail.targetAudience"), item.target_audience)
  if (item.reading_level) addRow(t("catalogue.detail.readingLevel"), item.reading_level)
  if (item.tags && item.tags.length > 0) {
    addRow(t("catalogue.detail.tags"), item.tags.join(", "))
  }
  if (item.acquisition_model) {
    addRow(
      t("catalogue.detail.acquisitionModel"),
      configuredLabel(t, "catalogue.acquisition", item.acquisition_model, item.acquisition_model)
    )
  }
  if (item.access_scope) {
    addRow(
      t("catalogue.detail.accessScope"),
      configuredLabel(t, "catalogue.accessScope", item.access_scope, item.access_scope)
    )
  }
  if (item.edition_statement) addRow(t("catalogue.detail.edition"), item.edition_statement)
  if (item.e_isbn) addRow(t("catalogue.detail.eIsbn"), item.e_isbn)
  if (item.doi) addRow(t("catalogue.detail.doi"), item.doi)
  if (item.oclc_number) addRow(t("catalogue.detail.oclc"), item.oclc_number)
  if (item.ddc_classification) addRow(t("catalogue.detail.ddc"), item.ddc_classification)
  if (item.lc_call_number) addRow(t("catalogue.detail.lcCallNumber"), item.lc_call_number)
  if (item.lcsh_headings && item.lcsh_headings.length > 0) {
    addRow(t("catalogue.detail.lcsh"), item.lcsh_headings.join("; "))
  }
  if (item.mesh_headings && item.mesh_headings.length > 0) {
    addRow(t("catalogue.detail.mesh"), item.mesh_headings.join("; "))
  }
  if (item.license_statement) {
    addRow(t("catalogue.detail.licenceStatement"), item.license_statement)
  }
  if (item.creative_commons_uri) {
    const cc = /^https?:\/\//i.test(item.creative_commons_uri) ? (
      <a href={item.creative_commons_uri} target="_blank" rel="noopener noreferrer">
        {item.creative_commons_uri}
      </a>
    ) : (
      item.creative_commons_uri
    )
    addRow(t("catalogue.detail.creativeCommons"), cc)
  }
  const screenReader = yesNo(item.screen_reader_ready)
  if (screenReader) addRow(t("catalogue.detail.screenReaderReady"), screenReader)
  const altText = yesNo(item.has_alt_text)
  if (altText) addRow(t("catalogue.detail.altText"), altText)
  const taggedPdf = yesNo(item.tagged_pdf)
  if (taggedPdf) addRow(t("catalogue.detail.taggedPdf"), taggedPdf)
  if (item.wcag_level) addRow(t("catalogue.detail.wcagLevel"), item.wcag_level)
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
    ...ebookRows,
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
          {item.subtitle ? (
            <p className="catalogue-detail-subtitle" lang={item.language}>
              {item.subtitle}
            </p>
          ) : null}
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
          {item.summary ? (
            <>
              <h2>{t("catalogue.detail.summary")}</h2>
              <p className="catalogue-detail-description" lang={item.language}>
                {item.summary}
              </p>
            </>
          ) : null}
          {item.table_of_contents ? (
            <>
              <h2>{t("catalogue.detail.tableOfContents")}</h2>
              <p className="catalogue-detail-toc" lang={item.language}>
                {item.table_of_contents}
              </p>
            </>
          ) : null}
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
