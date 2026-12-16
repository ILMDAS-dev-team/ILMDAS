import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { StaffCirculationWorkspace } from "@/components/StaffCirculationWorkspace"
import type {
  BorrowingRequest,
  CirculationDashboard,
  Loan,
  PhysicalItem,
  ReturnPreview,
} from "@/lib/circulation"

jest.mock("@/lib/circulation", () => ({
  ...jest.requireActual("@/lib/circulation"),
  fetchCirculationDashboard: jest.fn(),
  fetchBorrowingRequests: jest.fn(),
  approveBorrowingRequest: jest.fn(),
  rejectBorrowingRequest: jest.fn(),
  fetchActiveLoans: jest.fn(),
  fetchReturnPreview: jest.fn(),
  confirmReturn: jest.fn(),
  fetchReturnHistory: jest.fn(),
  fetchFines: jest.fn(),
  payFine: jest.fn(),
  waiveFine: jest.fn(),
  createFine: jest.fn(),
  fetchPhysicalItems: jest.fn(),
  fetchQrImage: jest.fn(),
  fetchLabelPdf: jest.fn(),
}))

import {
  approveBorrowingRequest,
  confirmReturn,
  fetchActiveLoans,
  fetchBorrowingRequests,
  fetchCirculationDashboard,
  fetchFines,
  fetchPhysicalItems,
  fetchQrImage,
  fetchReturnHistory,
  fetchReturnPreview,
  payFine,
} from "@/lib/circulation"

const item: PhysicalItem = {
  id: 9,
  barcode: "PI-AB12CD34EF56",
  resource: 3,
  resource_title: "Things Fall Apart",
  resource_creator: "Chinua Achebe",
  resource_identifier: "RES-3",
  resource_type: "book",
  resource_has_cover: false,
  call_number: "823.914 ACH",
  location_room: "Main reading room",
  location_shelf: "Shelf B-03",
  location: "Main reading room · Shelf B-03",
  status: "available",
  status_label: "Available",
  loanable: true,
  created_at: "2026-11-01T10:00:00Z",
  updated_at: "2026-11-01T10:00:00Z",
}

const request: BorrowingRequest = {
  id: 21,
  member: 2,
  member_number: "MBR-2026-000001",
  member_name: "Chaltu Bekele",
  physical_item: item.id,
  item,
  request_date: "2026-12-10T10:00:00Z",
  status: "pending",
  status_label: "Pending",
  approved_at: null,
  rejected_at: null,
  cancelled_at: null,
  processed_by: null,
  processed_by_username: "",
  rejection_reason: "",
  created_at: "2026-12-10T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
}

const loan: Loan = {
  id: 12,
  member: 2,
  member_number: "MBR-2026-000001",
  member_name: "Chaltu Bekele",
  physical_item: item.id,
  item,
  borrowing_request: request.id,
  borrowing_date: "2026-11-20T10:00:00Z",
  due_date: "2026-12-04T10:00:00Z",
  actual_return_date: null,
  status: "overdue",
  status_label: "Overdue",
  approved_by: 1,
  return_processed_by: null,
  return_condition: "",
  return_condition_label: "",
  return_notes: "",
  overdue_days: 4,
  fine_total: "10.00",
  created_at: "2026-11-20T10:00:00Z",
  updated_at: "2026-12-08T10:00:00Z",
}

const dashboard: CirculationDashboard = {
  active_loans: 4,
  pending_requests: 2,
  overdue_loans: 1,
  returned_today: 3,
  returned_total: 8,
  unpaid_fines: 1,
  unpaid_fine_total: "10.00",
  on_loan_items: 4,
  available_items: 20,
  total_items: 25,
  recent_returns: [],
  recent_requests: [],
  generated_at: "2026-12-14T10:00:00Z",
}

const preview: ReturnPreview = {
  item,
  loan,
  member_number: loan.member_number,
  member_name: loan.member_name,
  overdue_days: 4,
  fine_due: "10.00",
  unpaid_fines: "10.00",
  existing_fine: null,
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchCirculationDashboard as jest.Mock).mockResolvedValue(dashboard)
  ;(fetchBorrowingRequests as jest.Mock).mockResolvedValue([request])
  ;(approveBorrowingRequest as jest.Mock).mockResolvedValue(loan)
  ;(fetchActiveLoans as jest.Mock).mockResolvedValue([loan])
  ;(fetchReturnHistory as jest.Mock).mockResolvedValue([])
  ;(fetchFines as jest.Mock).mockResolvedValue([])
  ;(fetchPhysicalItems as jest.Mock).mockResolvedValue([item])
  ;(fetchReturnPreview as jest.Mock).mockResolvedValue(preview)
  ;(confirmReturn as jest.Mock).mockResolvedValue({ ...loan, status: "returned" })
  ;(fetchQrImage as jest.Mock).mockResolvedValue(new Blob(["qr"]))
  Object.defineProperty(window.URL, "createObjectURL", {
    configurable: true,
    value: jest.fn(() => "blob:qr"),
  })
  Object.defineProperty(window.URL, "revokeObjectURL", {
    configurable: true,
    value: jest.fn(),
  })
})

test("the dashboard shows live circulation counts", async () => {
  render(<StaffCirculationWorkspace />)

  expect(await screen.findByText("Pending requests")).toBeInTheDocument()
  expect(screen.getByText("2")).toBeInTheDocument()
  expect(screen.getByText("ETB 10.00")).toBeInTheDocument()
  expect(screen.getByText("25 total")).toBeInTheDocument()
  expect(fetchCirculationDashboard).toHaveBeenCalled()
})

test("a librarian approves a pending request", async () => {
  render(<StaffCirculationWorkspace />)

  fireEvent.click(screen.getByRole("button", { name: "Requests" }))

  expect(await screen.findByText(/Chaltu Bekele \(MBR-2026-000001\)/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole("button", { name: "Approve" }))

  await waitFor(() => expect(approveBorrowingRequest).toHaveBeenCalledWith(request.id))
})

test("a return is looked up before it is confirmed", async () => {
  render(<StaffCirculationWorkspace />)

  fireEvent.click(screen.getByRole("button", { name: "Returns" }))
  fireEvent.change(await screen.findByLabelText("Barcode"), {
    target: { value: item.barcode },
  })
  fireEvent.click(screen.getByRole("button", { name: "Look up return" }))

  expect(await screen.findByText("Chaltu Bekele (MBR-2026-000001)")).toBeInTheDocument()
  expect(screen.getByText("4 day(s)")).toBeInTheDocument()
  expect(screen.getAllByText("ETB 10.00").length).toBeGreaterThan(0)

  fireEvent.change(screen.getByLabelText("Notes"), {
    target: { value: "Cover intact" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Confirm return" }))

  await waitFor(() =>
    expect(confirmReturn).toHaveBeenCalledWith({
      barcode: item.barcode,
      condition: "good",
      notes: "Cover intact",
    })
  )
  expect(await screen.findByText(/Return recorded for Things Fall Apart/)).toBeInTheDocument()
})

test("unpaid fines can be marked paid", async () => {
  ;(fetchFines as jest.Mock).mockResolvedValue([
    {
      id: 31,
      loan: loan.id,
      member: 2,
      member_number: loan.member_number,
      member_name: loan.member_name,
      item,
      amount: "10.00",
      reason: "Overdue by 4 day(s)",
      kind: "overdue",
      kind_label: "Overdue",
      days_overdue: 4,
      created_at: "2026-12-08T10:00:00Z",
      payment_status: "unpaid",
      status_label: "Unpaid",
      paid_at: null,
      waived_at: null,
      waived_reason: "",
      processed_by: null,
      processed_by_username: "",
    },
  ])
  ;(payFine as jest.Mock).mockResolvedValue({})
  render(<StaffCirculationWorkspace />)

  fireEvent.click(screen.getByRole("button", { name: "Fines" }))
  fireEvent.click(await screen.findByRole("button", { name: "Mark paid" }))

  await waitFor(() => expect(payFine).toHaveBeenCalledWith(31))
})

test("the QR label panel previews a copy and offers bulk printing", async () => {
  render(<StaffCirculationWorkspace />)

  fireEvent.click(screen.getByRole("button", { name: "QR labels" }))

  expect(await screen.findByAltText(`QR code for ${item.barcode}`)).toBeInTheDocument()
  expect(screen.getByText(item.barcode)).toBeInTheDocument()

  fireEvent.click(screen.getByRole("button", { name: "Download PNG" }))
  await waitFor(() => expect(fetchQrImage).toHaveBeenCalledWith(item.id, "png"))

  fireEvent.click(screen.getByLabelText(`Select ${item.barcode} for bulk print`))
  expect(screen.getByText("1 copy(ies) selected for a bulk A4 sheet.")).toBeInTheDocument()
})
