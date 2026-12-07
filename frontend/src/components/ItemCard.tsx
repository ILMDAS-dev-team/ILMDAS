"use client"

import Link from "next/link"
import { Icon } from "@/components/Icon"
import { useLanguage } from "@/context/LanguageContext"
import type { CatalogueFormat, CatalogueItem } from "@/lib/publicCatalogue"

export const FORMAT_ICONS: Record<CatalogueFormat, string> = {
  all: "layers",
  books: "book",
  journals: "research",
  video: "play",
  audio: "audio",
  archives: "archive",
}

type Translate = (key: string) => string

/** "Open access", "Available to you" or "Members". */
export function accessTagKey(item: Pick<CatalogueItem, "access_level" | "access">): string {
  if (item.access_level === "public") return "catalogue.tag.open"
  if (item.access.can_read) return "catalogue.tag.yours"
  return "catalogue.tag.members"
}

/** What opening the item will let the reader do. */
export function actionKey(item: CatalogueItem): string {
  if (!item.access.can_read) return "catalogue.action.view"
  if (item.resource_type === "ebook" && item.has_file) return "catalogue.action.read"
  if (item.format === "video") return "catalogue.action.watch"
  if (item.format === "audio") return "catalogue.action.listen"
  return "catalogue.action.view"
}

export function itemMeta(item: CatalogueItem, t: Translate): string {
  return [item.creator, item.publication_year, t(`catalogue.language.${item.language}`)]
    .filter(Boolean)
    .join(" · ")
}

export function ItemTag({
  item,
}: {
  item: Pick<CatalogueItem, "resource_type" | "access_level" | "access">
}) {
  const { t } = useLanguage()
  const key = accessTagKey(item)
  return (
    <p className="catalogue-tags">
      <span className="catalogue-tag">{t(`catalogue.type.${item.resource_type}`)}</span>
      <span className={`catalogue-tag catalogue-tag--${key.split(".").pop()}`}>{t(key)}</span>
    </p>
  )
}

/** Cover placeholder until covers are uploaded (Phase 5). */
export function ItemCover({
  item,
  large = false,
}: {
  item: Pick<CatalogueItem, "format">
  large?: boolean
}) {
  const { t } = useLanguage()
  return (
    <div
      className={`catalogue-cover catalogue-cover--${item.format ?? "all"}${large ? " catalogue-cover--large" : ""}`}
      role="img"
      aria-label={t("catalogue.detail.noCover")}
    >
      <Icon
        name={FORMAT_ICONS[item.format ?? "all"]}
        width={large ? 48 : 32}
        height={large ? 48 : 32}
      />
    </div>
  )
}

export function ItemCard({ item }: { item: CatalogueItem }) {
  const { t } = useLanguage()
  const href = `/catalogue/${item.id}`
  return (
    <article className="catalogue-card">
      <ItemCover item={item} />
      <div className="catalogue-card-body">
        <ItemTag item={item} />
        <h3>
          <Link href={href}>{item.title}</Link>
        </h3>
        <p className="catalogue-card-meta">{itemMeta(item, t)}</p>
        {/* The title is the link for assistive tech; this repeats it for pointer users. */}
        <Link
          className="text-link catalogue-card-action"
          href={href}
          tabIndex={-1}
          aria-hidden="true"
        >
          {t(actionKey(item))}
          <Icon name="arrow" width={16} height={16} />
        </Link>
      </div>
    </article>
  )
}
