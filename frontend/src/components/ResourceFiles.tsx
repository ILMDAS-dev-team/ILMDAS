"use client"

import { ChangeEvent, useRef, useState } from "react"
import { errorMessage } from "@/lib/apiErrors"
import {
  removeResourceAsset,
  resourceCoverUrl,
  uploadResourceAsset,
  type Resource,
  type ResourceUpload,
} from "@/lib/catalogue"

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}

/**
 * Cover image and e-book file for a saved record (ILMDAS-55). Each change is stored at
 * once, separately from Save: the API checks the real file type and size.
 */
export function ResourceFiles({
  resource,
  onChange,
}: {
  resource: Resource | null
  onChange: (resource: Resource) => void
}) {
  const [busy, setBusy] = useState<ResourceUpload | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const coverInput = useRef<HTMLInputElement>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  if (resource === null) {
    return (
      <section className="catalogue-info-card" aria-labelledby="resource-files-heading">
        <h2 id="resource-files-heading">Cover and e-book file</h2>
        <p>Save the record first, then add a cover image and the e-book PDF here.</p>
      </section>
    )
  }

  const current = resource
  const isEbook = current.resource_type === "ebook"

  async function run(kind: ResourceUpload, action: () => Promise<Resource>, done: string) {
    setError(null)
    setMessage(null)
    setBusy(kind)
    try {
      onChange(await action())
      setMessage(done)
    } catch (caught) {
      setError(errorMessage(caught, "The change could not be saved. Try again."))
    } finally {
      setBusy(null)
    }
  }

  function onPick(kind: ResourceUpload) {
    return (event: ChangeEvent<HTMLInputElement>) => {
      const picked = event.target.files?.[0]
      event.target.value = "" // the same file can be picked again after an error
      if (!picked) return
      void run(
        kind,
        () => uploadResourceAsset(current.id, kind, picked),
        kind === "cover" ? "Cover saved." : "E-book file saved."
      )
    }
  }

  return (
    <section className="catalogue-info-card" aria-labelledby="resource-files-heading">
      <h2 id="resource-files-heading">Cover and e-book file</h2>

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
          disabled={busy !== null}
        >
          {busy === "cover" ? "Saving…" : current.has_cover ? "Replace cover" : "Add cover"}
        </button>
        {current.has_cover ? (
          <button
            type="button"
            className="catalogue-btn catalogue-btn-danger catalogue-btn-small"
            onClick={() =>
              void run("cover", () => removeResourceAsset(current.id, "cover"), "Cover removed.")
            }
            disabled={busy !== null}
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
        onChange={onPick("cover")}
      />
      <p className="catalogue-help">JPEG, PNG or WebP, up to 2 MB.</p>

      <h3 className="resource-files-title">E-book file</h3>
      {!isEbook ? (
        <p className="catalogue-help">Only e-books can be read online for now.</p>
      ) : (
        <>
          {current.has_file ? (
            <p className="resource-files-name">
              {current.file_name} · {formatSize(current.file_size)}
            </p>
          ) : (
            <p className="catalogue-help">
              No file yet. Readers see &quot;Digital copy coming soon&quot;.
            </p>
          )}
          <div className="resource-files-actions">
            <button
              type="button"
              className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
              onClick={() => fileInput.current?.click()}
              disabled={busy !== null}
            >
              {busy === "file" ? "Uploading…" : current.has_file ? "Replace PDF" : "Upload PDF"}
            </button>
            {current.has_file ? (
              <button
                type="button"
                className="catalogue-btn catalogue-btn-danger catalogue-btn-small"
                onClick={() =>
                  void run("file", () => removeResourceAsset(current.id, "file"), "File removed.")
                }
                disabled={busy !== null}
              >
                Remove file
              </button>
            ) : null}
          </div>
          <input
            ref={fileInput}
            type="file"
            accept="application/pdf"
            hidden
            aria-label="E-book PDF file"
            onChange={onPick("file")}
          />
          <p className="catalogue-help">
            PDF only. Readers open it online when the record is published and their access allows.
          </p>
        </>
      )}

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
