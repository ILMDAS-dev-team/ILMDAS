import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { MemberRegistry } from "./MemberRegistry"
import { ApiRequestError } from "@/lib/apiErrors"
import type { Member } from "@/lib/members"

jest.mock("@/lib/members", () => ({
  ...jest.requireActual("@/lib/members"),
  fetchMembers: jest.fn(),
  fetchMember: jest.fn(),
  updateMember: jest.fn(),
}))

import { fetchMember, fetchMembers, updateMember } from "@/lib/members"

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
  user: 12,
  created_at: "2026-11-30T09:00:00Z",
}

const fullMember: Member = { ...member, email: "chaltu@example.org", phone: "+251911223344" }

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchMembers as jest.Mock).mockResolvedValue([member])
  ;(fetchMember as jest.Mock).mockResolvedValue(fullMember)
})

test("there is no way to create a member by hand", async () => {
  render(<MemberRegistry />)
  expect(await screen.findByText("MBR-2026-000001")).toBeInTheDocument()
  expect(screen.queryByRole("form", { name: "New member" })).toBeNull()
  expect(screen.queryByRole("button", { name: /register/i })).toBeNull()
  expect(screen.getByText(/created when a paid membership request is approved/)).toBeInTheDocument()
})

test("the member list shows masked contact details and the plan name", async () => {
  render(<MemberRegistry />)

  expect(await screen.findByText("MBR-2026-000001")).toBeInTheDocument()
  expect(within(screen.getByRole("table")).getByText("Standard")).toBeInTheDocument()
  expect(screen.getByText("ch***e@example.org")).toBeInTheDocument()
  expect(screen.queryByText("chaltu@example.org")).toBeNull()
})

test("an empty register says so", async () => {
  ;(fetchMembers as jest.Mock).mockResolvedValue([])
  render(<MemberRegistry />)
  expect(await screen.findByText("No members yet.")).toBeInTheDocument()
})

test("editing loads the full record and saves the profile and status", async () => {
  ;(updateMember as jest.Mock).mockResolvedValue({ ...fullMember, status: "suspended" })
  render(<MemberRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  await waitFor(() => expect(fetchMember).toHaveBeenCalledWith(7))

  const form = await screen.findByRole("form", { name: "Edit member" })
  expect(within(form).getByLabelText("Email")).toHaveValue("chaltu@example.org")
  expect(within(form).getByText(/Category: Standard/)).toBeInTheDocument()
  fireEvent.change(within(form).getByLabelText("Member status"), {
    target: { value: "suspended" },
  })
  fireEvent.click(within(form).getByRole("button", { name: "Save member" }))

  await waitFor(() =>
    expect(updateMember).toHaveBeenCalledWith(7, {
      first_name: "Chaltu",
      last_name: "Bekele",
      email: "chaltu@example.org",
      phone: "+251911223344",
      status: "suspended",
    })
  )
  expect(await screen.findByRole("status")).toHaveTextContent("Member MBR-2026-000001 updated.")
  expect(screen.queryByRole("form", { name: "Edit member" })).toBeNull()
})

test("a missing first name is caught before saving", async () => {
  render(<MemberRegistry />)
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit member" })

  fireEvent.change(within(form).getByLabelText("First name"), { target: { value: " " } })
  fireEvent.click(within(form).getByRole("button", { name: "Save member" }))

  expect(await within(form).findByText("Enter a first name.")).toBeInTheDocument()
  expect(updateMember).not.toHaveBeenCalled()
})

test("a backend field error is shown on the field", async () => {
  ;(updateMember as jest.Mock).mockRejectedValue(
    new ApiRequestError("The member could not be updated.", 400, {
      email: "Enter a valid email address.",
    })
  )
  render(<MemberRegistry />)
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit member" })
  fireEvent.click(within(form).getByRole("button", { name: "Save member" }))

  expect(await within(form).findByText("Enter a valid email address.")).toBeInTheDocument()
})

test("cancel closes the edit form without saving", async () => {
  render(<MemberRegistry />)
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit member" })
  fireEvent.click(within(form).getByRole("button", { name: "Cancel" }))

  expect(screen.queryByRole("form", { name: "Edit member" })).toBeNull()
  expect(updateMember).not.toHaveBeenCalled()
})
