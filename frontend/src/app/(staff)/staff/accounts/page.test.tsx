import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import StaffAccountsPage from "./page"
import { ApiRequestError } from "@/lib/apiErrors"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/registration", () => ({
  createStaffAccount: jest.fn(),
  resendStaffInvite: jest.fn(),
  fetchStaffAccounts: jest.fn(),
  updateStaffProfile: jest.fn(),
  deactivateStaffAccount: jest.fn(),
}))
jest.mock("@/lib/roles", () => ({
  ...jest.requireActual("@/lib/roles"),
  assignUserRole: jest.fn(),
  removeUserRole: jest.fn(),
}))

import { useAuth } from "@/context/AuthContext"
import {
  createStaffAccount,
  deactivateStaffAccount,
  fetchStaffAccounts,
  resendStaffInvite,
  updateStaffProfile,
} from "@/lib/registration"
import { assignUserRole, removeUserRole } from "@/lib/roles"

const admin = {
  id: 1,
  username: "admin",
  email: "admin@example.org",
  roles: [{ code: "system_administrator", name: "System Administrator" }],
}

const mockAccounts = [
  {
    id: 7,
    username: "lensa",
    email: "lensa@example.org",
    first_name: "Lensa",
    last_name: "Bekele",
    status: "active",
    roles: [{ code: "librarian", name: "Librarian" }],
    created_at: "2026-01-15T10:00:00Z",
    email_sent: true,
  },
  {
    id: 8,
    username: "kale",
    email: "kale@example.org",
    first_name: "Kale",
    last_name: "Hundessa",
    status: "pending",
    roles: [{ code: "digital_archivist", name: "Digital Archivist" }],
    created_at: "2026-02-20T10:00:00Z",
    email_sent: true,
  },
  {
    id: 9,
    username: "member1",
    email: "member@example.org",
    first_name: "Member",
    last_name: "One",
    status: "active",
    roles: [{ code: "member", name: "Member" }],
    created_at: "2026-03-01T10:00:00Z",
    email_sent: true,
  },
]

function signal(message: string) {
  return `New invite has been sent: ${message}`
}

function rowFor(name: string) {
  const row = screen.getByText(name).closest("tr")
  if (!row) throw new Error(`No row for ${name}`)
  return row
}

function fillRegistration() {
  fireEvent.change(screen.getByLabelText("First name"), { target: { value: "Lensa" } })
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "lensa@example.org" } })
  fireEvent.change(screen.getByLabelText("Username"), { target: { value: "lensa" } })
  fireEvent.click(screen.getByRole("checkbox", { name: "Librarian" }))
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(useAuth as jest.Mock).mockReturnValue({ user: admin, loading: false })
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue(mockAccounts)
})

// ---- Registration (existing workflow) ----

test("an administrator registers a librarian and sees that the invite was sent", async () => {
  ;(createStaffAccount as jest.Mock).mockResolvedValue({
    id: 7,
    username: "lensa",
    email: "lensa@example.org",
    status: "pending",
    roles: [],
  })
  render(<StaffAccountsPage />)
  fillRegistration()
  fireEvent.click(screen.getByRole("button", { name: "Create account and send invite" }))

  expect(await screen.findByText("Invite sent to lensa@example.org.")).toBeInTheDocument()
  expect(createStaffAccount).toHaveBeenCalledWith({
    username: "lensa",
    email: "lensa@example.org",
    first_name: "Lensa",
    last_name: "",
    roles: ["librarian"],
  })
})

test("only staff roles are offered", () => {
  render(<StaffAccountsPage />)
  expect(screen.queryByRole("checkbox", { name: "Member" })).toBeNull()
  expect(screen.queryByRole("checkbox", { name: "Guest" })).toBeNull()
  expect(screen.getAllByRole("checkbox")).toHaveLength(6)
})

test("a role is required before calling the API", () => {
  render(<StaffAccountsPage />)
  fireEvent.change(screen.getByLabelText("Username"), { target: { value: "x" } })
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "x@example.org" } })
  fireEvent.click(screen.getByRole("button", { name: "Create account and send invite" }))

  expect(screen.getByText("Choose at least one role.")).toBeInTheDocument()
  expect(createStaffAccount).not.toHaveBeenCalled()
})

test("a taken username or email shows the generic message", async () => {
  ;(createStaffAccount as jest.Mock).mockRejectedValue(
    new ApiRequestError("An account cannot be created with these details.", 400)
  )
  render(<StaffAccountsPage />)
  fillRegistration()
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

test("a failed invite email can be resent from the creation warning", async () => {
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue([])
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
  fillRegistration()
  fireEvent.click(screen.getByRole("button", { name: "Create account and send invite" }))

  const warning = await screen.findByRole("alert")
  expect(warning).toHaveTextContent("could not be sent")
  fireEvent.click(within(warning).getByRole("button", { name: "Resend invite" }))

  expect(await screen.findByText("A new invite has been sent to 'lensa'.")).toBeInTheDocument()
  expect(resendStaffInvite).toHaveBeenCalledWith(7)
  expect(screen.queryByRole("button", { name: "Resend invite" })).toBeNull()
})

// ---- List ----

test("displays only staff accounts with the required columns", async () => {
  render(<StaffAccountsPage />)

  expect(
    await screen.findByRole("heading", { level: 1, name: "Existing Staff Accounts" })
  ).toBeInTheDocument()
  expect(await screen.findByText("Lensa Bekele")).toBeInTheDocument()
  expect(await screen.findByText("Kale Hundessa")).toBeInTheDocument()
  expect(screen.queryByText("Member One")).not.toBeInTheDocument()

  for (const heading of [
    "Full Name",
    "Email / Username",
    "Assigned Role",
    "Account Status",
    "Date Created",
    "Actions",
  ]) {
    expect(screen.getByRole("columnheader", { name: heading })).toBeInTheDocument()
  }
})

test("shows status badges and the created date", async () => {
  render(<StaffAccountsPage />)

  await screen.findByText("Lensa Bekele")
  const lensa = within(rowFor("Lensa Bekele"))
  expect(lensa.getByText("Active")).toBeInTheDocument()
  expect(lensa.getByText("Librarian", { selector: ".staff-role-badge" })).toBeInTheDocument()
  expect(lensa.getByText("1/15/2026")).toBeInTheDocument()
})

test("searches by name, username, or email", async () => {
  render(<StaffAccountsPage />)
  await screen.findByText("Lensa Bekele")

  fireEvent.change(screen.getByLabelText("Search"), { target: { value: "kale" } })

  expect(screen.getByText("Kale Hundessa")).toBeInTheDocument()
  expect(screen.queryByText("Lensa Bekele")).not.toBeInTheDocument()
})

test("filters by role", async () => {
  render(<StaffAccountsPage />)
  await screen.findByText("Lensa Bekele")

  fireEvent.change(screen.getByLabelText("Role"), { target: { value: "librarian" } })

  expect(screen.getByText("Lensa Bekele")).toBeInTheDocument()
  expect(screen.queryByText("Kale Hundessa")).not.toBeInTheDocument()
})

test("filters by account status", async () => {
  render(<StaffAccountsPage />)
  await screen.findByText("Lensa Bekele")

  fireEvent.change(screen.getByLabelText("Status"), { target: { value: "pending" } })

  expect(screen.getByText("Kale Hundessa")).toBeInTheDocument()
  expect(screen.queryByText("Lensa Bekele")).not.toBeInTheDocument()
})

test("paginates the account list", async () => {
  const many = Array.from({ length: 10 }, (_, index) => ({
    id: 100 + index,
    username: `person${index}`,
    email: `person${index}@example.org`,
    first_name: "Person",
    last_name: String(index),
    status: "active",
    roles: [{ code: "librarian", name: "Librarian" }],
    created_at: "2026-01-01T00:00:00Z",
  }))
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue(many)

  render(<StaffAccountsPage />)
  await screen.findByText("Person 0")

  expect(screen.getByText("Showing 1–8 of 10")).toBeInTheDocument()
  expect(screen.queryByText("Person 8")).not.toBeInTheDocument()

  fireEvent.click(screen.getByRole("button", { name: "Next page" }))

  expect(await screen.findByText("Person 8")).toBeInTheDocument()
  expect(screen.queryByText("Person 0")).not.toBeInTheDocument()
})

test("shows an empty state when filters match nothing", async () => {
  render(<StaffAccountsPage />)
  await screen.findByText("Lensa Bekele")

  fireEvent.change(screen.getByLabelText("Search"), { target: { value: "nobody-here" } })

  expect(screen.getByText("No staff accounts match your filters.")).toBeInTheDocument()
})

test("shows loading state while fetching accounts", () => {
  ;(fetchStaffAccounts as jest.Mock).mockImplementation(() => new Promise(() => {}))
  render(<StaffAccountsPage />)

  expect(screen.getByText("Loading…")).toBeInTheDocument()
})

test("shows an error when fetching accounts fails", async () => {
  ;(fetchStaffAccounts as jest.Mock).mockRejectedValue(new ApiRequestError("Network error", 500))
  render(<StaffAccountsPage />)

  expect(await screen.findByRole("alert")).toHaveTextContent("Network error")
})

test("shows an empty state when no staff accounts exist", async () => {
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue([])
  render(<StaffAccountsPage />)

  expect(await screen.findByText("No staff accounts yet.")).toBeInTheDocument()
})

test("shows an empty state when only member accounts exist", async () => {
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue([mockAccounts[2]])
  render(<StaffAccountsPage />)

  expect(await screen.findByText("No staff accounts yet.")).toBeInTheDocument()
})

test("resends an invite for a pending account from the row actions", async () => {
  ;(resendStaffInvite as jest.Mock).mockResolvedValue({ detail: signal("'kale'") })
  render(<StaffAccountsPage />)
  await screen.findByText("Kale Hundessa")

  fireEvent.click(within(rowFor("Kale Hundessa")).getByRole("button", { name: "Resend invite" }))

  expect(await screen.findByText(signal("'kale'"))).toBeInTheDocument()
  expect(resendStaffInvite).toHaveBeenCalledWith(8)
})

// ---- Edit profile ----

test("edits a staff profile in a pre-populated dialog", async () => {
  ;(updateStaffProfile as jest.Mock).mockResolvedValue({
    ...mockAccounts[0],
    first_name: "Lensaa",
  })
  render(<StaffAccountsPage />)
  await screen.findByText("Lensa Bekele")

  fireEvent.click(within(rowFor("Lensa Bekele")).getByRole("button", { name: "Edit profile" }))
  const dialog = screen.getByRole("dialog", { name: "Edit profile: lensa" })
  expect(within(dialog).getByLabelText("First name")).toHaveValue("Lensa")
  expect(within(dialog).getByLabelText("Last name")).toHaveValue("Bekele")
  expect(within(dialog).getByLabelText("Email")).toHaveValue("lensa@example.org")

  fireEvent.change(within(dialog).getByLabelText("First name"), {
    target: { value: "Lensaa" },
  })
  fireEvent.click(within(dialog).getByRole("button", { name: "Save profile" }))

  await waitFor(() =>
    expect(updateStaffProfile).toHaveBeenCalledWith(7, {
      first_name: "Lensaa",
      last_name: "Bekele",
      email: "lensa@example.org",
    })
  )
  expect(await screen.findByText("Lensaa Bekele")).toBeInTheDocument()
  expect(await screen.findByText("Profile updated for lensa.")).toBeInTheDocument()
})

test("validates the email before saving a profile", async () => {
  render(<StaffAccountsPage />)
  await screen.findByText("Lensa Bekele")

  fireEvent.click(within(rowFor("Lensa Bekele")).getByRole("button", { name: "Edit profile" }))
  const dialog = screen.getByRole("dialog", { name: "Edit profile: lensa" })
  fireEvent.change(within(dialog).getByLabelText("Email"), { target: { value: "not-an-email" } })
  fireEvent.click(within(dialog).getByRole("button", { name: "Save profile" }))

  expect(within(dialog).getByText("Enter a valid email address.")).toBeInTheDocument()
  expect(updateStaffProfile).not.toHaveBeenCalled()
})

// ---- Change role ----

test("changes a staff role from the Roles dropdown and updates the row", async () => {
  ;(assignUserRole as jest.Mock).mockResolvedValue(undefined)
  ;(removeUserRole as jest.Mock).mockResolvedValue(undefined)
  render(<StaffAccountsPage />)
  await screen.findByText("Lensa Bekele")

  const select = within(rowFor("Lensa Bekele")).getByLabelText("Change role for lensa")
  fireEvent.change(select, { target: { value: "manager" } })

  const dialog = screen.getByRole("dialog", { name: "Change role: lensa" })
  expect(within(dialog).getByLabelText("New role")).toHaveValue("manager")
  fireEvent.click(within(dialog).getByRole("button", { name: "Save role" }))

  await waitFor(() => expect(assignUserRole).toHaveBeenCalledWith(7, "manager"))
  expect(removeUserRole).toHaveBeenCalledWith(7, "librarian")
  expect(await screen.findByText("Role updated for lensa.")).toBeInTheDocument()
  expect(
    within(rowFor("Lensa Bekele")).getByText("Manager", { selector: ".staff-role-badge" })
  ).toBeInTheDocument()
})

// ---- Remove ----

test("removes a staff account through a confirmation dialog", async () => {
  const deactivated = mockAccounts.map((account) =>
    account.id === 7 ? { ...account, status: "deactivated" } : account
  )
  ;(fetchStaffAccounts as jest.Mock)
    .mockResolvedValueOnce(mockAccounts)
    .mockResolvedValueOnce(deactivated)
  ;(deactivateStaffAccount as jest.Mock).mockResolvedValue({
    detail: "User deactivated successfully.",
    status: "deactivated",
  })
  render(<StaffAccountsPage />)
  await screen.findByText("Lensa Bekele")

  fireEvent.click(within(rowFor("Lensa Bekele")).getByRole("button", { name: "Remove" }))
  const dialog = screen.getByRole("dialog", { name: "Remove staff account?" })
  expect(dialog).toHaveTextContent("Lensa Bekele")
  fireEvent.click(within(dialog).getByRole("button", { name: "Remove account" }))

  await waitFor(() => expect(deactivateStaffAccount).toHaveBeenCalledWith(7))
  expect(
    await screen.findByText("Lensa Bekele has been removed from the workspace.")
  ).toBeInTheDocument()
  expect(fetchStaffAccounts).toHaveBeenCalledTimes(2)
  await waitFor(() =>
    expect(within(rowFor("Lensa Bekele")).getByText("Deactivated")).toBeInTheDocument()
  )
})

test("loads all staff accounts but leaves out the signed-in administrator", async () => {
  const self = {
    id: 1,
    username: "admin",
    email: "admin@example.org",
    first_name: "Ada",
    last_name: "Admin",
    status: "active",
    roles: [{ code: "system_administrator", name: "System Administrator" }],
    created_at: "2026-01-01T00:00:00Z",
  }
  ;(fetchStaffAccounts as jest.Mock).mockResolvedValue([self, ...mockAccounts])
  render(<StaffAccountsPage />)

  expect(await screen.findByText("Lensa Bekele")).toBeInTheDocument()
  expect(await screen.findByText("Kale Hundessa")).toBeInTheDocument()
  expect(screen.queryByText("Ada Admin")).not.toBeInTheDocument()
  expect(screen.queryByText("@admin")).not.toBeInTheDocument()
})
