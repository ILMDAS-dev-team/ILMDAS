import { render, screen } from "@testing-library/react"
import { ProfileScreen } from "@/components/ProfileScreen"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/passwordReset", () => ({
  ...jest.requireActual("@/lib/passwordReset"),
  changePassword: jest.fn(),
}))

import { useAuth } from "@/context/AuthContext"

const mockUseAuth = useAuth as jest.Mock

function authState(overrides: Record<string, unknown> = {}) {
  return {
    user: null,
    loading: false,
    hasRole: () => false,
    isSystemAdministrator: () => false,
    isStaff: () => false,
    refetch: async () => undefined,
    ...overrides,
  }
}

beforeEach(() => mockUseAuth.mockReset())

test("asks a signed-out visitor to sign in first", () => {
  mockUseAuth.mockReturnValue(authState())

  render(<ProfileScreen />)

  expect(screen.getByText("Your profile")).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
    "href",
    "/login?next=/profile"
  )
  expect(screen.queryByLabelText("Current password")).not.toBeInTheDocument()
})

test("shows the account details and the change-password form", () => {
  mockUseAuth.mockReturnValue(
    authState({
      user: {
        id: 7,
        username: "chaltu",
        email: "chaltu@example.org",
        roles: [{ code: "member", name: "Member" }],
      },
    })
  )

  render(<ProfileScreen />)

  expect(screen.getByText("chaltu")).toBeInTheDocument()
  expect(screen.getByText("chaltu@example.org")).toBeInTheDocument()
  expect(screen.getByText("Member")).toBeInTheDocument()
  expect(screen.getByLabelText("Current password")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Change password" })).toBeInTheDocument()
})

test("shows a loading state while the session is fetched", () => {
  mockUseAuth.mockReturnValue(authState({ loading: true }))

  render(<ProfileScreen />)

  expect(screen.getByRole("status")).toHaveTextContent("Loading your profile…")
})
