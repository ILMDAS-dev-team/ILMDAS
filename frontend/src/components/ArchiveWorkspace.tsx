"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { FormEvent, useCallback, useEffect, useState } from "react"
import { useOptionalAuth } from "@/context/AuthContext"
import { errorMessage } from "@/lib/apiErrors"
import {
  ARCHIVE_UPLOAD_ROLES,
  fetchWorkspace,
  KIND_OPTIONS,
  registerObject,
  uploadObjectFile,
  type DigitalObject,
  type ObjectKind,
  type ObjectPage,
  type WorkspaceFilters,
} from "@/lib/archive"
import { fetchResources, type Resource } from "@/lib/catalogue"

const STATUS_OPTIONS = [
  { value: "", label: "Any status" },
  { value: "complete", label: "Complete" },
  { value: "pending", label: "Uploading" },
  { value: "failed", label: "Failed" },
]

const OCR_OPTIONS = [
  { value: "", label: "Any text status" },
  { value: "none", label: "No text yet" },
  { value: "pending", label: "Pending review" },
  { value: "approved", label: "Approved for search" },
]

const FIXITY_OPTIONS = [
  { value: "", label: "Any integrity" },
  { value: "ok", label: "Checksum verified" },
  { value: "mismatch", label: "Mismatch" },
  { value: "unchecked", label: "Not checked yet" },
]

export function fixityLabel(ok: boolean | null): string {
  if (ok === null) return "Not checked yet"
  return ok ? "Checksum verified" : "Mismatch"
}

export function fixityTone(ok: boolean | null): string {
  if (ok === null) return "muted"
  return ok ? "ok" : "bad"
}

export function ocrTone(status: DigitalObject["ocr_status"]): string {
  if (status === "approved") return "ok"
  return status === "pending" ? "warn" : "muted"
}

function statusTone(status: DigitalObject["status"]): string {
  if (status === "failed") return "bad"
  return status === "complete" ? "ok" : "muted"
}

/**
 * The staff Archive workspace (Figma "Archive", ILMDAS-58): every digital object with
 * its upload, text and integrity state. Failed uploads show why, with a way to retry.
 * Librarians may look; Digital Archivists and administrators register and upload.
 */
export function ArchiveWorkspace() {
  const auth = useOptionalAuth()
  const canUpload = ARCHIVE_UPLOAD_ROLES.some((role) => auth?.hasRole(role))
  const [filters, setFilters] = useState<WorkspaceFilters>({ page: 1 })
  const [search, setSearch] = useState("")
  const [data, setData] = useState<ObjectPage | null>(null)
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      setData(await fetchWorkspace(filters))
    } catch (err) {
      setError(errorMessage(err, "The archive objects could not be loaded."))
    } finally {
      setLoading(false)
    }
  }, [filters])

  useEffect(() => {
    void load()
  }, [load])

  function setFilter(name: keyof WorkspaceFilters, value: string) {
    setFilters((current) => ({ ...current, [name]: value, page: 1 }))
  }

  function onSearch(event: FormEvent) {
    event.preventDefault()
    setFilter("q", search.trim())
  }

  return (
    <div className="archive-workspace">
      <header>
        <h1>Archive</h1>
        <p className="catalogue-help">
          Digital files of catalogue records: uploads, text review and integrity checks.
        </p>
      </header>

      {canUpload ? <RegisterFile /> : null}

      <form className="archive-filters" onSubmit={onSearch} role="search">
        <label>
          <span>Search</span>
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Record title or identifier"
          />
        </label>
        <FilterSelect
          label="Status"
          value={filters.status ?? ""}
          options={STATUS_OPTIONS}
          onChange={(value) => setFilter("status", value)}
        />
        <FilterSelect
          label="Kind"
          value={filters.kind ?? ""}
          options={[
            { value: "", label: "Any kind" },
            ...KIND_OPTIONS.map((kind) => ({ value: kind.value, label: kind.label })),
          ]}
          onChange={(value) => setFilter("kind", value)}
        />
        <FilterSelect
          label="Text"
          value={filters.ocr_status ?? ""}
          options={OCR_OPTIONS}
          onChange={(value) => setFilter("ocr_status", value)}
        />
        <FilterSelect
          label="Integrity"
          value={filters.fixity ?? ""}
          options={FIXITY_OPTIONS}
          onChange={(value) => setFilter("fixity", value)}
        />
        <button type="submit" className="catalogue-btn catalogue-btn-outline">
          Search
        </button>
      </form>

      {error ? (
        <p className="catalogue-error" role="alert">
          {error}{" "}
          <button type="button" className="catalogue-btn catalogue-btn-small" onClick={load}>
            Try again
          </button>
        </p>
      ) : null}
      {loading && !data ? <p>Loading…</p> : null}
      {data ? (
        <>
          <p className="catalogue-help" aria-live="polite">
            {data.count === 1 ? "1 file" : `${data.count} files`}
          </p>
          {data.results.length === 0 ? (
            <p>No files match these filters.</p>
          ) : (
            <div className="archive-table-wrap">
              <table className="archive-table">
                <thead>
                  <tr>
                    <th scope="col">File</th>
                    <th scope="col">Record</th>
                    <th scope="col">Kind</th>
                    <th scope="col">Upload</th>
                    <th scope="col">Text</th>
                    <th scope="col">Integrity</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((obj) => (
                    <ObjectRow key={obj.id} obj={obj} canUpload={canUpload} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {data.total_pages > 1 ? (
            <nav className="archive-pages" aria-label="Pages">
              <button
                type="button"
                className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
                disabled={data.page <= 1}
                onClick={() => setFilters((current) => ({ ...current, page: data.page - 1 }))}
              >
                Previous
              </button>
              <span>
                Page {data.page} of {data.total_pages}
              </span>
              <button
                type="button"
                className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
                disabled={data.page >= data.total_pages}
                onClick={() => setFilters((current) => ({ ...current, page: data.page + 1 }))}
              >
                Next
              </button>
            </nav>
          ) : null}
        </>
      ) : null}
    </div>
  )
}

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: string
  options: { value: string; label: string }[]
  onChange: (value: string) => void
}) {
  return (
    <label>
      <span>{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  )
}

function ObjectRow({ obj, canUpload }: { obj: DigitalObject; canUpload: boolean }) {
  const href = `/staff/archive/${obj.id}`
  return (
    <tr>
      <td>
        <Link href={href}>{obj.identifier}</Link>
        {obj.label ? <span className="catalogue-help"> · {obj.label}</span> : null}
        {obj.role === "master" ? (
          <span className="archive-chip archive-chip-muted">Master</span>
        ) : null}
      </td>
      <td>
        {obj.resource_title}
        <span className="catalogue-help archive-cell-sub">{obj.resource_identifier}</span>
      </td>
      <td>{obj.kind_label}</td>
      <td>
        <span className={`archive-chip archive-chip-${statusTone(obj.status)}`}>
          {obj.status_label}
        </span>
        {obj.status === "failed" ? (
          <span className="archive-cell-sub">
            <span className="catalogue-error">{obj.failure_reason}</span>{" "}
            {canUpload ? <Link href={`${href}#upload`}>Retry</Link> : null}
          </span>
        ) : null}
      </td>
      <td>
        <span className={`archive-chip archive-chip-${ocrTone(obj.ocr_status)}`}>
          {obj.ocr_status_label}
        </span>
      </td>
      <td>
        <span className={`archive-chip archive-chip-${fixityTone(obj.fixity_ok)}`}>
          {fixityLabel(obj.fixity_ok)}
        </span>
      </td>
    </tr>
  )
}

function optionText(resource: Resource): string {
  return `${resource.identifier} — ${resource.title}`
}

/** Register a file against a record and upload it, then open its review page (ILMDAS-208). */
function RegisterFile() {
  const router = useRouter()
  const [open, setOpen] = useState(false)
  const [records, setRecords] = useState<Resource[] | null>(null)
  const [record, setRecord] = useState("")
  const [kind, setKind] = useState<ObjectKind>("image")
  const [label, setLabel] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [progress, setProgress] = useState<number | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    if (!open || records) return
    fetchResources()
      .then(setRecords)
      .catch((err) => setError(errorMessage(err, "The records could not be loaded.")))
  }, [open, records])

  const chosen = records?.find((resource) => optionText(resource) === record)

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setError("")
    if (!chosen) {
      setError("Choose a record from the list.")
      return
    }
    if (!file) {
      setError("Choose a file to upload.")
      return
    }
    let registered: DigitalObject | null = null
    try {
      registered = await registerObject(chosen.id, kind, label.trim())
      setProgress(0)
      await uploadObjectFile(registered.id, file, setProgress)
      router.push(`/staff/archive/${registered.id}`)
    } catch (err) {
      setProgress(null)
      const message = errorMessage(err, "The file could not be uploaded.")
      // The object stays registered as failed, so it can be retried from its page.
      setError(registered ? `${message} It is kept as ${registered.identifier} to retry.` : message)
    }
  }

  if (!open) {
    return (
      <p>
        <button type="button" className="catalogue-btn" onClick={() => setOpen(true)}>
          + Register and upload a file
        </button>
      </p>
    )
  }

  const accept = KIND_OPTIONS.find((option) => option.value === kind)?.accept
  return (
    <form className="catalogue-info-card archive-register" onSubmit={onSubmit}>
      <h2>Register and upload a file</h2>
      <label>
        <span>Record</span>
        <input
          list="archive-records"
          value={record}
          onChange={(event) => setRecord(event.target.value)}
          placeholder={records ? "Start typing a title or identifier" : "Loading records…"}
          required
        />
        <datalist id="archive-records">
          {(records ?? []).map((resource) => (
            <option key={resource.id} value={optionText(resource)} />
          ))}
        </datalist>
      </label>
      <label>
        <span>Kind</span>
        <select value={kind} onChange={(event) => setKind(event.target.value as ObjectKind)}>
          {KIND_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
      <label>
        <span>Label (optional)</span>
        <input
          value={label}
          maxLength={120}
          onChange={(event) => setLabel(event.target.value)}
          placeholder="e.g. Page 1"
        />
      </label>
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
      <div className="resource-files-actions">
        <button type="submit" className="catalogue-btn" disabled={progress !== null}>
          Register and upload
        </button>
        <button
          type="button"
          className="catalogue-btn catalogue-btn-outline"
          onClick={() => setOpen(false)}
        >
          Cancel
        </button>
      </div>
    </form>
  )
}
