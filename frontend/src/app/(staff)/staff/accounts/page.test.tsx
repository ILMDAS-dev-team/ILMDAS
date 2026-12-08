import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import StaffAccountsPage from "./page"
import { ApiRequestError } from "@/lib/apiErrors"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/registration", () => ({
  createStaffAccount: jest.fn(),
  resendStaffInvite: jest.fn(),
  fetchStaffAccounts: jest.fn(),
}))
jest.mock("@/lib/roles", () => ({
  ...jest.requireActual("@/lib/roles"),
  assignUserRole: jest.fn(),
  removeUserRole: jest.fn(),
}))

import { useAuth } from "@/context/AuthContext"
import { createStaffAccount, resendStaffInvite, fetchStaffAccounts } from "@/lib/registration"
import { assignUserRole, removeUserRole } from "@/lib/roles"

const admin = {
  id: 1,
  username: "admin",
  email: "",
  roles: [{ code: "system_administrator", name: "System Administrator" }],
}

const mockAccounts = [
  {
    id: 7,
    username: "lensa",
    email: "lensa@example.org",
    status: "active",
    roles: [{ code: "librarian", name: "Librarian" }],
    email_sent: true,
  },
  {
    id: 8,
    username: "kale",
    email: "kale@example.org",
    status: "pending",
    roles: [{ code: "digital_archivist", name: "Digital Archivist" }],
    email_sent: true,
  },
  {
    id: 9,
    username: "member1",
    email: "member@example.org",
    status: "active",
    roles: [{ code: "member", name: "Member" }],
    email_sent: true,
  },
]

function fill() {
  fireEvent.change(screen.getByLabelText("First name"), { target: { value: "Lensa" } })
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "lensa@example.org" } })
  fireEvent.change(screen.getByLabelText("Username"), { target: { value: "lensa" } })
  fireEvent.click(screen.getByRole("checkbox", { name: "Librarian" }))
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue(mockAccounts)
})

test("an administrator registers a librarian and sees that the invite was sent", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(createStaffAccount as jest.Mock).mockResolvedValue({
    id: 7,
    username: "lensa",
    email: "lensa@example.org",
    status: "pending",
    roles: [],
  })
  render(<StaffAccountsPage />)
  fill()
  fireEvent.click(screen.getByRole("button", { name: "Create account and send invite" }))

  expect(await screen.findByRole("status")).toHaveTextContent("Invite sent to lensa@example.org.")
  expect(createStaffAccount).toHaveBeenCalledWith({
    username: "lensa",
    email: "lensa@example.org",
    first_name: "Lensa",
    last_name: "",
    roles: ["librarian"],
  })
})

test("only staff roles are offered", () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  render(<StaffAccountsPage />)
  expect(screen.queryByRole("checkbox", { name: "Member" })).toBeNull()
  expect(screen.queryByRole("checkbox", { name: "Guest" })).toBeNull()
  expect(screen.getAllByRole("checkbox")).toHaveLength(6)
})

test("a role is required before calling the API", () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  render(<StaffAccountsPage />)
  fireEvent.change(screen.getByLabelText("Username"), { target: { value: "x" } })
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "x@example.org" } })
  fireEvent.click(screen.getByRole("button", { name: "Create account and send invite" }))

  expect(screen.getByText("Choose at least one role.")).toBeInTheDocument()
  expect(createStaffAccount).not.toHaveBeenCalled()
})

test("a taken username or email shows the generic message", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(createStaffAccount as jest.Mock).mockRejectedValue(
    new ApiRequestError("An account cannot be created with these details.", 400)
  )
  render(<StaffAccountsPage />)
  fill()
  fireEvent.click(screen.getByRole("button", { name: "Create account and send invite" }))

  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent("cannot be created with these details")
  )
})

test("non-administrators see access denied", () => {
  ;(useAuth as jest.Mock).mockReturnValue({
    user: { ...admin, roles: [{ code: "librarian", name: "Librarian" }] },
    loading: false,
  })
  render(<StaffAccountsPage />)
  expect(screen.getByText("Access Denied")).toBeInTheDocument()
})

test("a failed invite email can be resent", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(createStaffAccount as jest.Mock).mockResolvedValue({
    id: 7,
    username: "lensa",
    email: "lensa@example.org",
    status: "pending",
    roles: [],
    email_sent: false,
  })
  ;(resendStaffInvite as jest.Mock).mockResolvedValue({
    detail: "A new invite has been sent to 'lensa'.",
  })
  render(<StaffAccountsPage />)
  fill()
  fireEvent.click(screen.getByRole("button", { name: "Create account and send invite" }))

  expect(await screen.findByRole("alert")).toHaveTextContent("could not be sent")
  // Click the resend invite button in the form (not the table)
  fireEvent.click(screen.getByRole("button", { name: "Resend invite" }))

  expect(await screen.findByRole("status")).toHaveTextContent("A new invite has been sent")
  expect(resendStaffInvite).toHaveBeenCalledWith(7)
  expect(screen.queryByRole("button", { name: "Resend invite" })).toBeNull()
})

test("displays existing staff accounts in a table", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  render(<StaffAccountsPage />)

  expect(await screen.findByText("Existing staff accounts")).toBeInTheDocument()
  expect(await screen.findByText("lensa")).toBeInTheDocument()
  expect(await screen.findByText("kale")).toBeInTheDocument()
  // Member account should not appear in staff accounts table
  expect(screen.queryByText("member1")).not.toBeInTheDocument()
})

test("shows status badges for staff accounts", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  render(<StaffAccountsPage />)

  expect(await screen.findByText("active")).toBeInTheDocument()
  expect(await screen.findByText("pending")).toBeInTheDocument()
})

test("shows role badges with remove buttons", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  render(<StaffAccountsPage />)

  // Wait for accounts to load
  await screen.findByText("lensa")
  // Find role badges in the table (not in the form)
  const table = screen.getByText("Existing staff accounts").closest("section")
  expect(await table?.querySelector(".staff-role-badge")?.textContent).toContain("Librarian")
  expect(await table?.querySelectorAll(".staff-role-badge")).toHaveLength(2)
  // Check for remove buttons
  const removeButtons = screen.getAllByLabelText(/Remove .* role/)
  expect(removeButtons).toHaveLength(2)
})

test("shows add role buttons for missing staff roles", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  render(<StaffAccountsPage />)

  // Wait for accounts to load
  await screen.findByText("lensa")
  // lensa has librarian, should show other staff roles to add in the table
  const table = screen.getByText("Existing staff accounts").closest("section")
  expect(await table?.querySelector(".staff-role-add button:first-child")?.textContent).toContain(
    "System Administrator"
  )
  expect(await table?.querySelector(".staff-role-add button:nth-child(2)")?.textContent).toContain(
    "Digital Archivist"
  )
  expect(await table?.querySelector(".staff-role-add button:nth-child(3)")?.textContent).toContain(
    "Journal Editor"
  )
  expect(await table?.querySelector(".staff-role-add button:nth-child(4)")?.textContent).toContain(
    "Manager"
  )
  expect(await table?.querySelector(".staff-role-add button:nth-child(5)")?.textContent).toContain(
    "Integration Administrator"
  )
  // Should not show Member or Guest
  expect(screen.queryByText("+ Member")).not.toBeInTheDocument()
  expect(screen.queryByText("+ Guest")).not.toBeInTheDocument()
})

test("can add a role to an existing staff account", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(assignUserRole as jest.Mock).mockResolvedValue(undefined)
  render(<StaffAccountsPage />)

  // Wait for accounts to load
  await screen.findByText("lensa")
  // Click add Digital Archivist role for lensa
  fireEvent.click(screen.getByText("+ Digital Archivist"))

  await waitFor(() => expect(assignUserRole).toHaveBeenCalledWith(7, "digital_archivist"))
})

test("can remove a role from an existing staff account", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(removeUserRole as jest.Mock).mockResolvedValue(undefined)
  render(<StaffAccountsPage />)

  // Wait for accounts to load
  await screen.findByText("lensa")
  // Click remove Librarian role for lensa
  fireEvent.click(screen.getByLabelText("Remove Librarian role"))

  await waitFor(() => expect(removeUserRole).toHaveBeenCalledWith(7, "librarian"))
})

test("can resend invite for pending account with failed email", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  // Add an account with failed email
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue([
    ...mockAccounts,
    {
      id: 10,
      username: "pending_failed",
      email: "pending@example.org",
      status: "pending",
      roles: [{ code: "librarian", name: "Librarian" }],
      email_sent: false,
    },
  ])
  ;(resendStaffInvite as jest.Mock).mockResolvedValue({
    detail: "A new invite has been sent to 'pending_failed'.",
  })
  render(<StaffAccountsPage />)

  // Wait for accounts to load
  await screen.findByText("pending_failed")
  // Find and click resend invite for pending_failed (pending, email_sent: false)
  fireEvent.click(screen.getByRole("button", { name: "Resend invite" }))

  await waitFor(() => expect(resendStaffInvite).toHaveBeenCalledWith(10))
})

test("shows 'Invite sent' for pending account with successful email", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  render(<StaffAccountsPage />)

  // Wait for accounts to load
  await screen.findByText("lensa")
  // Find the invite sent span in the table
  const table = screen.getByText("Existing staff accounts").closest("section")
  expect(await table?.querySelector(".staff-invite-sent")?.textContent).toBe("Invite sent")
})

test("shows 'Active' for active accounts", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  render(<StaffAccountsPage />)

  // Wait for accounts to load
  await screen.findByText("lensa")
  expect(await screen.findByText("Active")).toBeInTheDocument()
})

test("shows loading state while fetching accounts", () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(fetchStaffAccounts as jest.Mock).mockImplementation(() => new Promise(() => {}))
  render(<StaffAccountsPage />)

  expect(screen.getByText("Loading…")).toBeInTheDocument()
})

test("shows error when fetching accounts fails", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(fetchStaffAccounts as jest.Mock).mockRejectedValue(new ApiRequestError("Network error", 500))
  render(<StaffAccountsPage />)

  expect(await screen.findByRole("alert")).toHaveTextContent("Network error")
})

test("shows 'No staff accounts yet' when no staff accounts exist", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue([])
  render(<StaffAccountsPage />)

  expect(await screen.findByText("No staff accounts yet.")).toBeInTheDocument()
})

test("shows 'No staff accounts yet' when only member accounts exist", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue([
    {
      id: 9,
      username: "member1",
      email: "member@example.org",
      status: "active",
      roles: [{ code: "member", name: "Member" }],
      email_sent: true,
    },
  ])
  render(<StaffAccountsPage />)

  expect(await screen.findByText("No staff accounts yet.")).toBeInTheDocument()
})
