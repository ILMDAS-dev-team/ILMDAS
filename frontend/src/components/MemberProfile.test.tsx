import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemberProfile } from "./MemberProfile"
import { ApiRequestError } from "@/lib/apiErrors"
import type { MyProfile } from "@/lib/profile"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/profile", () => ({
  ...jest.requireActual("@/lib/profile"),
  fetchMyProfile: jest.fn(),
}))

import { useAuth } from "@/context/AuthContext"
import { fetchMyProfile } from "@/lib/profile"

const user = {
  id: 5,
  username: "chaltu",
  email: "chaltu@example.org",
  first_name: "Chaltu",
  last_name: "Bekele",
  roles: [{ code: "member", name: "Member" }],
}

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

const memberProfile: MyProfile = {
  account: {
    username: "chaltu",
    first_name: "Chaltu",
    last_name: "Bekele",
    email: "chaltu@example.org",
  },
  isMember: true,
  member: {
    member_number: "MBR-2026-000001",
    digital_id: "DIG-abc123",
    first_name: "Chaltu",
    last_name: "Bekele",
    email: "chaltu@example.org",
    phone: "+251911223344",
    category: "standard",
    category_name: "Standard",
    status: "active",
    created_at: "2026-11-30T09:00:00Z",
  },
  subscription: { id: 3, plan, starts_at: "2026-11-30T09:00:00Z", ends_at: "2027-11-30T09:00:00Z" },
  loans: { active: [], history: [] },
}

function signedIn() {
  ;(useAuth as jest.Mock).mockReturnValue({ user, loading: false })
}

beforeEach(() => {
  jest.clearAllMocks()
})

test("an anonymous visitor is asked to sign in", () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: null, loading: false })
  render(<MemberProfile />)

  expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
    "href",
    "/login?next=/account"
  )
  expect(fetchMyProfile).not.toHaveBeenCalled()
})

test("shows a loading state while the profile loads", () => {
  signedIn()
  ;(fetchMyProfile as jest.Mock).mockReturnValue(new Promise(() => {}))
  render(<MemberProfile />)
  expect(screen.getByText("Loading your profile…")).toBeInTheDocument()
})

test("a member sees their own profile and an empty loan history", async () => {
  signedIn()
  ;(fetchMyProfile as jest.Mock).mockResolvedValue(memberProfile)
  render(<MemberProfile />)

  expect(await screen.findByText("MBR-2026-000001")).toBeInTheDocument()
  expect(screen.getByText("DIG-abc123")).toBeInTheDocument()
  expect(screen.getByText("Chaltu Bekele")).toBeInTheDocument()
  expect(screen.getByText("+251911223344")).toBeInTheDocument()
  expect(screen.getByText(/Standard, until/)).toBeInTheDocument()
  expect(screen.getByText("You have no items on loan.")).toBeInTheDocument()
  expect(screen.getByText("You have no past loans yet.")).toBeInTheDocument()
  // Read-only: there is nothing to edit on this page.
  expect(screen.queryByRole("textbox")).toBeNull()
  expect(fetchMyProfile).toHaveBeenCalledWith()
})

test("loans are listed when the member has them", async () => {
  signedIn()
  ;(fetchMyProfile as jest.Mock).mockResolvedValue({
    ...memberProfile,
    loans: {
      active: [
        {
          id: 1,
          title: "Seenaa Oromoo",
          borrowed_at: "2026-11-01T09:00:00Z",
          due_at: "2026-11-15T09:00:00Z",
          returned_at: null,
        },
      ],
      history: [
        {
          id: 2,
          title: "Afaan Oromoo Grammar",
          borrowed_at: "2026-10-01T09:00:00Z",
          due_at: "2026-10-15T09:00:00Z",
          returned_at: "2026-10-10T09:00:00Z",
        },
      ],
    },
  })
  render(<MemberProfile />)

  expect(await screen.findByRole("table", { name: "Current loans" })).toHaveTextContent(
    "Seenaa Oromoo"
  )
  expect(screen.getByRole("table", { name: "Loan history" })).toHaveTextContent(
    "Afaan Oromoo Grammar"
  )
})

test("a signed-in guest without a membership is pointed to the plans", async () => {
  signedIn()
  ;(fetchMyProfile as jest.Mock).mockResolvedValue({
    ...memberProfile,
    isMember: false,
    member: null,
    subscription: null,
  })
  render(<MemberProfile />)

  expect(await screen.findByRole("link", { name: "Choose a membership plan" })).toHaveAttribute(
    "href",
    "/membership"
  )
})

test("an error can be retried", async () => {
  signedIn()
  ;(fetchMyProfile as jest.Mock)
    .mockRejectedValueOnce(new ApiRequestError("Could not load your profile.", 500))
    .mockResolvedValueOnce(memberProfile)
  render(<MemberProfile />)

  expect(await screen.findByRole("alert")).toHaveTextContent("Could not load your profile.")
  fireEvent.click(screen.getByRole("button", { name: "Try again" }))
  await waitFor(() => expect(screen.getByText("MBR-2026-000001")).toBeInTheDocument())
})
