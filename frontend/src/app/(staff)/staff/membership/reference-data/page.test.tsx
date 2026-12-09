import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import MemberReferenceDataPage from "./page"
import { ApiRequestError } from "@/lib/apiErrors"
import type { MemberCategory, MemberStatusValue } from "@/lib/referenceData"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/referenceData", () => ({
  ...jest.requireActual("@/lib/referenceData"),
  fetchCategories: jest.fn(),
  createCategory: jest.fn(),
  updateCategory: jest.fn(),
  fetchStatuses: jest.fn(),
  createStatus: jest.fn(),
  updateStatus: jest.fn(),
}))

import { useAuth } from "@/context/AuthContext"
import {
  createCategory,
  createStatus,
  fetchCategories,
  fetchStatuses,
  updateCategory,
  updateStatus,
} from "@/lib/referenceData"

function user(code: string) {
  return { id: 1, username: code, email: "", roles: [{ code, name: code }] }
}

const student: MemberCategory = {
  id: 4,
  code: "student",
  name: "Student",
  description: "",
  is_active: true,
  sort_order: 0,
}

const active: MemberStatusValue = {
  id: 1,
  code: "active",
  name: "Active",
  description: "",
  counts_as_active: true,
  is_active: true,
  is_system: true,
  sort_order: 10,
}

const onHold: MemberStatusValue = {
  id: 2,
  code: "on_hold",
  name: "On hold",
  description: "",
  counts_as_active: false,
  is_active: true,
  is_system: false,
  sort_order: 20,
}

/** The action buttons in a row. */
function rowActions(rowName: string) {
  return within(screen.getByText(rowName).closest("tr") as HTMLElement)
}

function categoriesSection() {
  return screen.getByRole("region", { name: "Member categories" })
}

function statusesSection() {
  return screen.getByRole("region", { name: "Member statuses" })
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("system_administrator"), loading: false })
  ;(fetchCategories as jest.Mock).mockResolvedValue([student])
  ;(fetchStatuses as jest.Mock).mockResolvedValue([active])
})

test("an administrator adds a category, with no fee field", async () => {
  ;(createCategory as jest.Mock).mockResolvedValue({ ...student, id: 5, code: "researcher" })
  render(<MemberReferenceDataPage />)

  expect(await screen.findByText("Student")).toBeInTheDocument()
  const form = within(categoriesSection()).getByRole("form", { name: "New category" })
  expect(within(form).queryByLabelText(/fee|price/i)).toBeNull()
  fireEvent.change(within(form).getByLabelText("Code"), { target: { value: "researcher" } })
  fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Researcher" } })
  fireEvent.click(within(form).getByRole("button", { name: "Save category" }))

  await waitFor(() =>
    expect(createCategory).toHaveBeenCalledWith({
      code: "researcher",
      name: "Researcher",
      description: "",
      sort_order: 0,
    })
  )
  await waitFor(() => expect(fetchCategories).toHaveBeenCalledTimes(2))
})

test("an administrator retires a category after confirming", async () => {
  ;(updateCategory as jest.Mock).mockResolvedValue({ ...student, is_active: false })
  render(<MemberReferenceDataPage />)

  await screen.findByText("Student")
  expect(rowActions("Student").getByRole("button", { name: "Edit" })).toBeInTheDocument()
  fireEvent.click(rowActions("Student").getByRole("button", { name: "Retire" }))

  // Retiring asks first, and nothing is saved until the administrator confirms.
  expect(updateCategory).not.toHaveBeenCalled()
  const dialog = screen.getByRole("dialog", { name: "Retire category?" })
  expect(within(dialog).getByText("Student")).toBeInTheDocument()
  fireEvent.click(within(dialog).getByRole("button", { name: "Retire" }))

  await waitFor(() => expect(updateCategory).toHaveBeenCalledWith(4, { is_active: false }))
})

test("cancelling a retirement changes nothing", async () => {
  render(<MemberReferenceDataPage />)

  await screen.findByText("Student")
  fireEvent.click(rowActions("Student").getByRole("button", { name: "Retire" }))
  fireEvent.click(
    within(screen.getByRole("dialog", { name: "Retire category?" })).getByRole("button", {
      name: "Cancel",
    })
  )

  expect(screen.queryByRole("dialog")).toBeNull()
  expect(updateCategory).not.toHaveBeenCalled()
})

test("a new status says whether it counts as an active member", async () => {
  ;(createStatus as jest.Mock).mockResolvedValue({ ...active, id: 9, is_system: false })
  render(<MemberReferenceDataPage />)

  await screen.findByText("Active")
  const form = within(statusesSection()).getByRole("form", { name: "New status" })
  fireEvent.change(within(form).getByLabelText("Code"), { target: { value: "on_hold" } })
  fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "On hold" } })
  fireEvent.click(within(form).getByRole("button", { name: "Save status" }))

  await waitFor(() =>
    expect(createStatus).toHaveBeenCalledWith(
      expect.objectContaining({ code: "on_hold", name: "On hold", counts_as_active: false })
    )
  )
})

test("system statuses only offer Edit", async () => {
  render(<MemberReferenceDataPage />)
  const row = (await screen.findByText("Active")).closest("tr") as HTMLElement
  expect(within(row).getByText(/\(system\)/)).toBeInTheDocument()
  expect(within(row).queryByRole("button", { name: "Retire" })).toBeNull()
  expect(within(row).queryByRole("button", { name: "Delete" })).toBeNull()
  fireEvent.click(within(row).getByRole("button", { name: "Edit" }))

  const form = within(statusesSection()).getByRole("form", { name: "Edit status" })
  expect(within(form).getByLabelText("Code")).toBeDisabled()
  expect(within(form).getByLabelText("Counts as an active member")).toBeDisabled()
})

test("a status is soft deleted from its action menu", async () => {
  ;(fetchStatuses as jest.Mock).mockResolvedValue([active, onHold])
  ;(updateStatus as jest.Mock).mockResolvedValue({ ...onHold, is_active: false })
  render(<MemberReferenceDataPage />)

  await screen.findByText("On hold")
  fireEvent.click(rowActions("On hold").getByRole("button", { name: "Delete" }))

  const dialog = screen.getByRole("dialog", { name: "Delete status?" })
  expect(within(dialog).getByText(/soft delete/i)).toBeInTheDocument()
  fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }))

  await waitFor(() => expect(updateStatus).toHaveBeenCalledWith(2, { is_active: false }))
})

test("the description has rich-text formatting controls", async () => {
  render(<MemberReferenceDataPage />)
  await screen.findByText("Student")
  const form = within(categoriesSection()).getByRole("form", { name: "New category" })

  for (const name of ["Bold", "Italic", "Heading 1", "Heading 2", "Insert link"]) {
    expect(within(form).getByRole("button", { name })).toBeInTheDocument()
  }
  expect(within(form).getByRole("textbox", { name: "Description" })).toHaveAttribute(
    "contenteditable",
    "true"
  )
})

test("the back button links to the membership workspace", async () => {
  render(<MemberReferenceDataPage />)
  await screen.findByText("Student")
  expect(screen.getByRole("link", { name: /back to membership/i })).toHaveAttribute(
    "href",
    "/staff/membership"
  )
})

test("a backend field error is shown on the field", async () => {
  ;(createCategory as jest.Mock).mockRejectedValue(
    new ApiRequestError("The category could not be saved.", 400, {
      code: "member category with this code already exists.",
    })
  )
  render(<MemberReferenceDataPage />)
  await screen.findByText("Student")
  const form = within(categoriesSection()).getByRole("form", { name: "New category" })
  fireEvent.change(within(form).getByLabelText("Code"), { target: { value: "researcher" } })
  fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Researcher" } })
  fireEvent.click(within(form).getByRole("button", { name: "Save category" }))
  expect(await within(form).findByText(/already exists/)).toBeInTheDocument()
})

test("a code must use letters, numbers, hyphens and underscores only", async () => {
  render(<MemberReferenceDataPage />)
  await screen.findByText("Student")
  const form = within(categoriesSection()).getByRole("form", { name: "New category" })
  fireEvent.change(within(form).getByLabelText("Code"), { target: { value: "not a code" } })
  fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Not a code" } })
  fireEvent.click(within(form).getByRole("button", { name: "Save category" }))

  expect(await within(form).findByText(/letters, numbers, - and _ only/)).toBeInTheDocument()
  expect(createCategory).not.toHaveBeenCalled()
})

test("a duplicate code is refused before it reaches the server", async () => {
  render(<MemberReferenceDataPage />)
  await screen.findByText("Student")
  const form = within(categoriesSection()).getByRole("form", { name: "New category" })
  fireEvent.change(within(form).getByLabelText("Code"), { target: { value: "STUDENT" } })
  fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Other" } })
  fireEvent.click(within(form).getByRole("button", { name: "Save category" }))

  expect(await within(form).findByText(/code is already used/)).toBeInTheDocument()
  expect(createCategory).not.toHaveBeenCalled()
})

test.each(["manager", "librarian"])("a %s sees access denied and nothing is loaded", (role) => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user(role), loading: false })
  render(<MemberReferenceDataPage />)

  expect(screen.getByText("Access Denied")).toBeInTheDocument()
  expect(fetchCategories).not.toHaveBeenCalled()
  expect(fetchStatuses).not.toHaveBeenCalled()
})
