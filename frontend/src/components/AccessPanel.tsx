"use client"

import Link from "next/link"
import type { ReactNode } from "react"
import { useLanguage } from "@/context/LanguageContext"
import type { CatalogueItemDetail } from "@/lib/publicCatalogue"

/** The online reader arrives with e-book files (Phase 5). Until then "Read online" is shown but off. */
export const READER_READY = false

function Notice({ title, text }: { title: string; text: string }) {
  return (
    <div className="access-notice">
      <strong>{title}</strong>
      <p>{text}</p>
    </div>
  )
}

/**
 * What a reader can do with an item: read it, find it at the library, or which plan
 * would open it. Uses the access answer from the API; never re-checks access levels.
 */
export function AccessPanel({ item }: { item: CatalogueItemDetail }) {
  const { t } = useLanguage()
  const { access } = item
  const media = item.format === "video" || item.format === "audio"

  let body: ReactNode
  if (access.can_read) {
    if (item.resource_type === "ebook" && item.has_file) {
      body = (
        <>
          <p>{t(`catalogue.access.reason.${access.reason}`)}</p>
          {READER_READY ? (
            <Link className="button button--dark button--full" href={`/catalogue/${item.id}/read`}>
              {t("catalogue.access.readOnline")}
            </Link>
          ) : (
            <>
              <button
                type="button"
                className="button button--dark button--full"
                disabled
                aria-describedby="access-reader-soon"
              >
                {t("catalogue.access.readOnline")}
              </button>
              <p id="access-reader-soon" className="access-hint">
                {t("catalogue.access.readerSoon")}
              </p>
            </>
          )}
        </>
      )
    } else if (item.resource_type === "ebook") {
      body = (
        <Notice
          title={t("catalogue.access.digitalSoon")}
          text={t("catalogue.access.digitalSoonText")}
        />
      )
    } else if (media) {
      body = (
        <Notice
          title={t("catalogue.access.previewSoon")}
          text={t("catalogue.access.previewSoonText")}
        />
      )
    } else {
      body = (
        <Notice
          title={t("catalogue.access.atLibrary")}
          text={t("catalogue.access.atLibraryText")}
        />
      )
    }
  } else {
    const plans = access.unlocking_plans
    body = (
      <>
        <p className="access-reason">{t(`catalogue.access.reason.${access.reason}`)}</p>
        {access.reason === "sign_in" ? (
          <Link
            className="button button--dark button--full"
            href={`/login?next=${encodeURIComponent(`/catalogue/${item.id}`)}`}
          >
            {t("catalogue.access.signIn")}
          </Link>
        ) : null}
        {plans.length > 0 ? (
          <div className="access-plans">
            <h3>{t("catalogue.access.plans")}</h3>
            <ul>
              {plans.map((plan) => (
                <li key={plan.slug}>
                  <span>{plan.name}</span>
                  <span className="access-plan-price">{plan.price_display}</span>
                </li>
              ))}
            </ul>
            <Link className="button button--gold button--full" href="/membership">
              {t("catalogue.access.seePlans")}
            </Link>
          </div>
        ) : (
          <Notice title={t("catalogue.access.contact")} text={t("catalogue.access.contactText")} />
        )}
      </>
    )
  }

  return (
    <section className="access-panel" aria-labelledby="access-panel-title">
      <h2 id="access-panel-title">{t("catalogue.access.title")}</h2>
      {body}
    </section>
  )
}
