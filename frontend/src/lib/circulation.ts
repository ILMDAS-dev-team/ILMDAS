/**
 * Physical circulation API: QR identification, borrowing requests, loans, returns,
 * fines and A4 label PDFs.
 *
 * The backend is authoritative for eligibility, due dates and fine amounts. These
 * helpers only move data and expose the same status labels the server returns.
 */

import { apiBaseUrl } from "@/lib/api"
import { getBlob, getJson, sendJson } from "@/lib/apiErrors"

const BASE = "/api/v1/circulation"

export type PhysicalItem = {
  id: number
  barcode: string
  resource: number
  resource_title: string
  resource_creator: string
  resource_identifier: string
  resource_type: string
  resource_has_cover: boolean
  call_number: string
  location_room: string
  location_shelf: string
  location: string
  status: string
  status_label: string
  loanable: boolean
  created_at: string
  updated_at: string
}

export type RequestStatus = "pending" | "approved" | "rejected" | "cancelled"

export type BorrowingRequest = {
  id: number
  member: number
  member_number: string
  member_name: string
  physical_item: number
  item: PhysicalItem
  request_date: string
  status: RequestStatus
  status_label: string
  approved_at: string | null
  rejected_at: string | null
  cancelled_at: string | null
  processed_by: number | null
  processed_by_username: string
  rejection_reason: string
  created_at: string
  updated_at: string
}

export type LoanStatus = "active" | "returned" | "overdue"
export type ReturnCondition = "good" | "damaged" | "lost"

export type Loan = {
  id: number
  member: number
  member_number: string
  member_name: string
  physical_item: number
  item: PhysicalItem
  borrowing_request: number | null
  borrowing_date: string
  due_date: string
  actual_return_date: string | null
  status: LoanStatus
  status_label: string
  approved_by: number | null
  return_processed_by: number | null
  return_condition: ReturnCondition | ""
  return_condition_label: string
  return_notes: string
  overdue_days: number
  fine_total: string
  created_at: string
  updated_at: string
}

export type FineKind = "overdue" | "damage" | "other"
export type PaymentStatus = "unpaid" | "paid" | "waived"

export type Fine = {
  id: number
  loan: number
  member: number
  member_number: string
  member_name: string
  item: PhysicalItem
  amount: string
  reason: string
  kind: FineKind
  kind_label: string
  days_overdue: number
  created_at: string
  payment_status: PaymentStatus
  status_label: string
  paid_at: string | null
  waived_at: string | null
  waived_reason: string
  processed_by: number | null
  processed_by_username: string
}

export type MemberEligibility = {
  can_borrow: boolean
  reason: string
  loan_limit: number
  active_loans: number
  unpaid_fine_total: string
}

export type MemberCirculation = {
  eligibility: MemberEligibility
  active_loans: Loan[]
  loan_history: Loan[]
  pending_requests: BorrowingRequest[]
  request_history: BorrowingRequest[]
  unpaid_fines: Fine[]
  fine_history: Fine[]
}

export type ReturnPreview = {
  item: PhysicalItem
  loan: Loan
  member_number: string
  member_name: string
  overdue_days: number
  fine_due: string
  unpaid_fines: string
  existing_fine: Fine | null
}

export type CirculationDashboard = {
  active_loans: number
  pending_requests: number
  overdue_loans: number
  returned_today: number
  returned_total: number
  unpaid_fines: number
  unpaid_fine_total: string
  on_loan_items: number
  available_items: number
  total_items: number
  recent_returns: Loan[]
  recent_requests: BorrowingRequest[]
  generated_at: string
}

function withQuery(path: string, params: Record<string, string | undefined>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value)
  }
  const text = query.toString()
  return text ? `${path}?${text}` : path
}

// ---- Member ---------------------------------------------------------------------

export function fetchMyCirculation(): Promise<MemberCirculation> {
  return getJson(`${BASE}/me/`, "Could not load your circulation records.")
}

export function identifyPhysicalItem(barcode: string): Promise<PhysicalItem> {
  return getJson(
    `${BASE}/items/identify/?barcode=${encodeURIComponent(barcode.trim())}`,
    "That barcode could not be found."
  )
}

export function createBorrowingRequest(physicalItem: number): Promise<BorrowingRequest> {
  return sendJson(
    `${BASE}/requests/`,
    { physical_item: physicalItem },
    "The borrowing request could not be submitted."
  )
}

export function cancelBorrowingRequest(id: number): Promise<BorrowingRequest> {
  return sendJson(
    `${BASE}/requests/${id}/cancel/`,
    {},
    "The borrowing request could not be cancelled."
  )
}

// ---- Staff ----------------------------------------------------------------------

export function fetchBorrowingRequests(
  params: {
    status?: string
    q?: string
  } = {}
): Promise<BorrowingRequest[]> {
  return getJson(withQuery(`${BASE}/requests/`, params), "Could not load borrowing requests.")
}

export function approveBorrowingRequest(id: number): Promise<Loan> {
  return sendJson(
    `${BASE}/requests/${id}/approve/`,
    {},
    "The borrowing request could not be approved."
  )
}

export function rejectBorrowingRequest(id: number, reason: string): Promise<BorrowingRequest> {
  return sendJson(
    `${BASE}/requests/${id}/reject/`,
    { reason },
    "The borrowing request could not be rejected."
  )
}

export function fetchLoans(
  params: {
    status?: string
    overdue?: boolean
    q?: string
  } = {}
): Promise<Loan[]> {
  return getJson(
    withQuery(`${BASE}/loans/`, {
      status: params.status,
      overdue: params.overdue ? "1" : undefined,
      q: params.q,
    }),
    "Could not load loans."
  )
}

export function fetchActiveLoans(): Promise<Loan[]> {
  return getJson(`${BASE}/loans/active/`, "Could not load active loans.")
}

export function fetchReturnHistory(q?: string): Promise<Loan[]> {
  return getJson(withQuery(`${BASE}/returns/history/`, { q }), "Could not load the return history.")
}

export function fetchReturnPreview(barcode: string): Promise<ReturnPreview> {
  return getJson(
    `${BASE}/returns/preview/?barcode=${encodeURIComponent(barcode.trim())}`,
    "That returned copy could not be identified."
  )
}

export function confirmReturn(input: {
  barcode: string
  condition: ReturnCondition
  notes?: string
}): Promise<Loan> {
  return sendJson(`${BASE}/returns/confirm/`, input, "The return could not be confirmed.")
}

export function fetchFines(
  params: {
    payment_status?: string
    kind?: string
    q?: string
  } = {}
): Promise<Fine[]> {
  return getJson(withQuery(`${BASE}/fines/`, params), "Could not load fines.")
}

export function payFine(id: number): Promise<Fine> {
  return sendJson(`${BASE}/fines/${id}/pay/`, {}, "The fine could not be marked paid.")
}

export function waiveFine(id: number, reason: string): Promise<Fine> {
  return sendJson(`${BASE}/fines/${id}/waive/`, { reason }, "The fine could not be waived.")
}

export function createFine(input: {
  loan: number
  amount: string
  reason: string
  kind: FineKind
}): Promise<Fine> {
  return sendJson(`${BASE}/fines/`, input, "The fine could not be recorded.")
}

export function fetchCirculationDashboard(): Promise<CirculationDashboard> {
  return getJson(`${BASE}/dashboard/`, "Could not load the circulation dashboard.")
}

export function fetchPhysicalItems(
  params: {
    q?: string
    status?: string
  } = {}
): Promise<PhysicalItem[]> {
  return getJson(withQuery(`${BASE}/items/`, params), "Could not load physical copies.")
}

// ---- QR and labels --------------------------------------------------------------

export function qrPngUrl(id: number, size = 1024): string {
  return `${apiBaseUrl()}${BASE}/items/${id}/qr.png?size=${size}`
}

export function qrPngPath(id: number, size = 1024): string {
  return `${BASE}/items/${id}/qr.png?size=${size}`
}

export function qrSvgPath(id: number): string {
  return `${BASE}/items/${id}/qr.svg`
}

export function labelPdfPath(id: number): string {
  return `${BASE}/items/${id}/label.pdf`
}

export function bulkLabelsPath(ids: number[]): string {
  return `${BASE}/items/labels.pdf?ids=${ids.join(",")}`
}

export function fetchQrImage(id: number, format: "png" | "svg" = "png"): Promise<Blob> {
  return getBlob(
    format === "svg" ? qrSvgPath(id) : qrPngPath(id),
    "The QR code could not be loaded."
  )
}

export function fetchLabelPdf(ids: number[]): Promise<Blob> {
  const path = ids.length === 1 ? labelPdfPath(ids[0]) : bulkLabelsPath(ids)
  return getBlob(path, "The label PDF could not be generated.")
}

function triggerDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export function downloadQr(blob: Blob, barcode: string, format: "png" | "svg"): void {
  triggerDownload(blob, `${barcode}.${format}`)
}

export function downloadLabels(blob: Blob, filename = "ilmdas-labels.pdf"): void {
  triggerDownload(blob, filename)
}

/** Open a PDF in a new tab. The browser's PDF viewer offers print. */
export function openPdf(blob: Blob): void {
  const url = URL.createObjectURL(blob)
  window.open(url, "_blank", "noopener,noreferrer")
  // The new tab keeps the blob alive; it is released when the tab closes.
}

export { getBlob }
