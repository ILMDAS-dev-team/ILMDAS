import { render, screen } from "@testing-library/react"
import StaffHomePage from "./page"
import { fetchStaffDashboard, type StaffDashboard } from "@/lib/dashboard"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/dashboard", () => ({ fetchStaffDashboard: jest.fn() }))

import { useAuth } from "@/context/AuthContext"

const mockFetchDashboard = fetchStaffDashboard as jest.MockedFunction<typeof fetchStaffDashboard>

const staffUser = {
  id: 1,
  username: "admin",
  email: "admin@example.org",
  roles: [{ code: "system_administrator", name: "System Administrator" }],
}

const memberUser = {
  id: 2,
  username: "reader",
  email: "reader@example.org",
  roles: [{ code: "member", name: "Member" }],
}

const dashboardData: StaffDashboard = {
  generated_at: "2026-12-09T08:30:00+00:00",
  catalogue: {
    total: 3,
    published: 2,
    drafts: 1,
    formats: [
      { key: "books", label: "E-books", count: 2 },
      { key: "video", label: "Video", count: 1 },
      { key: "audio", label: "Audio", count: 0 },
      { key: "journals", label: "Journals", count: 0 },
      { key: "archives", label: "Archives & other", count: 0 },
    ],
    monthly: [
      { month: "2026-07", label: "Jul", books: 0, video: 0, audio: 0, journals: 0, archives: 0 },
      { month: "2026-08", label: "Aug", books: 0, video: 0, audio: 0, journals: 0, archives: 0 },
      { month: "2026-09", label: "Sep", books: 0, video: 0, audio: 0, journals: 0, archives: 0 },
      { month: "2026-10", label: "Oct", books: 0, video: 0, audio: 0, journals: 0, archives: 0 },
      { month: "2026-11", label: "Nov", books: 0, video: 0, audio: 0, journals: 0, archives: 0 },
      { month: "2026-12", label: "Dec", books: 2, video: 1, audio: 0, journals: 0, archives: 0 },
    ],
    books_added_last_six_months: 2,
  },
  membership: {
    total: 0,
    active: 0,
    statuses: [
      { code: "active", label: "Active", count: 0 },
      { code: "suspended", label: "Suspended", count: 0 },
      { code: "inactive", label: "Inactive", count: 0 },
    ],
    new_last_six_months: 0,
  },
  circulation: {
    recorded: false,
    loans: 0,
    overdue: 0,
    holds: 0,
    monthly: [
      { month: "2026-07", label: "Jul", loans: 0, previous: 0 },
      { month: "2026-08", label: "Aug", loans: 0, previous: 0 },
      { month: "2026-09", label: "Sep", loans: 0, previous: 0 },
      { month: "2026-10", label: "Oct", loans: 0, previous: 0 },
      { month: "2026-11", label: "Nov", loans: 0, previous: 0 },
      { month: "2026-12", label: "Dec", loans: 0, previous: 0 },
    ],
  },
}

beforeEach(() => {
  jest.clearAllMocks()
  mockFetchDashboard.mockResolvedValue(dashboardData)
})

test("a staff member sees the live library dashboard overview", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: staffUser, loading: false })
  render(<StaffHomePage />)

  expect(
    await screen.findByRole("heading", { name: "Library dashboard", level: 1 })
  ).toBeInTheDocument()
  expect(await screen.findByRole("region", { name: "Collection totals" })).toBeInTheDocument()
})

test("a signed-in reader is denied the staff dashboard", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: memberUser, loading: false })
  render(<StaffHomePage />)

  expect(await screen.findByRole("heading", { name: "Access Denied" })).toBeInTheDocument()
})
