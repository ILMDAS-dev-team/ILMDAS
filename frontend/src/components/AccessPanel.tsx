"use client"

import Link from "next/link"
import type { ReactNode } from "react"
import { useLanguage } from "@/context/LanguageContext"
import { canReadPdf, playableMedia, type CatalogueItemDetail } from "@/lib/publicCatalogue"

function Notice({ title, text }: { title: string; text: string }) {
  return (
    <div className="access-notice">
      <strong>{title}</strong>
      <p>{text}</p>
    </div>
  )
}

/** The status chip at the top of the card: "Open access", "Members only", … */
export function availabilityKey(item: CatalogueItemDetail): string {
  const printedOnly = item.media.length === 0 && item.copies.length > 0
  if (printedOnly && item.access.can_read) return "catalogue.access.chip.library"
  if (item.access_level === "public") return "catalogue.access.chip.open"
  if (item.access.can_read) return "catalogue.access.chip.yours"
  return "catalogue.access.chip.members"
}

/**
 * The availability card from the Figma Book details frame: a status chip, one main action
 * (Read online, Watch, Listen, View scans, Sign in or the plans that open the item) and a
 * line on the digital copy. Uses the access answer from the API; never re-checks levels.
 * Reserve and Add to list stay hidden until circulation is built.
 */
export function AccessPanel({ item }: { item: CatalogueItemDetail }) {
  const { t } = useLanguage()
  const { access } = item
  const playable = playableMedia(item)
  const firstPlayable = playable[0]
  const hasDigital = item.media.length > 0 || item.has_file
  const copy = item.copies.find((c) => c.status === "available") ?? item.copies[0]

  let body: ReactNode
  if (access.can_read) {
    if (canReadPdf(item)) {
      body = (
        <Link className="button button--dark button--full" href={`/catalogue/${item.id}/read`}>
          {t("catalogue.access.readOnline")}
        </Link>
      )
    } else if (firstPlayable?.can_open) {
      const key =
        firstPlayable.kind === "video"
          ? "catalogue.access.watch"
          : firstPlayable.kind === "audio"
            ? "catalogue.access.listen"
            : "catalogue.access.viewScans"
      body = (
        <a className="button button--dark button--full" href="#player">
          {t(key)}
        </a>
      )
    } else if (copy) {
      body = (
        <dl className="access-copy">
          <div>
            <dt>{t("catalogue.detail.status")}</dt>
            <dd>{t(`catalogue.copy.${copy.status}`)}</dd>
          </div>
          {copy.call_number ? (
            <div>
              <dt>{t("catalogue.detail.callNumber")}</dt>
              <dd>{copy.call_number}</dd>
            </div>
          ) : null}
          {copy.location ? (
            <div>
              <dt>{t("catalogue.detail.location")}</dt>
              <dd>{copy.location}</dd>
            </div>
          ) : null}
        </dl>
      )
    } else if (item.format === "books" && item.resource_type !== "ebook") {
      body = (
        <Notice
          title={t("catalogue.access.atLibrary")}
          text={t("catalogue.access.atLibraryText")}
        />
      )
    } else {
      body = (
        <Notice
          title={t("catalogue.access.digitalSoon")}
          text={t("catalogue.access.digitalSoonText")}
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

  const chip = availabilityKey(item)
  return (
    <section className="access-panel" aria-labelledby="access-panel-title">
      <h2 id="access-panel-title">{t("catalogue.access.title")}</h2>
      <p className={`access-chip access-chip--${chip.split(".").pop()}`}>{t(chip)}</p>
      {body}
      <p className="access-digital">
        {t(hasDigital ? "catalogue.access.digital.available" : "catalogue.access.digital.none")}
      </p>
    </section>
  )
}
