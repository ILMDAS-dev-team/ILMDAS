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

test("an administrator retires a category", async () => {
  ;(updateCategory as jest.Mock).mockResolvedValue({ ...student, is_active: false })
  render(<MemberReferenceDataPage />)

  await screen.findByText("Student")
  fireEvent.click(within(categoriesSection()).getByRole("button", { name: "Retire" }))
  await waitFor(() => expect(updateCategory).toHaveBeenCalledWith(4, { is_active: false }))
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

test("system statuses cannot be retired", async () => {
  render(<MemberReferenceDataPage />)
  const row = (await screen.findByText("Active")).closest("tr") as HTMLElement
  expect(within(row).getByText(/\(system\)/)).toBeInTheDocument()
  expect(within(row).queryByRole("button", { name: "Retire" })).toBeNull()

  fireEvent.click(within(row).getByRole("button", { name: "Edit" }))
  const form = within(statusesSection()).getByRole("form", { name: "Edit status" })
  expect(within(form).getByLabelText("Code")).toBeDisabled()
  expect(within(form).getByLabelText("Counts as an active member")).toBeDisabled()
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
  fireEvent.click(within(form).getByRole("button", { name: "Save category" }))
  expect(await within(form).findByText(/already exists/)).toBeInTheDocument()
})

test.each(["manager", "librarian"])("a %s sees access denied and nothing is loaded", (role) => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user(role), loading: false })
  render(<MemberReferenceDataPage />)

  expect(screen.getByText("Access Denied")).toBeInTheDocument()
  expect(fetchCategories).not.toHaveBeenCalled()
  expect(fetchStatuses).not.toHaveBeenCalled()
})
