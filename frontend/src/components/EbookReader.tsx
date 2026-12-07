"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { AccessPanel } from "@/components/AccessPanel"
import { SampleDataNotice } from "@/components/CatalogueBrowser"
import { useLanguage } from "@/context/LanguageContext"
import { ApiRequestError } from "@/lib/apiErrors"
import { fetchItem, fill, itemReadUrl, type CatalogueItemDetail } from "@/lib/publicCatalogue"

type State =
  | { status: "loading" }
  | { status: "missing" }
  | { status: "error" }
  | { status: "ready"; item: CatalogueItemDetail }

/** Whether this reader can open the item's file here. The API checks again on every open. */
export function canOpenOnline(item: CatalogueItemDetail): boolean {
  return item.resource_type === "ebook" && item.has_file && item.access.can_read
}

/**
 * Read an e-book online (ILMDAS-55): the PDF in the browser's own viewer, with a way
 * back. A reader who can't open it sees the access panel instead (sign in, plans).
 */
export function EbookReader({ id }: { id: number }) {
  const { t } = useLanguage()
  const [state, setState] = useState<State>({ status: "loading" })

  useEffect(() => {
    let current = true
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
  }, [id])

  const back = (
    <Link className="text-link" href={`/catalogue/${id}`}>
      {t("catalogue.reader.back")}
    </Link>
  )

  if (state.status !== "ready") {
    return (
      <div className="catalogue">
        <div className="catalogue-message" role={state.status === "loading" ? "status" : "alert"}>
          {state.status === "loading" ? <p>{t("catalogue.detail.loading")}</p> : null}
          {state.status === "missing" ? <h1>{t("catalogue.detail.notFound")}</h1> : null}
          {state.status === "error" ? <h1>{t("catalogue.detail.error")}</h1> : null}
          {state.status !== "loading" ? back : null}
        </div>
      </div>
    )
  }

  const { item } = state
  if (!canOpenOnline(item)) {
    return (
      <div className="catalogue">
        <SampleDataNotice />
        <div className="ebook-reader-locked">
          <h1 lang={item.language}>{item.title}</h1>
          <AccessPanel item={item} />
          {back}
        </div>
      </div>
    )
  }

  const url = itemReadUrl(item.id)
  return (
    <div className="ebook-reader">
      <SampleDataNotice />
      <header className="ebook-reader-bar">
        {back}
        <h1 lang={item.language}>{item.title}</h1>
        {/* Phones often show PDFs only in their own viewer, not inside a page. */}
        <a className="text-link" href={url} target="_blank" rel="noopener noreferrer">
          {t("catalogue.reader.newTab")}
        </a>
      </header>
      <iframe
        className="ebook-reader-frame"
        src={url}
        title={fill(t("catalogue.reader.frameTitle"), { title: item.title })}
      />
    </div>
  )
}
