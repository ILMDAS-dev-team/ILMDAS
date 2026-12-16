import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemberCirculation } from "./MemberCirculation"
import type {
  BorrowingRequest,
  Loan,
  MemberCirculation as MemberCirculationData,
  PhysicalItem,
} from "@/lib/circulation"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/circulation", () => ({
  ...jest.requireActual("@/lib/circulation"),
  fetchMyCirculation: jest.fn(),
  identifyPhysicalItem: jest.fn(),
  createBorrowingRequest: jest.fn(),
  cancelBorrowingRequest: jest.fn(),
}))

import { useAuth } from "@/context/AuthContext"
import {
  cancelBorrowingRequest,
  createBorrowingRequest,
  fetchMyCirculation,
  identifyPhysicalItem,
} from "@/lib/circulation"

const memberUser = {
  id: 5,
  username: "chaltu",
  email: "chaltu@example.org",
  roles: [{ code: "member", name: "Member" }],
}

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

const loan: Loan = {
  id: 12,
  member: 2,
  member_number: "MBR-2026-000001",
  member_name: "Chaltu Bekele",
  physical_item: item.id,
  item,
  borrowing_request: null,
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

const pendingRequest: BorrowingRequest = {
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

function circulation(overrides: Partial<MemberCirculationData> = {}): MemberCirculationData {
  return {
    eligibility: {
      can_borrow: true,
      reason: "",
      loan_limit: 3,
      active_loans: 0,
      unpaid_fine_total: "0.00",
    },
    active_loans: [],
    loan_history: [],
    pending_requests: [],
    request_history: [],
    unpaid_fines: [],
    fine_history: [],
    ...overrides,
  }
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(useAuth as jest.Mock).mockReturnValue({ user: memberUser, loading: false })
  ;(fetchMyCirculation as jest.Mock).mockResolvedValue(circulation())
})

test("signed-out visitors are asked to sign in", () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: null, loading: false })
  render(<MemberCirculation />)

  expect(screen.getByText("Circulation")).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
    "href",
    "/login?next=/circulation"
  )
})

test("a member scans a copy and submits a pending request", async () => {
  ;(identifyPhysicalItem as jest.Mock).mockResolvedValue(item)
  ;(createBorrowingRequest as jest.Mock).mockResolvedValue(pendingRequest)
  ;(fetchMyCirculation as jest.Mock)
    .mockResolvedValueOnce(circulation())
    .mockResolvedValueOnce(circulation({ pending_requests: [pendingRequest] }))
  render(<MemberCirculation />)

  fireEvent.change(screen.getByLabelText("Barcode"), {
    target: { value: item.barcode },
  })
  fireEvent.click(screen.getByRole("button", { name: "Find book" }))

  expect(await screen.findByText("Things Fall Apart")).toBeInTheDocument()
  expect(screen.getByText("823.914 ACH")).toBeInTheDocument()
  expect(identifyPhysicalItem).toHaveBeenCalledWith(item.barcode)

  fireEvent.click(screen.getByRole("button", { name: "Request to borrow" }))

  await waitFor(() => expect(createBorrowingRequest).toHaveBeenCalledWith(item.id))
  expect(
    await screen.findByText(
      "Your request is pending. Take the book to the library desk for approval."
    )
  ).toBeInTheDocument()
})

test("an unavailable copy cannot be requested", async () => {
  ;(identifyPhysicalItem as jest.Mock).mockResolvedValue({
    ...item,
    status: "on_loan",
    status_label: "On loan",
  })
  render(<MemberCirculation />)

  fireEvent.change(screen.getByLabelText("Barcode"), { target: { value: item.barcode } })
  fireEvent.click(screen.getByRole("button", { name: "Find book" }))

  expect(
    await screen.findByText(/This copy is on loan and cannot be requested now/)
  ).toBeInTheDocument()
  expect(screen.queryByRole("button", { name: "Request to borrow" })).toBeNull()
})

test("a member sees only their own loans, requests and fines", async () => {
  ;(fetchMyCirculation as jest.Mock).mockResolvedValue(
    circulation({ active_loans: [loan], pending_requests: [pendingRequest] })
  )
  render(<MemberCirculation />)

  fireEvent.click(await screen.findByRole("tab", { name: "My circulation" }))

  expect(await screen.findByRole("heading", { name: "Current loans" })).toBeInTheDocument()
  expect(screen.getAllByText("Things Fall Apart").length).toBeGreaterThan(0)
  expect(screen.getByText(/4 day\(s\) overdue/)).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument()
})

test("a member cancels their pending request", async () => {
  ;(fetchMyCirculation as jest.Mock).mockResolvedValue(
    circulation({ pending_requests: [pendingRequest] })
  )
  ;(cancelBorrowingRequest as jest.Mock).mockResolvedValue({
    ...pendingRequest,
    status: "cancelled",
  })
  render(<MemberCirculation />)

  fireEvent.click(await screen.findByRole("tab", { name: "My circulation" }))
  fireEvent.click(await screen.findByRole("button", { name: "Cancel" }))

  await waitFor(() => expect(cancelBorrowingRequest).toHaveBeenCalledWith(pendingRequest.id))
  expect(await screen.findByText("Your request was cancelled.")).toBeInTheDocument()
})

test("the reason a request was rejected is shown", async () => {
  ;(fetchMyCirculation as jest.Mock).mockResolvedValue(
    circulation({
      request_history: [
        {
          ...pendingRequest,
          status: "rejected",
          status_label: "Rejected",
          rejection_reason: "Membership documents need checking.",
        },
      ],
    })
  )
  render(<MemberCirculation />)

  fireEvent.click(await screen.findByRole("tab", { name: "My circulation" }))

  expect(await screen.findByText("Reason: Membership documents need checking.")).toBeInTheDocument()
})
