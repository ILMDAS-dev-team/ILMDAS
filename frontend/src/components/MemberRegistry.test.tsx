import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { MemberRegistry } from "./MemberRegistry"
import { ApiRequestError } from "@/lib/apiErrors"
import type { Member } from "@/lib/members"

jest.mock("@/lib/members", () => ({
  ...jest.requireActual("@/lib/members"),
  fetchMembers: jest.fn(),
  fetchMember: jest.fn(),
  createMember: jest.fn(),
  updateMember: jest.fn(),
  checkDuplicateMember: jest.fn(),
}))
jest.mock("@/lib/membership", () => ({
  ...jest.requireActual("@/lib/membership"),
  fetchPlans: jest.fn(),
}))

import {
  checkDuplicateMember,
  createMember,
  fetchMember,
  fetchMembers,
  updateMember,
} from "@/lib/members"
import { fetchPlans } from "@/lib/membership"

const plan = {
  id: 1,
  name: "Standard",
  slug: "standard",
  description: "",
  price: "250.00",
  currency: "ETB" as const,
  price_display: "ETB 250.00",
  duration_months: 12,
  loan_limit: 3,
  restricted_archive_access: false,
  benefits: "",
  requires_documents: false,
}

const member: Member = {
  id: 7,
  member_number: "MBR-2026-000001",
  digital_id: "DIG-abc123",
  first_name: "Chaltu",
  last_name: "Bekele",
  email: "ch***e@example.org",
  phone: "*******3344",
  category: "standard",
  category_name: "Standard",
  status: "active",
  user: null,
  created_at: "2026-11-30T09:00:00Z",
}

const fullMember: Member = { ...member, email: "chaltu@example.org", phone: "+251911223344" }

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchMembers as jest.Mock).mockResolvedValue([])
  ;(fetchPlans as jest.Mock).mockResolvedValue([plan])
  ;(checkDuplicateMember as jest.Mock).mockResolvedValue({ duplicate: false })
})

function fillRequired(form: HTMLElement) {
  fireEvent.change(within(form).getByLabelText("First name"), { target: { value: "Chaltu" } })
  fireEvent.change(within(form).getByLabelText("Last name"), { target: { value: "Bekele" } })
  fireEvent.change(within(form).getByLabelText("Category"), { target: { value: "standard" } })
}

test("registers a member and shows the generated identifiers", async () => {
  ;(createMember as jest.Mock).mockResolvedValue(member)
  render(<MemberRegistry />)

  const form = await screen.findByRole("form", { name: "New member" })
  fillRequired(form)
  fireEvent.change(within(form).getByLabelText("Email"), {
    target: { value: "chaltu@example.org" },
  })
  fireEvent.click(within(form).getByRole("button", { name: "Register member" }))

  await waitFor(() =>
    expect(createMember).toHaveBeenCalledWith(
      expect.objectContaining({
        first_name: "Chaltu",
        last_name: "Bekele",
        category: "standard",
        confirm_duplicate: false,
      })
    )
  )
  expect(await screen.findByRole("status")).toHaveTextContent("MBR-2026-000001")
  expect(screen.getByRole("status")).toHaveTextContent("DIG-abc123")
})

test("shows field-level validation for missing required fields", async () => {
  render(<MemberRegistry />)
  const form = await screen.findByRole("form", { name: "New member" })
  fireEvent.click(within(form).getByRole("button", { name: "Register member" }))

  expect(await within(form).findByText("Enter a first name.")).toBeInTheDocument()
  expect(within(form).getByText("Enter a last name.")).toBeInTheDocument()
  expect(createMember).not.toHaveBeenCalled()
})

test("a duplicate warning requires confirmation before creating", async () => {
  ;(createMember as jest.Mock)
    .mockRejectedValueOnce(
      new ApiRequestError(
        "A member with matching details may already exist. Confirm that this is a different person before saving.",
        409
      )
    )
    .mockResolvedValueOnce(member)
  render(<MemberRegistry />)

  const form = await screen.findByRole("form", { name: "New member" })
  fillRequired(form)
  fireEvent.click(within(form).getByRole("button", { name: "Register member" }))

  // The conflict is shown once, in the duplicate panel, not also as a generic error.
  expect(await screen.findAllByText(/matching details may already exist/)).toHaveLength(1)
  fireEvent.click(screen.getByRole("button", { name: "Register anyway" }))

  await waitFor(() =>
    expect(createMember).toHaveBeenLastCalledWith(
      expect.objectContaining({ confirm_duplicate: true })
    )
  )
})

test("a backend field error is shown on the field", async () => {
  ;(createMember as jest.Mock).mockRejectedValue(
    new ApiRequestError("The member could not be registered.", 400, {
      email: "Enter a valid email address.",
    })
  )
  render(<MemberRegistry />)

  const form = await screen.findByRole("form", { name: "New member" })
  fillRequired(form)
  fireEvent.click(within(form).getByRole("button", { name: "Register member" }))

  expect(await within(form).findByText("Enter a valid email address.")).toBeInTheDocument()
})

test("editing loads the full record and saves without changing identifiers", async () => {
  ;(fetchMembers as jest.Mock).mockResolvedValue([member])
  ;(fetchMember as jest.Mock).mockResolvedValue(fullMember)
  ;(updateMember as jest.Mock).mockResolvedValue(fullMember)
  render(<MemberRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  await waitFor(() => expect(fetchMember).toHaveBeenCalledWith(7))

  const form = await screen.findByRole("form", { name: "Edit member" })
  expect(within(form).getByLabelText("Email")).toHaveValue("chaltu@example.org")
  fireEvent.change(within(form).getByLabelText("Member status"), {
    target: { value: "suspended" },
  })
  fireEvent.click(within(form).getByRole("button", { name: "Save member" }))

  await waitFor(() =>
    expect(updateMember).toHaveBeenCalledWith(7, expect.objectContaining({ status: "suspended" }))
  )
  expect(await screen.findByRole("status")).toHaveTextContent("Member updated.")
})

test("the member list shows masked contact details and the plan name", async () => {
  ;(fetchMembers as jest.Mock).mockResolvedValue([member])
  render(<MemberRegistry />)

  expect(await screen.findByText("MBR-2026-000001")).toBeInTheDocument()
  expect(within(screen.getByRole("table")).getByText("Standard")).toBeInTheDocument()
  expect(screen.getByText("ch***e@example.org")).toBeInTheDocument()
  expect(screen.queryByText("chaltu@example.org")).toBeNull()
})

test("a duplicate warning while editing offers Save anyway", async () => {
  ;(fetchMembers as jest.Mock).mockResolvedValue([member])
  ;(fetchMember as jest.Mock).mockResolvedValue(fullMember)
  ;(updateMember as jest.Mock)
    .mockRejectedValueOnce(new ApiRequestError("duplicate", 409))
    .mockResolvedValueOnce(fullMember)
  render(<MemberRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit member" })
  fireEvent.click(within(form).getByRole("button", { name: "Save member" }))

  const confirm = await screen.findByRole("button", { name: "Save anyway" })
  fireEvent.click(confirm)

  await waitFor(() =>
    expect(updateMember).toHaveBeenLastCalledWith(
      7,
      expect.objectContaining({ confirm_duplicate: true })
    )
  )
})

test("the duplicate check endpoint drives the warning", async () => {
  ;(checkDuplicateMember as jest.Mock).mockResolvedValue({ duplicate: true })
  render(<MemberRegistry />)

  const form = await screen.findByRole("form", { name: "New member" })
  fillRequired(form)
  fireEvent.click(screen.getByRole("button", { name: "Check for a duplicate" }))
  expect(await screen.findByText(/matching details may already exist/)).toBeInTheDocument()
})
