"use client"

import Link from "next/link"
import { useEffect, useRef, useState } from "react"
import { useLanguage } from "@/context/LanguageContext"
import {
  fill,
  itemCoverUrl,
  itemMediaUrl,
  type CatalogueItemDetail,
  type ItemMedia,
} from "@/lib/publicCatalogue"

const SPEEDS = [0.75, 1, 1.25, 1.5, 2]

function formatDuration(seconds: number | null): string {
  if (seconds === null) return ""
  const total = Math.round(seconds)
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = String(total % 60).padStart(2, "0")
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`
}

/**
 * The full-width player band on an item page: video, audio or a scan, with full screen,
 * playback speed and a part picker. The file streams from the API, which checks access
 * on every request and answers byte ranges so the reader can skip ahead (ILMDAS-61).
 * A reader who may not open the file sees why, with the way to get access.
 */
export function MediaPlayer({
  item,
  media,
  compact = false,
}: {
  item: CatalogueItemDetail
  media: ItemMedia[]
  /** The featured player on the Video and Audio tabs: no toolbar. */
  compact?: boolean
}) {
  const { t } = useLanguage()
  const [index, setIndex] = useState(0)
  const [speed, setSpeed] = useState(1)
  const [fullscreen, setFullscreen] = useState(false)
  const frame = useRef<HTMLDivElement>(null)
  const player = useRef<HTMLVideoElement & HTMLAudioElement>(null)

  const current = media[Math.min(index, media.length - 1)]
  const cover = itemCoverUrl(item)

  useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement === frame.current)
    document.addEventListener("fullscreenchange", onChange)
    return () => document.removeEventListener("fullscreenchange", onChange)
  }, [])

  // Cards link to `#player`: bring the player into view and give it focus.
  useEffect(() => {
    if (compact || window.location.hash !== "#player") return
    frame.current?.scrollIntoView?.({ block: "start" })
    frame.current?.focus({ preventScroll: true })
  }, [compact])

  useEffect(() => {
    if (player.current) player.current.playbackRate = speed
  }, [speed, index])

  if (!current) return null

  function toggleFullscreen() {
    if (document.fullscreenElement) void document.exitFullscreen?.()
    else void frame.current?.requestFullscreen?.()
  }

  const src = itemMediaUrl(item.id, current.id)
  const label = fill(t(`catalogue.player.${current.kind}Label`), { title: item.title })

  let body
  if (!current.can_open) {
    const reason = item.access.can_read ? "staff_only" : item.access.reason
    body = (
      <div className="media-player-locked" role="note">
        {cover ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={cover} alt="" />
        ) : null}
        <div>
          <strong>{t("catalogue.player.locked")}</strong>
          <p>{t(`catalogue.access.reason.${reason}`)}</p>
          {reason === "sign_in" ? (
            <Link
              className="button button--gold"
              href={`/login?next=${encodeURIComponent(`/catalogue/${item.id}`)}`}
            >
              {t("catalogue.access.signIn")}
            </Link>
          ) : reason === "no_membership" || reason === "not_in_plan" ? (
            <Link className="button button--gold" href="/membership">
              {t("catalogue.access.seePlans")}
            </Link>
          ) : null}
        </div>
      </div>
    )
  } else if (current.kind === "video") {
    body = (
      <video
        key={current.id}
        ref={player}
        className="media-player-video"
        src={src}
        poster={cover ?? undefined}
        controls
        playsInline
        preload="metadata"
        controlsList="nodownload"
        aria-label={label}
      >
        {t("catalogue.player.unsupported")}
      </video>
    )
  } else if (current.kind === "audio") {
    body = (
      <div className="media-player-audio">
        {cover ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={cover} alt="" />
        ) : (
          <div className="media-player-audio-art" aria-hidden="true" lang={item.language}>
            {item.title}
          </div>
        )}
        <div className="media-player-audio-main">
          <p className="media-player-audio-title" lang={item.language}>
            {current.label || item.title}
          </p>
          <audio
            key={current.id}
            ref={player}
            src={src}
            controls
            preload="metadata"
            controlsList="nodownload"
            aria-label={label}
          >
            {t("catalogue.player.unsupported")}
          </audio>
        </div>
      </div>
    )
  } else {
    body = (
      // eslint-disable-next-line @next/next/no-img-element
      <img key={current.id} className="media-player-image" src={src} alt={label} />
    )
  }

  return (
    <div
      ref={frame}
      id={compact ? undefined : "player"}
      tabIndex={-1}
      className={`media-player media-player--${current.kind}${compact ? " media-player--compact" : ""}`}
      aria-label={label}
      role="region"
    >
      <div className="media-player-stage">{body}</div>
      {compact ? null : (
        <div className="media-player-bar">
          {media.length > 1 ? (
            <label>
              <span>{t("catalogue.player.part")}</span>
              <select value={index} onChange={(event) => setIndex(Number(event.target.value))}>
                {media.map((part, position) => (
                  <option key={part.id} value={position}>
                    {[
                      part.label || fill(t("catalogue.player.partN"), { n: position + 1 }),
                      formatDuration(part.duration_seconds),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </option>
                ))}
              </select>
            </label>
          ) : current.duration_seconds ? (
            <span className="media-player-duration">
              {formatDuration(current.duration_seconds)}
            </span>
          ) : null}
          {current.can_open && current.kind !== "image" ? (
            <label>
              <span>{t("catalogue.player.speed")}</span>
              <select value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
                {SPEEDS.map((value) => (
                  <option key={value} value={value}>
                    {value}×
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <button type="button" className="media-player-fullscreen" onClick={toggleFullscreen}>
            {t(fullscreen ? "catalogue.player.exitFullscreen" : "catalogue.player.fullscreen")}
          </button>
        </div>
      )}
    </div>
  )
}
