"use client"

import { useState } from "react"
import { ScanViewer, watermarkText } from "@/components/ScanViewer"
import { useOptionalAuth } from "@/context/AuthContext"
import { useLanguage } from "@/context/LanguageContext"
import { itemMediaUrl, type CatalogueItemDetail, type ItemMedia } from "@/lib/publicCatalogue"

/**
 * Scans of an archive item with their approved transcription beside them (FR-ARC-007).
 * Only files this reader may open are passed in; the transcript comes from the server
 * only once an archivist has approved it, and only for readers who may open the file.
 */
export function ArchiveScans({
  item,
  scans,
  anchor = true,
}: {
  item: CatalogueItemDetail
  scans: ItemMedia[]
  /** Whether cards' `#player` links land here (not when a recording player is above). */
  anchor?: boolean
}) {
  const { t } = useLanguage()
  const auth = useOptionalAuth()
  const [page, setPage] = useState(0)
  const current = scans[Math.min(page, scans.length - 1)]
  if (!current) return null

  const watermark = current.watermark_required
    ? watermarkText(auth?.user, t("catalogue.scan.guest"))
    : null
  const transcript = current.transcript ?? ""

  return (
    <section id={anchor ? "player" : undefined} className="archive-scans" tabIndex={-1}>
      <ScanViewer
        title={item.title}
        pages={scans.map((scan) => ({
          id: scan.id,
          src: itemMediaUrl(item.id, scan.id),
          label: scan.label,
        }))}
        page={page}
        onPageChange={setPage}
        watermark={watermark}
      />
      <aside className="archive-scans-text" aria-label={t("catalogue.scan.transcript")}>
        <h2>{t("catalogue.scan.transcript")}</h2>
        {transcript ? (
          <>
            <p className="archive-scans-note">{t("catalogue.scan.transcriptApproved")}</p>
            <div className="archive-scans-body" lang={item.language}>
              {transcript}
            </div>
          </>
        ) : (
          <p className="archive-scans-note">{t("catalogue.scan.noTranscript")}</p>
        )}
      </aside>
    </section>
  )
}
