import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { MembershipPlans } from "@/components/MembershipPlans"
import { ApiRequestError } from "@/lib/apiErrors"
import type { MembershipRequest, MyMembership, Plan } from "@/lib/membership"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/membership", () => ({
  ...jest.requireActual("@/lib/membership"),
  fetchPlans: jest.fn(),
  fetchMyMembership: jest.fn(),
  requestPlan: jest.fn(),
  uploadDocument: jest.fn(),
}))
jest.mock("@/lib/payments", () => ({ startPayment: jest.fn() }))

import { useAuth } from "@/context/AuthContext"
import { fetchMyMembership, fetchPlans, requestPlan, uploadDocument } from "@/lib/membership"
import { startPayment } from "@/lib/payments"

const standard: Plan = {
  id: 1,
  name: "Standard",
  slug: "standard",
  category: "general",
  category_name: "General",
  description: "For most readers.",
  price: "250.00",
  currency: "ETB",
  price_display: "ETB 250.00",
  duration_months: 12,
  loan_limit: 3,
  restricted_archive_access: false,
  benefits: "",
  requires_documents: false,
  covered_subjects: ["history"],
  covered_subject_labels: ["History"],
  is_free: false,
}
const researcher: Plan = {
  ...standard,
  id: 2,
  name: "Researcher",
  slug: "researcher",
  category: "researcher",
  category_name: "Researcher",
  price_display: "ETB 1,250.00",
  duration_months: 6,
  restricted_archive_access: true,
  requires_documents: true,
}

const guest = { id: 5, username: "chaltu", email: "", roles: [{ code: "guest", name: "Guest" }] }
const noMembership: MyMembership = {
  isMember: false,
  subscription: null,
  member: null,
  requests: [],
  upcoming_subscription: null,
  renewal: { can_renew: true, opens_at: null, last_plan: null, last_ended_at: null },
}

function openRequest(plan: Plan): MembershipRequest {
  return {
    id: 9,
    plan,
    status: "awaiting_payment",
    amount: plan.price,
    currency: plan.currency,
    payment_method: "",
    payment_reference: "",
    paid_at: null,
    rejection_reason: "",
    decided_at: null,
    documents: [],
    created_at: "2026-11-28T10:00:00Z",
  }
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchPlans as jest.Mock).mockResolvedValue([standard, researcher])
})

test("visitors see the plans and are asked to sign in", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: null, loading: false })
  render(<MembershipPlans />)

  expect(await screen.findByText("ETB 250.00")).toBeInTheDocument()
  expect(screen.getByText("ETB 1,250.00")).toBeInTheDocument()
  expect(screen.getByText(/for 1 year/)).toBeInTheDocument()
  expect(screen.getByText(/for 6 months/)).toBeInTheDocument()
  expect(screen.getAllByRole("link", { name: "Sign in to request" })[0]).toHaveAttribute(
    "href",
    "/login?next=/plans"
  )
  expect(fetchMyMembership).not.toHaveBeenCalled()
})

test("a guest requests a plan and then sees the request status", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValueOnce(noMembership).mockResolvedValueOnce({
    ...noMembership,
    requests: [openRequest(standard)],
    renewal: { ...noMembership.renewal, can_renew: false },
  })
  ;(requestPlan as jest.Mock).mockResolvedValue(openRequest(standard))
  render(<MembershipPlans />)

  expect(await screen.findByText(/don't have a membership yet/)).toBeInTheDocument()
  fireEvent.click(screen.getAllByRole("button", { name: "Request this plan" })[0])

  expect(await screen.findByText("Awaiting payment")).toBeInTheDocument()
  expect(requestPlan).toHaveBeenCalledWith("standard")
  // One open request at a time: the request buttons are now disabled.
  screen
    .getAllByRole("button", { name: "Request this plan" })
    .forEach((button) => expect(button).toBeDisabled())
})

test("a plan that needs documents offers an upload", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    ...noMembership,
    requests: [openRequest(researcher)],
  })
  ;(uploadDocument as jest.Mock).mockResolvedValue({ id: 1, original_name: "id.pdf" })
  render(<MembershipPlans />)

  const input = await screen.findByLabelText(/Upload a document/)
  const file = new File(["%PDF-1.4"], "id.pdf", { type: "application/pdf" })
  fireEvent.change(input, { target: { files: [file] } })

  await waitFor(() => expect(uploadDocument).toHaveBeenCalledWith(9, file))
  expect(fetchMyMembership).toHaveBeenCalledTimes(2)
})

test("a current member sees their membership", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    isMember: true,
    subscription: { id: 1, plan: standard, starts_at: "2026-01-01", ends_at: "2027-01-01" },
    requests: [],
    renewal: { ...noMembership.renewal, can_renew: false, opens_at: "2026-12-02" },
  })
  render(<MembershipPlans />)

  expect(await screen.findByText(/You are a member on the/)).toBeInTheDocument()
})

test("a rejected request shows the reason", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    ...noMembership,
    requests: [
      { ...openRequest(standard), status: "rejected", rejection_reason: "The ID has expired." },
    ],
  })
  render(<MembershipPlans />)

  expect(await screen.findByText(/The ID has expired\./)).toBeInTheDocument()
})

test("shows the backend's conflict message", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue(noMembership)
  ;(requestPlan as jest.Mock).mockRejectedValue(
    new ApiRequestError("You already have a membership request in progress.", 409)
  )
  render(<MembershipPlans />)

  fireEvent.click((await screen.findAllByRole("button", { name: "Request this plan" }))[0])
  expect(await screen.findByRole("alert")).toHaveTextContent("already have a membership request")
})

test("a suspended member is told so and cannot request another plan", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    isMember: false,
    subscription: { id: 1, plan: standard, starts_at: "2026-01-01", ends_at: "2027-01-01" },
    member: {
      member_number: "MBR-2026-000001",
      digital_id: "DIG-1",
      status: "suspended",
      status_name: "Suspended",
      is_active_member: false,
    },
    requests: [],
    renewal: { ...noMembership.renewal, can_renew: false },
  })
  render(<MembershipPlans />)

  expect(
    await screen.findByText(/is suspended, so member services are not available/)
  ).toBeInTheDocument()
  expect(screen.queryByText(/You are a member on the/)).toBeNull()
  for (const button of screen.queryAllByRole("button", { name: /request/i })) {
    expect(button).toBeDisabled()
  }
})

const free: Plan = {
  ...standard,
  id: 3,
  name: "Free reader",
  slug: "free-reader",
  price: "0.00",
  price_display: "ETB 0.00",
  duration_months: 1,
  covered_subjects: [],
  covered_subject_labels: [],
  is_free: true,
}

test("after expiry the member can renew their plan, and free plans come next", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchPlans as jest.Mock).mockResolvedValue([researcher, free, standard])
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    renewal: {
      can_renew: true,
      opens_at: null,
      last_plan: standard,
      last_ended_at: "2026-11-30T00:00:00Z",
    },
  })
  ;(requestPlan as jest.Mock).mockResolvedValue(openRequest(standard))
  render(<MembershipPlans />)

  expect(await screen.findByText(/Free books stay open to you/)).toBeInTheDocument()
  const cards = within(screen.getByRole("list", { name: "Membership plans" }))
    .getAllByRole("heading", { level: 3 })
    .map((heading) => heading.textContent)
  expect(cards).toEqual(["Standard", "Free reader", "Researcher"])
  expect(screen.getByRole("button", { name: "Start free plan" })).toBeEnabled()
  expect(screen.getAllByText("Members-only books in: History", { exact: false })).toHaveLength(2)

  fireEvent.click(screen.getByRole("button", { name: "Renew Standard" }))
  await waitFor(() => expect(requestPlan).toHaveBeenCalledWith("standard"))
})

test("a free plan is labelled free", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: null, loading: false })
  ;(fetchPlans as jest.Mock).mockResolvedValue([free])
  render(<MembershipPlans />)
  expect(await screen.findByText("Free")).toBeInTheDocument()
})

test("a current member is told when renewal opens", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    isMember: true,
    subscription: { id: 1, plan: standard, starts_at: "2026-01-01", ends_at: "2027-01-01" },
    renewal: { ...noMembership.renewal, can_renew: false, opens_at: "2026-12-02T00:00:00Z" },
  })
  render(<MembershipPlans />)

  expect(await screen.findByText(/You can renew from/)).toBeInTheDocument()
  for (const button of screen.getAllByRole("button", { name: /request this plan/i })) {
    expect(button).toBeDisabled()
  }
})

test("in the renewal window a member can renew, starting when the period ends", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    isMember: true,
    subscription: { id: 1, plan: standard, starts_at: "2026-01-01", ends_at: "2027-01-01" },
    renewal: { ...noMembership.renewal, can_renew: true, opens_at: "2026-12-02T00:00:00Z" },
  })
  render(<MembershipPlans />)

  expect(await screen.findByText(/You can renew now/)).toBeInTheDocument()
  expect(screen.getAllByRole("button", { name: /request this plan/i })[0]).toBeEnabled()
})

test("a member who has renewed sees when the next period starts", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  const subscription = { id: 1, plan: standard, starts_at: "2026-01-01", ends_at: "2027-01-01" }
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    isMember: true,
    subscription,
    upcoming_subscription: { ...subscription, id: 2, starts_at: "2027-01-01" },
    renewal: { ...noMembership.renewal, can_renew: false },
  })
  render(<MembershipPlans />)

  expect(await screen.findByText(/You have renewed/)).toBeInTheDocument()
})

test("a former member sees why their last request was rejected", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    requests: [{ ...openRequest(standard), status: "rejected", rejection_reason: "Expired ID." }],
    renewal: {
      can_renew: true,
      opens_at: null,
      last_plan: standard,
      last_ended_at: "2026-11-30T00:00:00Z",
    },
  })
  render(<MembershipPlans />)

  expect(
    await screen.findByText(/Your last request was not approved: Expired ID\./)
  ).toBeInTheDocument()
  expect(screen.getByText(/Free books stay open to you/)).toBeInTheDocument()
})

test("a free plan that needs documents is not promised to start at once", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue(noMembership)
  ;(fetchPlans as jest.Mock).mockResolvedValue([{ ...free, requires_documents: true }])
  render(<MembershipPlans />)

  expect(await screen.findByRole("button", { name: "Request free plan" })).toBeInTheDocument()
  expect(screen.queryByRole("button", { name: "Start free plan" })).toBeNull()
})

// ---- Online payment (ILMDAS-63) ----

function awaitingPayment() {
  ;(useAuth as jest.Mock).mockReturnValue({ user: guest, loading: false })
  ;(fetchMyMembership as jest.Mock).mockResolvedValue({
    ...noMembership,
    requests: [openRequest(standard)],
    renewal: { ...noMembership.renewal, can_renew: false },
  })
}

test("a member sees the server's amount before leaving for Chapa", async () => {
  awaitingPayment()
  ;(startPayment as jest.Mock).mockResolvedValue({
    local_reference: "PAY-0123456789abcdef",
    purpose: "membership_request",
    purpose_id: 9,
    amount: "250.00",
    currency: "ETB",
    status: "pending",
    provider: "chapa",
    provider_label: "Chapa",
    checkout_url: "https://checkout.chapa.co/checkout/payment/abc",
    created_at: "2026-11-28T10:00:00Z",
  })
  render(<MembershipPlans />)

  fireEvent.click(await screen.findByRole("button", { name: "Pay online" }))

  const link = await screen.findByRole("link", { name: "Continue to Chapa" })
  expect(link).toHaveAttribute("href", "https://checkout.chapa.co/checkout/payment/abc")
  const note = screen.getByText(/never asks for your card details/)
  expect(within(note).getByText("ETB 250.00")).toBeInTheDocument()
  expect(startPayment).toHaveBeenCalledWith("membership_request", 9)
  // Card details are entered on the provider's page only.
  expect(screen.queryByLabelText(/card/i)).toBeNull()
  expect(document.querySelector('input[autocomplete^="cc-"]')).toBeNull()
})

test("when online payment is off the member is told to pay at the library", async () => {
  awaitingPayment()
  ;(startPayment as jest.Mock).mockRejectedValue(
    new ApiRequestError(
      "Online payment is not enabled for this service yet. Please pay at the library.",
      503
    )
  )
  render(<MembershipPlans />)

  fireEvent.click(await screen.findByRole("button", { name: "Pay online" }))

  expect(await screen.findByRole("alert")).toHaveTextContent("Please pay at the library.")
  expect(screen.queryByRole("link", { name: /Continue to/ })).toBeNull()
  expect(screen.getByText(/Pay at the library desk/)).toBeInTheDocument()
})
