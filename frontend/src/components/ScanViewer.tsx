"use client"

import { useEffect, useRef, useState } from "react"
import { useLanguage } from "@/context/LanguageContext"
import { fill } from "@/lib/publicCatalogue"
import type { AuthUser } from "@/lib/roles"

export type ScanPage = { id: number; src: string; label: string }

const MIN_ZOOM = 0.5
const MAX_ZOOM = 4
const STEP = 0.25

/**
 * The on-screen mark for files flagged `watermark_required` (FR-ARC-004, ILMDAS-62):
 * who is looking and when. It is drawn over the viewer only; the file is not changed.
 */
export function watermarkText(user: AuthUser | null | undefined, guest: string, now = new Date()) {
  const name = user
    ? [user.first_name, user.last_name].filter(Boolean).join(" ") || user.username
    : guest
  return `IQQO · ${name} · ${now.toISOString().slice(0, 10)}`
}

/**
 * The scan viewer from the Figma "Archive review" frame: a dark stage with zoom,
 * previous and next page, and full screen. Each page is one image file, streamed from
 * an endpoint that checks access on every request. Used by the public item page and the
 * staff review page.
 */
export function ScanViewer({
  pages,
  title,
  watermark = null,
  page: controlledPage,
  onPageChange,
}: {
  pages: ScanPage[]
  title: string
  /** Text drawn over the scan, or null for none. */
  watermark?: string | null
  page?: number
  onPageChange?: (page: number) => void
}) {
  const { t } = useLanguage()
  const [ownPage, setOwnPage] = useState(0)
  const [zoom, setZoom] = useState(1)
  const [fullscreen, setFullscreen] = useState(false)
  const frame = useRef<HTMLDivElement>(null)

  const page = Math.min(controlledPage ?? ownPage, Math.max(pages.length - 1, 0))
  const current = pages[page]

  useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement === frame.current)
    document.addEventListener("fullscreenchange", onChange)
    return () => document.removeEventListener("fullscreenchange", onChange)
  }, [])

  if (!current) return null

  function goTo(next: number) {
    const clamped = Math.min(Math.max(next, 0), pages.length - 1)
    setOwnPage(clamped)
    setZoom(1)
    onPageChange?.(clamped)
  }

  function changeZoom(delta: number) {
    setZoom((value) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, value + delta)))
  }

  function toggleFullscreen() {
    if (document.fullscreenElement) void document.exitFullscreen?.()
    else void frame.current?.requestFullscreen?.()
  }

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.key === "ArrowRight") goTo(page + 1)
    else if (event.key === "ArrowLeft") goTo(page - 1)
    else if (event.key === "+" || event.key === "=") changeZoom(STEP)
    else if (event.key === "-") changeZoom(-STEP)
    else return
    event.preventDefault()
  }

  const pageLabel = fill(t("catalogue.scan.pageOf"), { n: page + 1, total: pages.length })

  return (
    <div
      ref={frame}
      className="scan-viewer"
      role="region"
      aria-label={fill(t("catalogue.scan.label"), { title })}
      tabIndex={-1}
      onKeyDown={onKeyDown}
    >
      <div className="scan-viewer-stage">
        <div className="scan-viewer-canvas" style={{ width: `${zoom * 100}%` }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            key={current.id}
            src={current.src}
            alt={current.label || pageLabel}
            draggable={false}
            onContextMenu={watermark ? (event) => event.preventDefault() : undefined}
          />
          {watermark ? (
            <div className="scan-viewer-watermark" aria-hidden="true" data-testid="watermark">
              {Array.from({ length: 12 }, (_, index) => (
                <span key={index}>{watermark}</span>
              ))}
            </div>
          ) : null}
        </div>
      </div>
      <div className="scan-viewer-bar">
        <div className="scan-viewer-group">
          <button
            type="button"
            onClick={() => goTo(page - 1)}
            disabled={page === 0}
            aria-label={t("catalogue.scan.previous")}
          >
            ‹
          </button>
          <span className="scan-viewer-page" aria-live="polite">
            {pageLabel}
          </span>
          <button
            type="button"
            onClick={() => goTo(page + 1)}
            disabled={page >= pages.length - 1}
            aria-label={t("catalogue.scan.next")}
          >
            ›
          </button>
        </div>
        <div className="scan-viewer-group">
          <button
            type="button"
            onClick={() => changeZoom(-STEP)}
            disabled={zoom <= MIN_ZOOM}
            aria-label={t("catalogue.scan.zoomOut")}
          >
            −
          </button>
          <button
            type="button"
            className="scan-viewer-zoom"
            onClick={() => setZoom(1)}
            aria-label={t("catalogue.scan.zoomReset")}
          >
            {Math.round(zoom * 100)}%
          </button>
          <button
            type="button"
            onClick={() => changeZoom(STEP)}
            disabled={zoom >= MAX_ZOOM}
            aria-label={t("catalogue.scan.zoomIn")}
          >
            +
          </button>
          <button type="button" onClick={toggleFullscreen}>
            {t(fullscreen ? "catalogue.player.exitFullscreen" : "catalogue.player.fullscreen")}
          </button>
        </div>
      </div>
    </div>
  )
}
