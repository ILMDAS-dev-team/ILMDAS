"use client"

import Link from "next/link"
import { Icon } from "@/components/Icon"
import { useLanguage } from "@/context/LanguageContext"

/** The membership call to action, styled like the homepage one (Figma E-books frame). */
export function MembershipBanner() {
  const { t } = useLanguage()
  return (
    <section className="membership-section" aria-labelledby="catalogue-membership-title">
      <div>
        <span className="section-kicker">{t("catalogue.banner.kicker")}</span>
        <h2 id="catalogue-membership-title">{t("catalogue.banner.title")}</h2>
        <p>{t("catalogue.banner.text")}</p>
      </div>
      <Link className="button button--gold" href="/membership">
        {t("catalogue.banner.cta")}
        <Icon name="arrow" width={18} height={18} />
      </Link>
    </section>
  )
}
