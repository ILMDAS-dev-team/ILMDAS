import { fireEvent, render, screen, within } from "@testing-library/react"
import { MembershipPlanSelection } from "@/components/MembershipPlanSelection"
import type { Plan } from "@/lib/membership"

jest.mock("@/lib/membership", () => ({
  ...jest.requireActual("@/lib/membership"),
  fetchPlans: jest.fn(),
}))

import { fetchPlans } from "@/lib/membership"

const MOCK_PLANS: Plan[] = [
  {
    id: 1,
    name: "Silver",
    slug: "silver",
    category: "general",
    category_name: "General",
    description: "",
    price: "306.00",
    currency: "ETB",
    price_display: "ETB 306.00",
    duration_months: 12,
    loan_limit: 1,
    restricted_archive_access: false,
    benefits: "",
    requires_documents: false,
    covered_subjects: [],
    covered_subject_labels: [],
    is_free: false,
  },
  {
    id: 2,
    name: "Gold",
    slug: "gold",
    category: "general",
    category_name: "General",
    description: "",
    price: "2000.00",
    currency: "ETB",
    price_display: "ETB 2,000.00",
    duration_months: 12,
    loan_limit: 3,
    restricted_archive_access: false,
    benefits: "",
    requires_documents: false,
    covered_subjects: [],
    covered_subject_labels: [],
    is_free: false,
  },
  {
    id: 3,
    name: "Premium",
    slug: "premium",
    category: "researcher",
    category_name: "Researcher",
    description: "",
    price: "3000.00",
    currency: "ETB",
    price_display: "ETB 3,000.00",
    duration_months: 12,
    loan_limit: 5,
    restricted_archive_access: true,
    benefits: "Unlimited ebooks",
    requires_documents: false,
    covered_subjects: [],
    covered_subject_labels: [],
    is_free: false,
  },
]

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchPlans as jest.Mock).mockResolvedValue(MOCK_PLANS)
})

afterEach(() => {
  window.history.replaceState(null, "", "/")
})

test("renders the fetched plans, IQQO branding, the popular badge and the back-to-login link", async () => {
  render(<MembershipPlanSelection />)

  expect(
    screen.getByRole("heading", { level: 1, name: "Choose Your Membership Plan" })
  ).toBeInTheDocument()
  expect(
    screen.getByText(/access all member features of IQQO digital library/i)
  ).toBeInTheDocument()
  expect(screen.queryByText(/Abrehot Library/i)).toBeNull()
  // The page starts with the plan hero, with no breadcrumb above it.
  expect(screen.queryByText(/ILMDAS.*Membership/i)).toBeNull()

  expect(await screen.findByRole("heading", { name: "Silver" })).toBeInTheDocument()
  expect(screen.getByRole("heading", { name: "Gold" })).toBeInTheDocument()
  expect(screen.getByRole("heading", { name: "Premium" })).toBeInTheDocument()
  expect(screen.queryByText(/Discussion room for 3 hours/i)).toBeNull()
  // The highest ETB plan (Premium) is the most popular, not whichever is second.
  const premiumCard = screen.getByRole("heading", { name: "Premium" }).closest(".plan-card")
  expect(premiumCard).not.toBeNull()
  expect(within(premiumCard as HTMLElement).getByText("MOST POPULAR")).toBeInTheDocument()
  const goldCard = screen.getByRole("heading", { name: "Gold" }).closest(".plan-card")
  expect(within(goldCard as HTMLElement).queryByText("MOST POPULAR")).toBeNull()
  expect(screen.getByRole("link", { name: /Back to Login/i })).toHaveAttribute("href", "/login")
})

test("converts USD plan prices to ETB before choosing the most popular plan", async () => {
  const local = {
    ...MOCK_PLANS[1],
    id: 10,
    name: "Local",
    slug: "local",
    price: "1000.00",
    price_display: "ETB 1,000.00",
    currency: "ETB" as const,
  }
  const global = {
    ...MOCK_PLANS[2],
    id: 11,
    name: "Global",
    slug: "global",
    price: "10.00",
    price_display: "USD 10.00",
    currency: "USD" as const,
  }
  ;(fetchPlans as jest.Mock).mockResolvedValueOnce([local, global])

  render(<MembershipPlanSelection />)

  const globalCard = (await screen.findByRole("heading", { name: "Global" })).closest(".plan-card")
  expect(globalCard).not.toBeNull()
  expect(within(globalCard as HTMLElement).getByText("MOST POPULAR")).toBeInTheDocument()
  const localCard = screen.getByRole("heading", { name: "Local" }).closest(".plan-card")
  expect(within(localCard as HTMLElement).queryByText("MOST POPULAR")).toBeNull()
})

test("opens the payment dialog for the selected plan and allows closing it", async () => {
  render(<MembershipPlanSelection />)

  const goldHeading = await screen.findByRole("heading", { name: "Gold" })
  const goldCard = goldHeading.closest(".plan-card")
  expect(goldCard).not.toBeNull()
  fireEvent.click(within(goldCard as HTMLElement).getByRole("button", { name: "Subscribe Now" }))

  const dialog = screen.getByRole("dialog", { name: /Gold plan/i })
  expect(dialog).toBeInTheDocument()
  expect(screen.getByText(/IQQO digital library/i, { selector: "h3" })).toBeInTheDocument()
  expect(screen.getByText("Subscription payment for Gold")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Pay ETB 2,000.00" })).toBeInTheDocument()

  const telebirr = screen.getByRole("button", { name: "telebirr" })
  fireEvent.click(telebirr)
  expect(telebirr).toHaveAttribute("aria-pressed", "true")

  fireEvent.click(screen.getByRole("button", { name: "Close payment dialog" }))
  expect(screen.queryByRole("dialog")).toBeNull()
  expect(window.location.search).toBe("")
})

test("never asks for card details: card entry stays on the provider's hosted page (ILMDAS-67)", async () => {
  window.history.replaceState(null, "", "/?plan=gold")
  render(<MembershipPlanSelection />)
  const dialog = await screen.findByRole("dialog", { name: /Gold plan/i })
  const cardField = /card|cvv|cvc|expir|security code/i

  const methods = within(dialog)
    .getAllByRole("button")
    .filter((button) => button.hasAttribute("aria-pressed"))
  expect(methods.length).toBeGreaterThan(0)
  for (const method of methods) {
    fireEvent.click(method)
    for (const field of Array.from(dialog.querySelectorAll("input, select, textarea"))) {
      const label = field.id
        ? (dialog.querySelector(`label[for="${field.id}"]`)?.textContent ?? "")
        : ""
      const described = [
        field.getAttribute("name"),
        field.id,
        field.getAttribute("placeholder"),
        field.getAttribute("aria-label"),
        label,
      ].join(" ")
      expect(described).not.toMatch(cardField)
      expect(field.getAttribute("autocomplete") ?? "").not.toMatch(/^cc-/)
    }
  }
})

test("opens a plan directly from the ?plan deep link", async () => {
  window.history.replaceState(null, "", "/?plan=premium")
  render(<MembershipPlanSelection />)

  expect(await screen.findByRole("dialog", { name: /Premium plan/i })).toBeInTheDocument()
  expect(screen.getByText("Subscription payment for Premium")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Pay ETB 3,000.00" })).toBeInTheDocument()
})
