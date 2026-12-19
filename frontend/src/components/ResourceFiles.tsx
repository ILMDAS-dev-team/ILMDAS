"use client"

import Link from "next/link"
import { ChangeEvent, useCallback, useEffect, useRef, useState } from "react"
import { Icon } from "@/components/Icon"
import { useOptionalAuth } from "@/context/AuthContext"
import { errorMessage } from "@/lib/apiErrors"
import {
  ARCHIVE_UPLOAD_ROLES,
  deleteObject,
  fetchObjects,
  formatDuration,
  formatSize,
  KIND_OPTIONS,
  registerObject,
  updateObject,
  uploadObjectFile,
  type DigitalObject,
  type ObjectKind,
} from "@/lib/archive"
import {
  removeResourceAsset,
  resourceCoverUrl,
  uploadResourceAsset,
  type Resource,
  type ResourceType,
} from "@/lib/catalogue"

/** The file kind an archivist most likely adds for each record type. */
function defaultKind(type: ResourceType): ObjectKind {
  if (type === "video") return "video"
  if (type === "audio" || type === "audiobook") return "audio"
  if (type === "map" || type === "manuscript") return "image"
  return "pdf"
}

const OCR_STATUS_LABELS: Record<string, string> = {
  none: "No OCR",
  pending: "Pending review",
  approved: "Approved for search",
}

const FULLTEXT_STATUS_LABELS: Record<string, string> = {
  none: "Not indexed",
  pending: "Pending indexing",
  indexed: "Indexed for search",
}

const SCAN_STATUS_LABELS: Record<string, string> = {
  pending: "Not yet scanned",
  clean: "Scan clean",
  infected: "Malware detected",
  skipped: "Scan skipped",
}

function yesNo(value: boolean | null | undefined): string {
  if (value === true) return "Yes"
  if (value === false) return "No"
  return "—"
}

function kindIconName(kind: ObjectKind): string {
  if (kind === "video") return "play"
  if (kind === "audio") return "audio"
  if (kind === "image") return "image"
  return "file"
}

function scanLabel(item: Pick<DigitalObject, "scan_status" | "scan_label">): string {
  return item.scan_label || SCAN_STATUS_LABELS[item.scan_status ?? ""] || item.scan_status || "—"
}

/**
 * Cover image and the record's digital files (ILMDAS-40, ILMDAS-55, ILMDAS-56).
 *
 * Catalogue staff manage the cover. A record links to zero or more digital objects
 * (PDF, video, audio, images); every librarian sees them, but only Digital Archivists and
 * System Administrators may add, retry or remove them. Each change is stored at once.
 */
export function ResourceFiles({
  resource,
  onChange,
  allowedFormats = [],
  showDigital = true,
  defaultFormat = "",
  watermarkRequired = false,
}: {
  resource: Resource | null
  onChange: (resource: Resource) => void
  /** File kinds the selected configured type allows; empty means all kinds. */
  allowedFormats?: string[]
  /** Whether the selected type is digital-capable (covers can exist on any type). */
  showDigital?: boolean
  /** Preferred upload kind chosen in the resource form. */
  defaultFormat?: string
  /** Mark newly uploaded files for on-screen watermarking. */
  watermarkRequired?: boolean
}) {
  const auth = useOptionalAuth()
  const canUpload = ARCHIVE_UPLOAD_ROLES.some((role) => auth?.hasRole(role))

  const [coverBusy, setCoverBusy] = useState(false)
  const [objects, setObjects] = useState<DigitalObject[]>([])
  const [kind, setKind] = useState<ObjectKind>("pdf")
  const [label, setLabel] = useState("")
  const [progress, setProgress] = useState<number | null>(null)
  const [retrying, setRetrying] = useState<DigitalObject | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const coverInput = useRef<HTMLInputElement>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  const resourceId = resource?.id ?? null
  const resourceType = resource?.resource_type ?? null
  const kindOptions =
    allowedFormats.length > 0
      ? KIND_OPTIONS.filter((option) => allowedFormats.includes(option.value))
      : KIND_OPTIONS
  const usableKinds = kindOptions.length > 0 ? kindOptions : KIND_OPTIONS

  const loadObjects = useCallback(async () => {
    if (resourceId === null) return
    try {
      setObjects(await fetchObjects(resourceId))
    } catch (caught) {
      setError(errorMessage(caught, "The digital files could not be loaded."))
    }
  }, [resourceId])

  useEffect(() => {
    setObjects([])
    setError(null)
    setMessage(null)
    if (resourceType) {
      const preferred = defaultFormat || defaultKind(resourceType)
      setKind(
        usableKinds.some((option) => option.value === preferred)
          ? (preferred as ObjectKind)
          : usableKinds[0].value
      )
    }
    void loadObjects()
    // `allowedFormats` is a fresh array in most callers: compare its contents.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadObjects, resourceType, allowedFormats.join(","), defaultFormat])

  if (resource === null) {
    return (
      <section className="catalogue-info-card" aria-labelledby="resource-files-heading">
        <h2 id="resource-files-heading" className="resource-files-heading">
          <Icon name="layers" className="resource-files-icon" width={18} height={18} />
          Cover and digital files
        </h2>
        <p>Save the record first, then add a cover image and its digital files here.</p>
      </section>
    )
  }

  const current = resource
  const busy = coverBusy || progress !== null
  const showSystemMetadata =
    current.resource_type === "ebook" || current.has_file || objects.length > 0

  function begin() {
    setError(null)
    setMessage(null)
  }

  async function changeCover(action: () => Promise<Resource>, done: string) {
    begin()
    setCoverBusy(true)
    try {
      onChange(await action())
      setMessage(done)
    } catch (caught) {
      setError(errorMessage(caught, "The change could not be saved. Try again."))
    } finally {
      setCoverBusy(false)
    }
  }

  function onPickCover(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0]
    event.target.value = "" // the same file can be picked again after an error
    if (!picked) return
    void changeCover(() => uploadResourceAsset(current.id, "cover", picked), "Cover saved.")
  }

  /** Register a new object (or reuse the one being retried), then upload its file. */
  async function onPickFile(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0]
    event.target.value = ""
    if (!picked) return
    begin()
    setProgress(0)
    try {
      const target = retrying ?? (await registerObject(current.id, kind, label.trim()))
      const uploaded = await uploadObjectFile(target.id, picked, setProgress)
      if (watermarkRequired && !uploaded.watermark_required) {
        await updateObject(target.id, { watermark_required: true })
      }
      setMessage(`${uploaded.file_name} uploaded and checksum verified.`)
      setLabel("")
      onChange({ ...current, has_file: current.has_file || uploaded.is_deliverable })
    } catch (caught) {
      setError(errorMessage(caught, "The file could not be uploaded. Try again."))
    } finally {
      setProgress(null)
      setRetrying(null)
      await loadObjects()
    }
  }

  function pickFor(target: DigitalObject | null) {
    setRetrying(target)
    if (target) setKind(target.kind)
    // Let React apply the accept filter for the kind before the picker opens.
    setTimeout(() => fileInput.current?.click(), 0)
  }

  async function onRemove(target: DigitalObject) {
    begin()
    try {
      await deleteObject(target.id)
      setMessage("File removed.")
      const remaining = objects.filter((item) => item.id !== target.id)
      setObjects(remaining)
      onChange({ ...current, has_file: remaining.some((item) => item.is_deliverable) })
    } catch (caught) {
      setError(errorMessage(caught, "The file could not be removed."))
    }
  }

  const accept = usableKinds.find((option) => option.value === kind)?.accept ?? ""

  return (
    <section className="catalogue-info-card" aria-labelledby="resource-files-heading">
      <h2 id="resource-files-heading" className="resource-files-heading">
        <Icon name="layers" className="resource-files-icon" width={18} height={18} />
        Cover and digital files
      </h2>

      <h3 className="resource-files-title">
        <Icon name="image" className="resource-files-icon" width={16} height={16} />
        Cover image
      </h3>
      {current.has_cover ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          className="resource-files-cover"
          src={resourceCoverUrl(current.id, current.updated_at)}
          alt={`Cover of ${current.title}`}
        />
      ) : (
        <p className="catalogue-help">No cover yet. Readers see a placeholder.</p>
      )}
      <div className="resource-files-actions">
        <button
          type="button"
          className="catalogue-btn catalogue-btn-outline catalogue-btn-small resource-files-btn"
          onClick={() => coverInput.current?.click()}
          disabled={busy}
        >
          <Icon
            name={coverBusy ? "spinner" : "upload"}
            className={`resource-files-icon${coverBusy ? " resource-files-spinner" : ""}`}
            width={15}
            height={15}
          />
          {coverBusy ? "Saving…" : current.has_cover ? "Replace cover" : "Add cover"}
        </button>
        {current.has_cover ? (
          <button
            type="button"
            className="catalogue-btn catalogue-btn-danger catalogue-btn-small resource-files-btn"
            onClick={() =>
              void changeCover(() => removeResourceAsset(current.id, "cover"), "Cover removed.")
            }
            disabled={busy}
          >
            <Icon name="trash" className="resource-files-icon" width={15} height={15} />
            Remove cover
          </button>
        ) : null}
      </div>
      <input
        ref={coverInput}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        hidden
        aria-label="Cover image file"
        onChange={onPickCover}
      />
      <p className="catalogue-help">JPEG, PNG or WebP, up to 2 MB.</p>

      {showDigital ? (
        <>
          <h3 className="resource-files-title">
            <Icon name="digital" className="resource-files-icon" width={16} height={16} />
            Digital files
          </h3>
          {objects.length === 0 ? (
            <p className="catalogue-help">
              No digital files yet. Readers see &quot;Digital copy coming soon&quot;.
            </p>
          ) : (
            <ul className="resource-files-list" aria-label="Digital files">
              {objects.map((item) => (
                <li key={item.id} className="resource-files-item">
                  <span className="resource-files-name">
                    <Icon
                      name={kindIconName(item.kind)}
                      className="resource-files-icon"
                      width={15}
                      height={15}
                    />
                    {item.label || item.kind_label}
                    {item.role === "master" ? " (master)" : ""}
                  </span>
                  <span className="catalogue-help">
                    {item.file_name
                      ? [
                          item.file_name,
                          formatSize(item.size),
                          formatDuration(item.duration_seconds),
                        ]
                          .filter(Boolean)
                          .join(" · ")
                      : item.identifier}
                  </span>
                  {item.file_name ? (
                    <span className="catalogue-help resource-files-technical">
                      {[
                        item.sha256 ? `SHA-256 ${item.sha256}` : "",
                        item.pages !== null ? `${item.pages} pages` : "",
                        item.reflowable === true
                          ? "Reflowable"
                          : item.reflowable === false
                            ? "Fixed layout"
                            : "",
                        `Scan: ${scanLabel(item)}`,
                        `OCR: ${OCR_STATUS_LABELS[item.ocr_status] ?? item.ocr_status}`,
                        `Full text: ${
                          FULLTEXT_STATUS_LABELS[item.fulltext_index_status ?? ""] ?? "Not indexed"
                        }`,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  ) : null}
                  <span className={`resource-files-status resource-files-status-${item.status}`}>
                    {item.status_label}
                  </span>
                  {item.status === "failed" && item.failure_reason ? (
                    <span className="catalogue-error">{item.failure_reason}</span>
                  ) : null}
                  <Link href={`/staff/archive/${item.id}`}>Open in Archive</Link>
                  {canUpload ? (
                    <span className="resource-files-actions">
                      {item.status !== "complete" ? (
                        <button
                          type="button"
                          className="catalogue-btn catalogue-btn-outline catalogue-btn-small resource-files-btn"
                          onClick={() => pickFor(item)}
                          disabled={busy}
                        >
                          <Icon
                            name={item.status === "failed" ? "refresh" : "upload"}
                            className="resource-files-icon"
                            width={15}
                            height={15}
                          />
                          {item.status === "failed" ? "Retry upload" : "Upload file"}
                        </button>
                      ) : null}
                      <button
                        type="button"
                        className="catalogue-btn catalogue-btn-danger catalogue-btn-small resource-files-btn"
                        onClick={() => void onRemove(item)}
                        disabled={busy}
                        aria-label={`Remove ${item.label || item.kind_label}`}
                      >
                        <Icon name="trash" className="resource-files-icon" width={15} height={15} />
                        Remove
                      </button>
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          )}

          {canUpload ? (
            <div className="resource-files-add">
              <div className="resource-files-add-fields">
                <label className="catalogue-field">
                  <span className="resource-files-field-label">
                    <Icon
                      name={kindIconName(kind)}
                      className="resource-files-icon"
                      width={15}
                      height={15}
                    />
                    File type
                  </span>
                  <select
                    className="catalogue-input resource-files-control"
                    value={kind}
                    onChange={(event) => setKind(event.target.value as ObjectKind)}
                    disabled={busy}
                  >
                    {usableKinds.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="catalogue-field">
                  <span className="resource-files-field-label">
                    <Icon name="book" className="resource-files-icon" width={15} height={15} />
                    Label (optional)
                  </span>
                  <input
                    className="catalogue-input resource-files-control"
                    value={label}
                    onChange={(event) => setLabel(event.target.value)}
                    placeholder="e.g. Part 1"
                    maxLength={120}
                    disabled={busy}
                  />
                </label>
              </div>
              <button
                type="button"
                className="resource-files-upload-btn"
                onClick={() => pickFor(null)}
                disabled={busy}
              >
                <Icon
                  name={progress !== null ? "spinner" : "upload"}
                  className={`resource-files-icon${progress !== null ? " resource-files-spinner" : ""}`}
                  width={18}
                  height={18}
                />
                <span>{progress !== null ? "Uploading…" : "Add file"}</span>
              </button>
              {progress !== null ? (
                <div className="resource-files-progress-wrap">
                  <progress
                    className="resource-files-progress"
                    value={Math.round(progress * 100)}
                    max={100}
                    aria-label="Upload progress"
                  />
                  <span className="resource-files-progress-pct">
                    {Math.round(progress * 100)}%
                  </span>
                </div>
              ) : null}
              <p className="catalogue-help">
                The server checks the real file type and stores a SHA-256 checksum. Readers can open
                the file once the record is published and their access allows.
              </p>
            </div>
          ) : (
            <p className="catalogue-help">Only Digital Archivists can add or replace files.</p>
          )}
          <input
            ref={fileInput}
            type="file"
            accept={accept}
            hidden
            aria-label="Digital file"
            onChange={(event) => void onPickFile(event)}
          />
        </>
      ) : (
        <p className="catalogue-help">
          This resource type is not digital-capable, so it has no digital files.
        </p>
      )}

      {showSystemMetadata ? (
        <div className="resource-files-system" data-testid="system-file-metadata">
          <h3 className="resource-files-title">
            <Icon name="archive" className="resource-files-icon" width={16} height={16} />
            System-generated file metadata
          </h3>
          <p className="catalogue-help">
            Read-only values computed by the server from the stored file. They update when a file is
            uploaded or scanned.
          </p>
          <dl className="catalogue-status-list">
            <div>
              <dt>File name</dt>
              <dd>
                {current.file_name
                  ? [current.file_name, current.file_mime].filter(Boolean).join(" · ")
                  : "No file uploaded yet"}
              </dd>
            </div>
            <div>
              <dt>File size</dt>
              <dd>
                {current.file_size !== null && current.file_size !== undefined
                  ? formatSize(current.file_size)
                  : "—"}
              </dd>
            </div>
            <div>
              <dt>SHA-256 checksum</dt>
              <dd>
                <code>{current.file_sha256 || "—"}</code>
              </dd>
            </div>
            <div>
              <dt>Pages</dt>
              <dd>{current.pages ?? "—"}</dd>
            </div>
            <div>
              <dt>Reflowable</dt>
              <dd>{yesNo(current.reflowable)}</dd>
            </div>
            <div>
              <dt>Scan status</dt>
              <dd>
                {current.scan_status_label ||
                  SCAN_STATUS_LABELS[current.scan_status ?? ""] ||
                  current.scan_status ||
                  "—"}
              </dd>
            </div>
            <div>
              <dt>OCR status</dt>
              <dd>{OCR_STATUS_LABELS[current.ocr_status ?? ""] || current.ocr_status || "—"}</dd>
            </div>
            <div>
              <dt>Full-text index</dt>
              <dd>
                {FULLTEXT_STATUS_LABELS[current.fulltext_index_status ?? ""] ||
                  current.fulltext_index_status ||
                  "—"}
              </dd>
            </div>
            <div>
              <dt>Storage object key</dt>
              <dd>
                <code>{current.storage_object_key || "—"}</code>
              </dd>
            </div>
          </dl>
        </div>
      ) : null}

      {message ? (
        <p className="resource-files-message" role="status">
          {message}
        </p>
      ) : null}
      {error ? (
        <p className="catalogue-error" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  )
}
