"use client"

import Link from "next/link"
import { FormEvent, useCallback, useEffect, useState } from "react"
import { fixityLabel, fixityTone, ocrTone } from "@/components/ArchiveWorkspace"
import { ScanViewer, watermarkText } from "@/components/ScanViewer"
import { useOptionalAuth } from "@/context/AuthContext"
import { errorMessage } from "@/lib/apiErrors"
import {
  approveTranscript,
  ARCHIVE_UPLOAD_ROLES,
  checkFixity,
  fetchObject,
  formatDuration,
  formatSize,
  KIND_OPTIONS,
  objectContentUrl,
  saveTranscript,
  updateObject,
  uploadObjectFile,
  type DigitalObject,
  type ObjectDetails,
} from "@/lib/archive"

const ACCESS_OPTIONS = [
  { value: "", label: "Same as the record" },
  { value: "public", label: "Public" },
  { value: "member", label: "Members only" },
  { value: "restricted", label: "Restricted" },
  { value: "staff", label: "Staff only" },
]

function formatDate(value: string | null): string {
  if (!value) return ""
  return new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
}

/**
 * One digital object, laid out as the Figma "Archive review" frame: the file in a dark
 * viewer, then cards for integrity, text review and details (ILMDAS-59, ILMDAS-60,
 * FR-ARC-002, FR-ARC-004). Masters and drafts open here for staff only.
 */
export function ArchiveReview({ id }: { id: number }) {
  const auth = useOptionalAuth()
  const canEdit = ARCHIVE_UPLOAD_ROLES.some((role) => auth?.hasRole(role))
  const [obj, setObj] = useState<DigitalObject | null>(null)
  const [error, setError] = useState("")

  const load = useCallback(async () => {
    setError("")
    try {
      setObj(await fetchObject(id))
    } catch (err) {
      setError(errorMessage(err, "The digital file could not be loaded."))
    }
  }, [id])

  useEffect(() => {
    void load()
  }, [load])

  if (error) {
    return (
      <div className="archive-review">
        <p className="catalogue-error" role="alert">
          {error}
        </p>
        <Link href="/staff/archive">Back to the archive</Link>
      </div>
    )
  }
  if (!obj) return <p>Loading…</p>

  return (
    <div className="archive-review">
      <nav className="catalogue-breadcrumb" aria-label="Breadcrumb">
        <ol>
          <li>
            <Link href="/staff/archive">Archive</Link>
          </li>
          <li>
            <span aria-current="page">{obj.identifier}</span>
          </li>
        </ol>
      </nav>
      <header className="archive-review-header">
        <h1>{obj.resource_title}</h1>
        <p className="catalogue-help">
          {[obj.identifier, obj.label, obj.kind_label, obj.role_label, obj.resource_identifier]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </header>

      <div className="archive-review-layout">
        <div className="archive-review-viewer">
          <FileViewer obj={obj} watermark={watermarkText(auth?.user, "Guest")} />
          <p className="catalogue-help">
            {[
              obj.file_name,
              obj.size ? formatSize(obj.size) : "",
              obj.mime,
              formatDuration(obj.duration_seconds),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
        <div className="archive-review-cards">
          <IntegrityCard obj={obj} canEdit={canEdit} onChange={setObj} />
          <TextCard obj={obj} canEdit={canEdit} onChange={setObj} />
          <DetailsCard obj={obj} canEdit={canEdit} onChange={setObj} />
          {canEdit ? <UploadCard obj={obj} onChange={setObj} /> : null}
        </div>
      </div>
    </div>
  )
}

function FileViewer({ obj, watermark }: { obj: DigitalObject; watermark: string }) {
  if (!obj.sha256) {
    return (
      <div className="archive-review-empty">
        <p>No file is stored yet. Upload one below.</p>
      </div>
    )
  }
  const src = objectContentUrl(obj.id)
  if (obj.kind === "image") {
    return (
      <ScanViewer
        title={obj.resource_title}
        pages={[{ id: obj.id, src, label: obj.label }]}
        watermark={obj.watermark_required ? watermark : null}
      />
    )
  }
  if (obj.kind === "video") {
    return (
      <video className="archive-review-media" src={src} controls preload="metadata">
        Your browser can&apos;t play this file.
      </video>
    )
  }
  if (obj.kind === "audio") {
    return (
      <audio className="archive-review-media" src={src} controls preload="metadata">
        Your browser can&apos;t play this file.
      </audio>
    )
  }
  if (obj.kind === "pdf") {
    return <iframe className="archive-review-pdf" src={src} title={obj.resource_title} />
  }
  return (
    <div className="archive-review-empty">
      <p>EPUB files are stored but not shown here.</p>
    </div>
  )
}

type CardProps = {
  obj: DigitalObject
  canEdit: boolean
  onChange: (obj: DigitalObject) => void
}

function IntegrityCard({ obj, canEdit, onChange }: CardProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function check() {
    setBusy(true)
    setError("")
    try {
      onChange(await checkFixity(obj.id))
    } catch (err) {
      setError(errorMessage(err, "The file could not be checked."))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="catalogue-info-card" aria-labelledby="integrity-heading">
      <h2 id="integrity-heading">Integrity</h2>
      <p>
        <span className={`archive-chip archive-chip-${fixityTone(obj.fixity_ok)}`}>
          {fixityLabel(obj.fixity_ok)}
        </span>
      </p>
      {obj.sha256 ? (
        <p className="catalogue-help archive-hash" title={obj.sha256}>
          SHA-256 {obj.sha256.slice(0, 16)}…
        </p>
      ) : null}
      {obj.fixity_checked_at ? (
        <p className="catalogue-help">Last checked {formatDate(obj.fixity_checked_at)}</p>
      ) : null}
      {obj.fixity_ok === false ? (
        <p className="catalogue-error">
          The stored file no longer matches its checksum. Replace it from a good copy.
        </p>
      ) : null}
      {error ? (
        <p className="catalogue-error" role="alert">
          {error}
        </p>
      ) : null}
      {canEdit && obj.sha256 ? (
        <button
          type="button"
          className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
          onClick={check}
          disabled={busy}
        >
          {busy ? "Checking…" : "Check now"}
        </button>
      ) : null}
    </section>
  )
}

function TextCard({ obj, canEdit, onChange }: CardProps) {
  const [text, setText] = useState(obj.transcript)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [note, setNote] = useState("")
  const changed = text.trim() !== obj.transcript

  useEffect(() => setText(obj.transcript), [obj.transcript])

  async function run(action: () => Promise<DigitalObject>, done: string) {
    setBusy(true)
    setError("")
    setNote("")
    try {
      onChange(await action())
      setNote(done)
    } catch (err) {
      setError(errorMessage(err, "The text could not be saved."))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="catalogue-info-card" aria-labelledby="text-heading">
      <h2 id="text-heading">Review text</h2>
      <p>
        <span className={`archive-chip archive-chip-${ocrTone(obj.ocr_status)}`}>
          {obj.ocr_status_label}
        </span>
      </p>
      {obj.ocr_status === "approved" && obj.ocr_reviewed_at ? (
        <p className="catalogue-help">
          Approved by {obj.ocr_reviewed_by_name || "an archivist"} on{" "}
          {formatDate(obj.ocr_reviewed_at)}. Readers who may open the file can search and read it.
        </p>
      ) : (
        <p className="catalogue-help">
          Machine reading is not switched on yet: type or paste the text. It stays out of search
          until it is approved.
        </p>
      )}
      <label className="archive-text-label">
        <span>Text</span>
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          rows={10}
          readOnly={!canEdit}
          maxLength={200000}
        />
      </label>
      {error ? (
        <p className="catalogue-error" role="alert">
          {error}
        </p>
      ) : null}
      {note ? (
        <p className="catalogue-help" role="status">
          {note}
        </p>
      ) : null}
      {canEdit ? (
        <div className="resource-files-actions">
          <button
            type="button"
            className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
            disabled={busy || !changed}
            onClick={() => run(() => saveTranscript(obj.id, text), "Saved. It is pending review.")}
          >
            Save text
          </button>
          <button
            type="button"
            className="catalogue-btn catalogue-btn-small"
            disabled={busy || changed || obj.ocr_status !== "pending"}
            onClick={() => run(() => approveTranscript(obj.id), "Approved for search.")}
          >
            Approve for search
          </button>
        </div>
      ) : null}
    </section>
  )
}

function DetailsCard({ obj, canEdit, onChange }: CardProps) {
  const [form, setForm] = useState<ObjectDetails>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [note, setNote] = useState("")
  const value = <K extends keyof ObjectDetails>(name: K) =>
    (form[name] ?? obj[name]) as DigitalObject[K]

  function set<K extends keyof ObjectDetails>(name: K, next: ObjectDetails[K]) {
    setNote("")
    setForm((current) => ({ ...current, [name]: next }))
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError("")
    try {
      onChange(await updateObject(obj.id, form))
      setForm({})
      setNote("Saved.")
    } catch (err) {
      setError(errorMessage(err, "The details could not be saved."))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="catalogue-info-card archive-details" onSubmit={onSubmit}>
      <h2>Details</h2>
      <fieldset disabled={!canEdit || busy}>
        <label>
          <span>Label</span>
          <input
            value={value("label")}
            maxLength={120}
            onChange={(event) => set("label", event.target.value)}
          />
        </label>
        <label>
          <span>Access</span>
          <select
            value={value("access_level")}
            onChange={(event) =>
              set("access_level", event.target.value as DigitalObject["access_level"])
            }
          >
            {ACCESS_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <small className="catalogue-help">
            A file can be stricter than its record, never more open.
          </small>
        </label>
        <label className="archive-check">
          <input
            type="checkbox"
            checked={value("watermark_required")}
            onChange={(event) => set("watermark_required", event.target.checked)}
          />
          <span>Show a watermark with the reader&apos;s name and date</span>
        </label>
        <label>
          <span>Rights statement</span>
          <input
            value={value("rights_statement")}
            onChange={(event) => set("rights_statement", event.target.value)}
          />
        </label>
        <label>
          <span>Attribution</span>
          <input
            value={value("attribution")}
            onChange={(event) => set("attribution", event.target.value)}
          />
        </label>
        <label>
          <span>Source URL</span>
          <input
            type="url"
            value={value("source_url")}
            onChange={(event) => set("source_url", event.target.value)}
          />
        </label>
      </fieldset>
      {error ? (
        <p className="catalogue-error" role="alert">
          {error}
        </p>
      ) : null}
      {note ? (
        <p className="catalogue-help" role="status">
          {note}
        </p>
      ) : null}
      {canEdit ? (
        <button
          type="submit"
          className="catalogue-btn catalogue-btn-small"
          disabled={busy || Object.keys(form).length === 0}
        >
          Save details
        </button>
      ) : null}
    </form>
  )
}

function UploadCard({ obj, onChange }: { obj: DigitalObject; onChange: CardProps["onChange"] }) {
  const [file, setFile] = useState<File | null>(null)
  const [progress, setProgress] = useState<number | null>(null)
  const [error, setError] = useState("")
  const accept = KIND_OPTIONS.find((option) => option.value === obj.kind)?.accept
  const retry = obj.status === "failed" || !obj.sha256

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (!file) return
    setError("")
    setProgress(0)
    try {
      onChange(await uploadObjectFile(obj.id, file, setProgress))
      setFile(null)
    } catch (err) {
      setError(errorMessage(err, "The file could not be uploaded."))
      void fetchObject(obj.id).then(onChange, () => undefined)
    } finally {
      setProgress(null)
    }
  }

  return (
    <form id="upload" className="catalogue-info-card" onSubmit={onSubmit}>
      <h2>{retry ? "Upload the file" : "Replace the file"}</h2>
      {obj.status === "failed" ? (
        <p className="catalogue-error">Last upload failed: {obj.failure_reason}</p>
      ) : null}
      <label>
        <span>File</span>
        <input
          type="file"
          accept={accept}
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
      </label>
      {progress !== null ? (
        <progress value={progress} max={1} aria-label="Upload progress">
          {Math.round(progress * 100)}%
        </progress>
      ) : null}
      {error ? (
        <p className="catalogue-error" role="alert">
          {error}
        </p>
      ) : null}
      <button
        type="submit"
        className="catalogue-btn catalogue-btn-small"
        disabled={!file || progress !== null}
      >
        {retry ? "Upload" : "Replace"}
      </button>
    </form>
  )
}
