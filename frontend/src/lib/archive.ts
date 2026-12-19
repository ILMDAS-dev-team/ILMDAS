/**
 * Digital objects: the files linked to a catalogue record (ILMDAS-40, ILMDAS-56, ILMDAS-57).
 *
 * A record has zero or more digital objects. Library staff may list them; only Digital
 * Archivists and System Administrators register objects and upload their files.
 */

import { apiBaseUrl, apiFetch, buildHeaders, csrfHeader, ensureCsrfCookie } from "@/lib/api"
import { getJson, readApiError, sendJson } from "@/lib/apiErrors"
import { ROLE_DIGITAL_ARCHIVIST, ROLE_SYSTEM_ADMINISTRATOR } from "@/lib/roles"

export type ObjectKind = "pdf" | "epub" | "image" | "audio" | "video"
export type ObjectRole = "access" | "master"
export type ObjectStatus = "pending" | "complete" | "failed"
export type OcrStatus = "none" | "pending" | "approved"

export type DigitalObject = {
  id: number
  identifier: string
  resource: number
  resource_identifier: string
  resource_title: string
  kind: ObjectKind
  kind_label: string
  role_label: string
  role: ObjectRole
  label: string
  sequence: number
  file_name: string
  mime: string
  size: number
  sha256: string
  uploaded_at: string | null
  status: ObjectStatus
  status_label: string
  failure_reason: string
  duration_seconds: number | null
  pages: number | null
  width: number | null
  height: number | null
  access_level: "" | "public" | "member" | "restricted" | "staff"
  effective_access_level: "public" | "member" | "restricted" | "staff"
  rights_statement: string
  attribution: string
  source_url: string
  watermark_required: boolean
  ocr_status: OcrStatus
  ocr_status_label: string
  /** Scan result; publishing requires clean. */
  scan_status?: "pending" | "clean" | "infected" | "skipped"
  scan_label?: string
  /** EPUB layout flag; null when the file is fixed-layout or not yet known. */
  reflowable?: boolean | null
  fulltext_index_status?: "none" | "pending" | "indexed"
  /** Typed or corrected text. Readers only see it once approved (ILMDAS-60). */
  transcript: string
  ocr_reviewed_at: string | null
  ocr_reviewed_by_name: string
  fixity_ok: boolean | null
  fixity_checked_at: string | null
  is_deliverable: boolean
  updated_at: string
}

/** What an archivist may change after registering: the file itself goes through upload. */
export type ObjectDetails = Partial<
  Pick<
    DigitalObject,
    | "label"
    | "role"
    | "sequence"
    | "access_level"
    | "watermark_required"
    | "rights_statement"
    | "attribution"
    | "source_url"
  >
>

export type WorkspaceFilters = {
  q?: string
  status?: ObjectStatus | ""
  kind?: ObjectKind | ""
  ocr_status?: OcrStatus | ""
  fixity?: "ok" | "mismatch" | "unchecked" | ""
  page?: number
}

export type ObjectPage = {
  count: number
  page: number
  total_pages: number
  results: DigitalObject[]
}

/** Roles that may register objects and upload files (ILMDAS-56). */
export const ARCHIVE_UPLOAD_ROLES = [ROLE_DIGITAL_ARCHIVIST, ROLE_SYSTEM_ADMINISTRATOR]

export const KIND_OPTIONS: { value: ObjectKind; label: string; accept: string }[] = [
  { value: "pdf", label: "PDF document", accept: "application/pdf" },
  { value: "video", label: "Video (MP4, WebM)", accept: "video/mp4,video/webm,video/ogg" },
  {
    value: "audio",
    label: "Audio (MP3, M4A, OGG, WAV)",
    accept: "audio/mpeg,audio/mp4,audio/x-m4a,audio/ogg,audio/wav,.mp3,.m4a",
  },
  { value: "image", label: "Image (JPEG, PNG, TIFF)", accept: "image/jpeg,image/png,image/tiff" },
  { value: "epub", label: "EPUB e-book", accept: "application/epub+zip,.epub" },
]

const OBJECTS = "/api/v1/archive/objects/"

export function fetchObjects(resourceId: number): Promise<DigitalObject[]> {
  return getJson<DigitalObject[]>(
    `${OBJECTS}?resource=${resourceId}`,
    "The digital files could not be loaded."
  )
}

/** The Archive workspace list: every object, newest change first, 25 a page. */
export function fetchWorkspace(filters: WorkspaceFilters): Promise<ObjectPage> {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "" && !(name === "page" && value === 1)) {
      params.set(name, String(value))
    }
  }
  const query = params.toString()
  return getJson<ObjectPage>(
    `${OBJECTS}${query ? `?${query}` : ""}`,
    "The archive objects could not be loaded."
  )
}

export function fetchObject(id: number): Promise<DigitalObject> {
  return getJson<DigitalObject>(`${OBJECTS}${id}/`, "The digital file could not be loaded.")
}

export function updateObject(id: number, details: ObjectDetails): Promise<DigitalObject> {
  return sendJson<DigitalObject>(
    `${OBJECTS}${id}/`,
    details,
    "The details could not be saved.",
    "PATCH"
  )
}

/** Save typed or corrected text. It waits for review before anyone can search it. */
export function saveTranscript(id: number, transcript: string): Promise<DigitalObject> {
  return sendJson<DigitalObject>(
    `${OBJECTS}${id}/transcript/`,
    { transcript },
    "The text could not be saved."
  )
}

export function approveTranscript(id: number): Promise<DigitalObject> {
  return sendJson<DigitalObject>(`${OBJECTS}${id}/approve/`, {}, "The text could not be approved.")
}

/** Recompute the stored file's checksum and compare it with the one taken at upload. */
export function checkFixity(id: number): Promise<DigitalObject> {
  return sendJson<DigitalObject>(
    `${OBJECTS}${id}/fixity/`,
    {},
    "The file could not be checked. Try again shortly."
  )
}

export function registerObject(
  resourceId: number,
  kind: ObjectKind,
  label = ""
): Promise<DigitalObject> {
  return sendJson<DigitalObject>(
    OBJECTS,
    { resource: resourceId, kind, label },
    "The digital file could not be registered."
  )
}

export async function deleteObject(id: number): Promise<void> {
  const csrfToken = await ensureCsrfCookie()
  const { response } = await apiFetch(`${OBJECTS}${id}/`, {
    method: "DELETE",
    headers: csrfHeader(csrfToken),
  })
  if (!response.ok) throw await readApiError(response, "The file could not be removed.")
}

/**
 * Upload the object's file. Uses XMLHttpRequest so large videos can report progress
 * (`onProgress` gets 0–1). The server checks the type, size and checksum.
 */
export async function uploadObjectFile(
  id: number,
  file: File,
  onProgress?: (fraction: number) => void
): Promise<DigitalObject> {
  const csrfToken = await ensureCsrfCookie()
  const form = new FormData()
  form.append("file", file)
  const response = await new Promise<Response>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open("POST", `${apiBaseUrl()}${OBJECTS}${id}/upload/`)
    xhr.withCredentials = true
    for (const [name, value] of Object.entries(buildHeaders(csrfHeader(csrfToken)))) {
      if (value) xhr.setRequestHeader(name, value)
    }
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total)
    }
    xhr.onload = () =>
      resolve(
        new Response(xhr.responseText || null, {
          status: xhr.status,
          headers: { "Content-Type": "application/json" },
        })
      )
    xhr.onerror = () => reject(new Error("The upload was interrupted. Check the connection."))
    xhr.send(form)
  })
  if (!response.ok) throw await readApiError(response, "The file could not be uploaded.")
  return (await response.json()) as DigitalObject
}

/** Staff preview of an object's file, drafts and masters included. */
export function objectContentUrl(id: number): string {
  return `${apiBaseUrl()}${OBJECTS}${id}/content/`
}

export function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null || seconds === undefined) return ""
  const total = Math.round(seconds)
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = String(total % 60).padStart(2, "0")
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`
}
