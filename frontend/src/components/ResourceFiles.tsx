"use client"

import Link from "next/link"
import { ChangeEvent, useCallback, useEffect, useRef, useState } from "react"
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
}: {
  resource: Resource | null
  onChange: (resource: Resource) => void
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
    if (resourceType) setKind(defaultKind(resourceType))
    void loadObjects()
  }, [loadObjects, resourceType])

  if (resource === null) {
    return (
      <section className="catalogue-info-card" aria-labelledby="resource-files-heading">
        <h2 id="resource-files-heading">Cover and digital files</h2>
        <p>Save the record first, then add a cover image and its digital files here.</p>
      </section>
    )
  }

  const current = resource
  const busy = coverBusy || progress !== null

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

  const accept = KIND_OPTIONS.find((option) => option.value === kind)?.accept ?? ""

  return (
    <section className="catalogue-info-card" aria-labelledby="resource-files-heading">
      <h2 id="resource-files-heading">Cover and digital files</h2>

      <h3 className="resource-files-title">Cover image</h3>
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
          className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
          onClick={() => coverInput.current?.click()}
          disabled={busy}
        >
          {coverBusy ? "Saving…" : current.has_cover ? "Replace cover" : "Add cover"}
        </button>
        {current.has_cover ? (
          <button
            type="button"
            className="catalogue-btn catalogue-btn-danger catalogue-btn-small"
            onClick={() =>
              void changeCover(() => removeResourceAsset(current.id, "cover"), "Cover removed.")
            }
            disabled={busy}
          >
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

      <h3 className="resource-files-title">Digital files</h3>
      {objects.length === 0 ? (
        <p className="catalogue-help">
          No digital files yet. Readers see &quot;Digital copy coming soon&quot;.
        </p>
      ) : (
        <ul className="resource-files-list" aria-label="Digital files">
          {objects.map((item) => (
            <li key={item.id} className="resource-files-item">
              <span className="resource-files-name">
                {item.label || item.kind_label}
                {item.role === "master" ? " (master)" : ""}
              </span>
              <span className="catalogue-help">
                {item.file_name
                  ? [item.file_name, formatSize(item.size), formatDuration(item.duration_seconds)]
                      .filter(Boolean)
                      .join(" · ")
                  : item.identifier}
              </span>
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
                      className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
                      onClick={() => pickFor(item)}
                      disabled={busy}
                    >
                      {item.status === "failed" ? "Retry upload" : "Upload file"}
                    </button>
                  ) : null}
                  <button
                    type="button"
                    className="catalogue-btn catalogue-btn-danger catalogue-btn-small"
                    onClick={() => void onRemove(item)}
                    disabled={busy}
                    aria-label={`Remove ${item.label || item.kind_label}`}
                  >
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
          <label className="catalogue-field">
            <span>File type</span>
            <select
              value={kind}
              onChange={(event) => setKind(event.target.value as ObjectKind)}
              disabled={busy}
            >
              {KIND_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label className="catalogue-field">
            <span>Label (optional)</span>
            <input
              value={label}
              onChange={(event) => setLabel(event.target.value)}
              placeholder="e.g. Part 1"
              maxLength={120}
              disabled={busy}
            />
          </label>
          <button
            type="button"
            className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
            onClick={() => pickFor(null)}
            disabled={busy}
          >
            {progress !== null ? "Uploading…" : "Add file"}
          </button>
          {progress !== null ? (
            <progress
              className="resource-files-progress"
              value={Math.round(progress * 100)}
              max={100}
              aria-label="Upload progress"
            />
          ) : null}
          <p className="catalogue-help">
            The server checks the real file type and stores a SHA-256 checksum. Readers can open the
            file once the record is published and their access allows.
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
