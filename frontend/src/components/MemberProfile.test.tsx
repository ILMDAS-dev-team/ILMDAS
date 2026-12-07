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
  category: "standard",
  category_name: "Standard",
  covered_subjects: [],
  covered_subject_labels: [],
  is_free: false,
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
    status_name: "Active",
    is_active_member: true,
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

test("a past loan without a return date is not shown as returned", async () => {
  signedIn()
  ;(fetchMyProfile as jest.Mock).mockResolvedValue({
    ...memberProfile,
    loans: {
      active: [],
      history: [
        {
          id: 3,
          title: "Lost Book",
          borrowed_at: "2026-09-01T09:00:00Z",
          due_at: "2026-09-15T09:00:00Z",
          returned_at: null,
        },
      ],
    },
  })
  render(<MemberProfile />)

  const history = await screen.findByRole("table", { name: "Loan history" })
  expect(history).toHaveTextContent("Not returned")
  expect(history).not.toHaveTextContent(new Date("2026-09-15T09:00:00Z").toLocaleDateString())
})

test("a member whose subscription expired keeps their record and is asked to renew", async () => {
  signedIn()
  ;(fetchMyProfile as jest.Mock).mockResolvedValue({
    ...memberProfile,
    isMember: false,
    subscription: null,
  })
  render(<MemberProfile />)

  expect(await screen.findByText("MBR-2026-000001")).toBeInTheDocument()
  expect(screen.getByText(/Expired\./)).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Renew or choose a free plan" })).toHaveAttribute(
    "href",
    "/membership"
  )
  expect(screen.queryByText("You are not a member yet.", { exact: false })).toBeNull()
})

test("an ended session asks the user to sign in again instead of retrying", async () => {
  signedIn()
  ;(fetchMyProfile as jest.Mock).mockRejectedValue(new ApiRequestError("Sign in to continue.", 401))
  render(<MemberProfile />)

  expect(await screen.findByRole("alert")).toHaveTextContent("Your session has ended.")
  expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
    "href",
    "/login?next=/account"
  )
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull()
})

test("switching accounts never shows the previous account's profile", async () => {
  let resolveFirst: (value: MyProfile) => void = () => {}
  const first = new Promise<MyProfile>((resolve) => {
    resolveFirst = resolve
  })
  const otherProfile: MyProfile = {
    ...memberProfile,
    account: { ...memberProfile.account, username: "abebe", first_name: "Abebe" },
    member: { ...memberProfile.member!, member_number: "MBR-2026-000002" },
  }
  ;(fetchMyProfile as jest.Mock).mockReturnValueOnce(first).mockResolvedValueOnce(otherProfile)

  ;(useAuth as jest.Mock).mockReturnValue({ user, loading: false })
  const { rerender } = render(<MemberProfile />)
  ;(useAuth as jest.Mock).mockReturnValue({
    user: { ...user, id: 6, username: "abebe" },
    loading: false,
  })
  rerender(<MemberProfile />)

  expect(await screen.findByText("MBR-2026-000002")).toBeInTheDocument()
  // The first account's response arrives late and is dropped.
  resolveFirst(memberProfile)
  await first
  await waitFor(() => expect(screen.queryByText("MBR-2026-000001")).toBeNull())
  expect(screen.getByText("MBR-2026-000002")).toBeInTheDocument()
})

test("a suspended member within a paid period is shown their status, not 'expired'", async () => {
  signedIn()
  ;(fetchMyProfile as jest.Mock).mockResolvedValue({
    ...memberProfile,
    isMember: false,
    member: {
      ...memberProfile.member!,
      status: "suspended",
      status_name: "Suspended",
      is_active_member: false,
    },
  })
  render(<MemberProfile />)

  expect(await screen.findByText(/but your status is suspended/)).toBeInTheDocument()
  expect(screen.queryByText(/Expired\./)).toBeNull()
})
