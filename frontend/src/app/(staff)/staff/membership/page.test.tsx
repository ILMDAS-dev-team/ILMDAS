import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import MembershipStaffPage from "./page"
import { ApiRequestError } from "@/lib/apiErrors"
import type { ManagedPlan, StaffMembershipRequest } from "@/lib/membership"
import type { MemberCategory } from "@/lib/referenceData"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/members", () => ({
  ...jest.requireActual("@/lib/members"),
  fetchMembers: jest.fn(),
  fetchMember: jest.fn(),
  updateMember: jest.fn(),
}))
jest.mock("@/lib/membership", () => ({
  ...jest.requireActual("@/lib/membership"),
  fetchRequestQueue: jest.fn(),
  recordPayment: jest.fn(),
  approveRequest: jest.fn(),
  rejectRequest: jest.fn(),
  fetchManagedPlans: jest.fn(),
  createPlan: jest.fn(),
  updatePlan: jest.fn(),
  openDocument: jest.fn(),
  verifyDocument: jest.fn(),
}))

jest.mock("@/lib/referenceData", () => ({
  ...jest.requireActual("@/lib/referenceData"),
  fetchCategories: jest.fn(),
  fetchStatuses: jest.fn(),
}))

import { useAuth } from "@/context/AuthContext"
import { fetchCategories, fetchStatuses } from "@/lib/referenceData"
import { fetchMembers } from "@/lib/members"
import {
  approveRequest,
  createPlan,
  fetchManagedPlans,
  fetchRequestQueue,
  openDocument,
  recordPayment,
  rejectRequest,
  updatePlan,
  verifyDocument,
} from "@/lib/membership"

function user(code: string) {
  return { id: 1, username: code, email: "", roles: [{ code, name: code }] }
}

const plan: ManagedPlan = {
  id: 3,
  name: "Standard",
  slug: "standard",
  category: "general",
  category_name: "General",
  covered_subjects: [],
  covered_subject_labels: [],
  is_free: false,
  description: "",
  price: "250.00",
  currency: "ETB",
  price_display: "ETB 250.00",
  duration_months: 12,
  loan_limit: 3,
  restricted_archive_access: false,
  benefits: "",
  requires_documents: false,
  category_is_active: true,
  is_active: true,
  sort_order: 0,
  created_at: "",
  updated_at: "",
}

const categories: MemberCategory[] = [
  { id: 1, code: "general", name: "General", description: "", is_active: true, sort_order: 0 },
  { id: 2, code: "student", name: "Student", description: "", is_active: true, sort_order: 0 },
]

function request(status: StaffMembershipRequest["status"]): StaffMembershipRequest {
  return {
    id: 11,
    plan,
    status,
    amount: "250.00",
    currency: "ETB",
    payment_method: status === "awaiting_payment" ? "" : "cash",
    payment_reference: status === "awaiting_payment" ? "" : "RCPT-1",
    paid_at: status === "awaiting_payment" ? null : "2026-11-28T10:00:00Z",
    rejection_reason: "",
    decided_at: null,
    documents: [],
    created_at: "2026-11-28T09:00:00Z",
    user: {
      id: 5,
      username: "chaltu",
      email: "chaltu@example.org",
      first_name: "Chaltu",
      last_name: "B",
    },
  }
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchRequestQueue as jest.Mock).mockResolvedValue([request("awaiting_approval")])
  ;(fetchManagedPlans as jest.Mock).mockResolvedValue([plan])
  ;(fetchMembers as jest.Mock).mockResolvedValue([])
  ;(fetchCategories as jest.Mock).mockResolvedValue(categories)
  ;(fetchStatuses as jest.Mock).mockResolvedValue([])
})

test("a librarian approves a paid request, and does not see plan management", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("librarian"), loading: false })
  ;(approveRequest as jest.Mock).mockResolvedValue(request("approved"))
  render(<MembershipStaffPage />)

  expect(await screen.findByText(/chaltu@example.org/)).toBeInTheDocument()
  expect(fetchRequestQueue).toHaveBeenCalledWith("awaiting_approval")
  expect(screen.queryByRole("heading", { name: "Membership plans" })).toBeNull()

  fireEvent.click(screen.getByRole("button", { name: "Approve" }))
  await waitFor(() => expect(approveRequest).toHaveBeenCalledWith(11))
  await waitFor(() => expect(fetchRequestQueue).toHaveBeenCalledTimes(2))
})

test("records a payment for a request that is awaiting payment", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("librarian"), loading: false })
  ;(fetchRequestQueue as jest.Mock).mockResolvedValue([request("awaiting_payment")])
  ;(recordPayment as jest.Mock).mockResolvedValue(request("awaiting_approval"))
  render(<MembershipStaffPage />)

  fireEvent.change(await screen.findByLabelText("Status"), {
    target: { value: "awaiting_payment" },
  })
  const form = await screen.findByRole("form", { name: "Record payment for chaltu" })
  fireEvent.change(within(form).getByLabelText("Method"), { target: { value: "telebirr" } })
  fireEvent.change(within(form).getByLabelText("Reference"), { target: { value: "TB-77" } })
  fireEvent.click(within(form).getByRole("button", { name: "Record payment" }))

  await waitFor(() => expect(recordPayment).toHaveBeenCalledWith(11, "telebirr", "TB-77"))
})

test("rejection needs a reason, and backend errors are shown", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("manager"), loading: false })
  ;(rejectRequest as jest.Mock).mockRejectedValue(
    new ApiRequestError("This request has already been decided.", 409)
  )
  render(<MembershipStaffPage />)

  const form = await screen.findByRole("form", { name: "Reject request from chaltu" })
  fireEvent.click(within(form).getByRole("button", { name: "Reject" }))
  expect(screen.getByRole("alert")).toHaveTextContent("Give a reason")
  expect(rejectRequest).not.toHaveBeenCalled()

  fireEvent.change(within(form).getByLabelText("Reason"), { target: { value: "Expired ID" } })
  fireEvent.click(within(form).getByRole("button", { name: "Reject" }))
  expect(await screen.findByText("This request has already been decided.")).toBeInTheDocument()
  expect(rejectRequest).toHaveBeenCalledWith(11, "Expired ID")
})

test("a manager creates and retires plans", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("manager"), loading: false })
  ;(createPlan as jest.Mock).mockResolvedValue(plan)
  ;(updatePlan as jest.Mock).mockResolvedValue({ ...plan, is_active: false })
  render(<MembershipStaffPage />)

  expect(await screen.findByRole("heading", { name: "Membership plans" })).toBeInTheDocument()
  const form = screen.getByRole("form", { name: "New plan" })
  fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Student" } })
  fireEvent.change(within(form).getByLabelText("Slug"), { target: { value: "student" } })
  await within(form).findByRole("option", { name: "Student" })
  fireEvent.change(within(form).getByLabelText("Member category"), {
    target: { value: "student" },
  })
  fireEvent.change(within(form).getByLabelText("Price"), { target: { value: "100.00" } })
  fireEvent.click(within(form).getByRole("button", { name: "Save plan" }))
  await waitFor(() =>
    expect(createPlan).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Student",
        slug: "student",
        category: "student",
        price: "100.00",
        duration_months: 12,
      })
    )
  )

  fireEvent.click(await screen.findByRole("button", { name: "Retire" }))
  await waitFor(() => expect(updatePlan).toHaveBeenCalledWith(3, { is_active: false }))
})

test("plan descriptions and benefits use the rich-text editor", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("manager"), loading: false })
  render(<MembershipStaffPage />)

  const form = await screen.findByRole("form", { name: "New plan" })
  for (const name of ["Description", "Benefits"]) {
    expect(within(form).getByRole("textbox", { name })).toHaveAttribute("contenteditable", "true")
  }
  expect(within(form).getAllByRole("button", { name: "Bold" })).toHaveLength(2)
  expect(within(form).getAllByRole("button", { name: "Heading 1" })).toHaveLength(2)
  expect(within(form).getAllByRole("button", { name: "Insert link" })).toHaveLength(2)
})

test("a rich plan description is saved, with unsafe markup removed", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("manager"), loading: false })
  ;(createPlan as jest.Mock).mockResolvedValue(plan)
  render(<MembershipStaffPage />)

  const form = await screen.findByRole("form", { name: "New plan" })
  const description = within(form).getByRole("textbox", { name: "Description" })
  description.innerHTML = "<p>Hello <strong>readers</strong></p><script>alert(1)</script>"
  fireEvent.input(description)
  fireEvent.click(within(form).getByRole("button", { name: "Save plan" }))

  await waitFor(() =>
    expect(createPlan).toHaveBeenCalledWith(
      expect.objectContaining({
        description: "<p>Hello <strong>readers</strong></p>",
      })
    )
  )
})

test("a plan field error from the backend is shown on the field", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("system_administrator"), loading: false })
  ;(createPlan as jest.Mock).mockRejectedValue(
    new ApiRequestError("The plan could not be saved.", 400, {
      slug: "membership plan with this slug already exists.",
    })
  )
  render(<MembershipStaffPage />)

  const form = await screen.findByRole("form", { name: "New plan" })
  fireEvent.click(within(form).getByRole("button", { name: "Save plan" }))
  expect(await within(form).findByText(/slug already exists/)).toBeInTheDocument()
})

test("roles without approval rights see access denied and nothing is loaded", () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("journal_editor"), loading: false })
  render(<MembershipStaffPage />)

  expect(screen.getByText("Access Denied")).toBeInTheDocument()
  expect(fetchRequestQueue).not.toHaveBeenCalled()
})

test("staff open a document and mark it verified", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("librarian"), loading: false })
  const document = {
    id: 21,
    original_name: "id.pdf",
    content_type: "application/pdf",
    size: 10,
    uploaded_at: "2026-11-28T09:30:00Z",
    verified_at: null,
  }
  ;(fetchRequestQueue as jest.Mock).mockResolvedValue([
    { ...request("awaiting_approval"), documents: [document] },
  ])
  ;(openDocument as jest.Mock).mockResolvedValue(undefined)
  ;(verifyDocument as jest.Mock).mockResolvedValue({ ...document, verified_at: "now" })
  render(<MembershipStaffPage />)

  fireEvent.click(await screen.findByRole("button", { name: "Open id.pdf" }))
  await waitFor(() => expect(openDocument).toHaveBeenCalledWith(document))

  fireEvent.click(screen.getByRole("button", { name: "Mark id.pdf as verified" }))
  await waitFor(() => expect(verifyDocument).toHaveBeenCalledWith(21))
  await waitFor(() => expect(fetchRequestQueue).toHaveBeenCalledTimes(2))
})

test("a verified document is labelled as verified", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("librarian"), loading: false })
  ;(fetchRequestQueue as jest.Mock).mockResolvedValue([
    {
      ...request("awaiting_approval"),
      documents: [
        {
          id: 22,
          original_name: "letter.pdf",
          content_type: "application/pdf",
          size: 10,
          uploaded_at: "2026-11-28T09:30:00Z",
          verified_at: "2026-11-28T10:30:00Z",
        },
      ],
    },
  ])
  render(<MembershipStaffPage />)

  expect(await screen.findByText("Verified")).toBeInTheDocument()
  expect(screen.queryByRole("button", { name: "Mark letter.pdf as verified" })).toBeNull()
})

test("only a system administrator sees the link to member categories and statuses", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("system_administrator"), loading: false })
  const { unmount } = render(<MembershipStaffPage />)
  expect(
    await screen.findByRole("link", { name: "Manage member categories and statuses" })
  ).toHaveAttribute("href", "/staff/membership/reference-data")
  unmount()

  ;(useAuth as jest.Mock).mockReturnValue({ user: user("manager"), loading: false })
  render(<MembershipStaffPage />)
  await screen.findByRole("heading", { name: "Membership plans" })
  expect(screen.queryByRole("link", { name: "Manage member categories and statuses" })).toBeNull()
})

test("a plan whose category is retired is flagged as hidden", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("manager"), loading: false })
  ;(fetchManagedPlans as jest.Mock).mockResolvedValue([{ ...plan, category_is_active: false }])
  render(<MembershipStaffPage />)

  expect(await screen.findByText("Hidden: category retired")).toBeInTheDocument()
})

test("a manager chooses the book subjects a plan opens", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("manager"), loading: false })
  ;(createPlan as jest.Mock).mockResolvedValue(plan)
  render(<MembershipStaffPage />)

  const form = await screen.findByRole("form", { name: "New plan" })
  const subjects = within(form).getByRole("group", { name: "Book subjects this plan opens" })
  fireEvent.click(within(subjects).getByLabelText("History"))
  fireEvent.click(within(subjects).getByLabelText("Science"))
  fireEvent.click(within(subjects).getByLabelText("History"))
  fireEvent.click(within(form).getByRole("button", { name: "Save plan" }))

  await waitFor(() =>
    expect(createPlan).toHaveBeenCalledWith(
      expect.objectContaining({ covered_subjects: ["science"] })
    )
  )
})
