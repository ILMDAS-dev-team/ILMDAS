import { fireEvent, render, screen, within } from "@testing-library/react"
import { LibraryDashboard } from "@/components/LibraryDashboard"
import { ApiRequestError } from "@/lib/apiErrors"
import { fetchStaffDashboard, type StaffDashboard } from "@/lib/dashboard"

jest.mock("@/lib/dashboard", () => ({
  fetchStaffDashboard: jest.fn(),
}))

const mockFetchDashboard = fetchStaffDashboard as jest.MockedFunction<typeof fetchStaffDashboard>

const dashboardData: StaffDashboard = {
  generated_at: "2026-12-09T08:30:00+00:00",
  catalogue: {
    total: 37,
    published: 12,
    drafts: 25,
    formats: [
      { key: "books", label: "E-books", count: 16 },
      { key: "video", label: "Video", count: 4 },
      { key: "audio", label: "Audio", count: 3 },
      { key: "journals", label: "Journals", count: 6 },
      { key: "archives", label: "Archives & other", count: 8 },
    ],
    monthly: [
      { month: "2026-07", label: "Jul", books: 2, video: 0, audio: 1, journals: 0, archives: 1 },
      { month: "2026-08", label: "Aug", books: 1, video: 1, audio: 0, journals: 1, archives: 0 },
      { month: "2026-09", label: "Sep", books: 2, video: 0, audio: 1, journals: 1, archives: 2 },
      { month: "2026-10", label: "Oct", books: 1, video: 1, audio: 0, journals: 1, archives: 1 },
      { month: "2026-11", label: "Nov", books: 3, video: 0, audio: 0, journals: 0, archives: 2 },
      { month: "2026-12", label: "Dec", books: 5, video: 2, audio: 1, journals: 3, archives: 2 },
    ],
    books_added_last_six_months: 14,
  },
  membership: {
    total: 9,
    active: 7,
    statuses: [
      { code: "active", label: "Active", count: 7 },
      { code: "suspended", label: "Suspended", count: 1 },
      { code: "inactive", label: "Inactive", count: 1 },
    ],
    new_last_six_months: 4,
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

test("renders live totals without guest-facing workspace controls", async () => {
  render(<LibraryDashboard />)

  expect(screen.getByRole("heading", { name: "Library dashboard", level: 1 })).toBeInTheDocument()
  expect(screen.getByText("Discover the knowledge in your digital collection.")).toBeInTheDocument()

  const totals = await screen.findByRole("region", { name: "Collection totals" })
  for (const label of ["Total books", "Total videos", "Total audio", "Total journals"]) {
    expect(within(totals).getByText(label)).toBeInTheDocument()
  }
  expect(within(totals).getByText("16")).toBeInTheDocument()
  expect(within(totals).getByText("4")).toBeInTheDocument()
  expect(within(totals).getByText("3")).toBeInTheDocument()
  expect(within(totals).getByText("6")).toBeInTheDocument()

  // The overview is for signed-in staff only: no breadcrumb, sample-data badge,
  // language picker or sign-in call to action.
  expect(screen.queryByText("Workspace")).not.toBeInTheDocument()
  expect(screen.queryByText("Example data")).not.toBeInTheDocument()
  expect(screen.queryByLabelText("Language")).not.toBeInTheDocument()
  expect(screen.queryByRole("link", { name: /Sign in/ })).not.toBeInTheDocument()
})

test("renders live collection, explore links, membership and registration graphics", async () => {
  render(<LibraryDashboard />)
  await screen.findByRole("region", { name: "Collection totals" })

  expect(screen.getByRole("heading", { name: "Collection overview" })).toBeInTheDocument()
  expect(screen.getByText("37")).toBeInTheDocument()

  for (const label of ["E-books", "Video", "Audio", "Journals", "Archives & other"]) {
    expect(screen.getAllByText(label).length).toBeGreaterThan(0)
  }

  for (const title of ["Read e-books", "Watch videos", "Listen to audio"]) {
    expect(screen.getByText(new RegExp(title))).toBeInTheDocument()
  }
  expect(screen.getByRole("link", { name: /Read e-books/ })).toHaveAttribute(
    "href",
    "/catalogue?format=books"
  )
  expect(screen.getByRole("link", { name: /Watch videos/ })).toHaveAttribute(
    "href",
    "/catalogue?format=video"
  )
  expect(screen.getByRole("link", { name: /Listen to audio/ })).toHaveAttribute(
    "href",
    "/catalogue?format=audio"
  )

  expect(screen.getByRole("img", { name: /Membership mix/ })).toBeInTheDocument()
  expect(screen.getByRole("img", { name: /Registered books per month/ })).toBeInTheDocument()
  expect(screen.getByText("14")).toBeInTheDocument()

  // There are no loan tables yet, so the dashboard says so instead of showing made-up activity.
  expect(screen.getByText("No loans recorded yet")).toBeInTheDocument()

  const table = screen.getByRole("table")
  expect(within(table).getByRole("columnheader", { name: "Format" })).toBeInTheDocument()
  expect(within(table).getByRole("columnheader", { name: "Resources" })).toBeInTheDocument()
  expect(within(table).getByRole("columnheader", { name: "Explore" })).toBeInTheDocument()
  expect(within(table).getByRole("link", { name: /Browse e-books/ })).toHaveAttribute(
    "href",
    "/catalogue?format=books"
  )
  expect(within(table).getByText("Archives & other")).toBeInTheDocument()
})

test("shows the live-data footer and the configured member statuses", async () => {
  render(<LibraryDashboard />)
  await screen.findByRole("region", { name: "Collection totals" })

  expect(screen.getByText(/ILMDAS \//)).toBeInTheDocument()
  expect(screen.getByText(/Live data · Updated/)).toBeInTheDocument()
  expect(screen.getByRole("img", { name: /7 active/ })).toBeInTheDocument()

  for (const status of ["Active", "Suspended", "Inactive"]) {
    expect(screen.getAllByText(status).length).toBeGreaterThan(0)
  }
})

test("offers a retry when live data cannot be loaded", async () => {
  mockFetchDashboard.mockRejectedValueOnce(
    new ApiRequestError("The dashboard is unavailable.", 503)
  )

  render(<LibraryDashboard />)

  const alert = await screen.findByRole("alert")
  expect(alert).toHaveTextContent("The dashboard is unavailable.")

  mockFetchDashboard.mockResolvedValueOnce(dashboardData)
  fireEvent.click(screen.getByRole("button", { name: "Try again" }))

  expect(await screen.findByRole("region", { name: "Collection totals" })).toBeInTheDocument()
})
