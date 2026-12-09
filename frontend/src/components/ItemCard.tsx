"use client"

import Link from "next/link"
import { Icon } from "@/components/Icon"
import { useLanguage } from "@/context/LanguageContext"
import { itemCoverUrl, type CatalogueFormat, type CatalogueItem } from "@/lib/publicCatalogue"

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
  if (item.format === "video" && item.has_file) return "catalogue.action.watch"
  if (item.format === "audio" && item.has_file) return "catalogue.action.listen"
  return "catalogue.action.view"
}

/** Watch and Listen open the details page at its player. */
export function itemHref(item: CatalogueItem): string {
  const key = actionKey(item)
  const toPlayer = key === "catalogue.action.watch" || key === "catalogue.action.listen"
  return `/catalogue/${item.id}${toPlayer ? "#player" : ""}`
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

/** The cover image, or a placeholder with the format icon when there is none. */
export function ItemCover({
  item,
  large = false,
  title,
}: {
  item: Pick<CatalogueItem, "id" | "format" | "has_cover"> & { language?: string }
  large?: boolean
  /** On the details page: the Figma placeholder, a beige card with the title. */
  title?: string
}) {
  const { t } = useLanguage()
  const src = itemCoverUrl(item)
  if (!src && title) {
    return (
      <div className="catalogue-cover catalogue-cover--placeholder catalogue-cover--large">
        <span className="catalogue-cover-kicker">{t("catalogue.detail.collection")}</span>
        <span className="catalogue-cover-title" lang={item.language}>
          {title}
        </span>
      </div>
    )
  }
  if (src) {
    return (
      <div
        className={`catalogue-cover catalogue-cover--image${large ? " catalogue-cover--large" : ""}`}
      >
        {/* Decorative: the title sits next to it. The API serves and caches it. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt="" loading="lazy" />
      </div>
    )
  }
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
  const href = itemHref(item)
  return (
    <article className="catalogue-item-card">
      <ItemCover item={item} />
      <div className="catalogue-item-body">
        <ItemTag item={item} />
        {/* The record's own language, so screen readers pronounce it right. */}
        <h3 lang={item.language}>
          <Link href={href}>{item.title}</Link>
        </h3>
        <p className="catalogue-item-meta">{itemMeta(item, t)}</p>
        {/* The title is the link for assistive tech; this repeats it for pointer users. */}
        <Link
          className="text-link catalogue-item-action"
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
