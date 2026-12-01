import { fireEvent, render, screen } from "@testing-library/react"
import { SiteHeader } from "@/components/SiteHeader"
import { LanguageProvider } from "@/context/LanguageContext"
import { useAuth } from "@/context/AuthContext"

jest.mock("next/navigation", () => ({ usePathname: jest.fn() }))
jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))

const mockUseAuth = useAuth as jest.Mock

type MockAuth = { user: unknown; loading: boolean; isStaff: () => boolean }
let mockAuth: MockAuth = { user: null, loading: false, isStaff: () => false }
jest.mock("@/context/AuthContext", () => ({ useAuth: () => mockAuth }))

beforeEach(() => {
  mockAuth = { user: null, loading: false, isStaff: () => false }
  // The language test switches to Afaan Oromo and stores it in a cookie; start in English.
  document.cookie = "ilmdas_lang=; path=/; max-age=0"
})

const member = {
  id: 7,
  username: "abebe",
  email: "abebe@example.org",
  first_name: "Abebe",
  last_name: "Kebede",
  roles: [{ code: "member", name: "Member" }],
}

const links = [
  { href: "/", label: "Home", translationKey: "nav.home" },
  { href: "/opac", label: "E-Book", translationKey: "nav.ebooks" },
  { href: "/catalogue", label: "Catalogue", translationKey: "nav.catalogue" },
  { href: "/archive", label: "Archive", translationKey: "nav.archive" },
  { href: "/membership", label: "Membership", translationKey: "nav.membership" },
  { href: "/about", label: "About", translationKey: "nav.about" },
]

type AuthState = {
  user: {
    id: number
    username: string
    email: string
    roles: { code: string; name: string }[]
  } | null
  loading: boolean
  hasRole: () => boolean
  isSystemAdministrator: () => boolean
  isStaff: () => boolean
  refetch: () => Promise<void>
}

const signedOut: AuthState = {
  user: null,
  loading: false,
  hasRole: () => false,
  isSystemAdministrator: () => false,
  isStaff: () => false,
  refetch: async () => undefined,
}

const signedIn: AuthState = {
  ...signedOut,
  user: {
    id: 1,
    username: "chaltu",
    email: "chaltu@example.org",
    roles: [{ code: "member", name: "Member" }],
  },
}

function renderHeader(pathname: string, auth = signedOut) {
  const { usePathname } = jest.requireMock("next/navigation") as {
    usePathname: jest.Mock
  }
  usePathname.mockReturnValue(pathname)
  mockUseAuth.mockReturnValue(auth)
  return render(
    <LanguageProvider>
      <SiteHeader links={links} />
    </LanguageProvider>
  )
}

beforeEach(() => {
  mockUseAuth.mockReturnValue(signedOut)
})

test("shows Sign in when signed out", () => {
  renderHeader("/")

  expect(screen.queryByRole("link", { name: "My account" })).not.toBeInTheDocument()
  expect(screen.queryByRole("link", { name: "Sign out" })).not.toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login")
  expect(screen.getByText("IQQO Digital Library")).toBeInTheDocument()
})

test("shows My account and sign out only after login", () => {
  renderHeader("/", signedIn)

  expect(screen.getByRole("link", { name: "My account" })).toHaveAttribute("href", "/profile")
  expect(screen.getByRole("link", { name: "Sign out" })).toHaveAttribute("href", "/logout")
  expect(screen.queryByRole("link", { name: "Sign in" })).not.toBeInTheDocument()
})

test("shows public navigation and highlights the active page", () => {
  renderHeader("/opac")

  for (const label of ["Home", "E-Book", "Catalogue", "Archive", "Membership", "About"]) {
    expect(screen.getByRole("link", { name: label })).toBeInTheDocument()
  }
  expect(screen.getByRole("link", { name: "E-Book" })).toHaveAttribute("aria-current", "page")
  expect(screen.getByRole("link", { name: "Catalogue" })).toHaveAttribute("href", "/catalogue")
  expect(screen.queryByRole("link", { name: "Administration" })).not.toBeInTheDocument()
  expect(screen.getByText("IQQO Digital Library")).toBeInTheDocument()
  expect(screen.getByText("Oromia Institution of Studies and Research")).toBeInTheDocument()
  expect(screen.getByRole("img", { name: "IQQO Digital Library logo" })).toBeInTheDocument()
})

test("highlights the catalogue link on the catalogue page", () => {
  renderHeader("/catalogue")

  expect(screen.getByRole("link", { name: "Catalogue" })).toHaveAttribute("aria-current", "page")
  expect(screen.getByRole("link", { name: "E-Book" })).not.toHaveAttribute("aria-current")
})

test("language selection and mobile menu are keyboard accessible", () => {
  renderHeader("/")

  const language = screen.getByLabelText("Language")
  expect(language).toHaveValue("en")
  fireEvent.change(language, { target: { value: "om" } })
  expect(language).toHaveValue("om")
  expect(screen.getByRole("link", { name: "Kitaboo Elektroonikaa" })).toBeInTheDocument()

  const toggle = screen.getByRole("button", { name: "Menu" })
  expect(toggle).toHaveAttribute("aria-expanded", "false")
  fireEvent.click(toggle)
  expect(toggle).toHaveAttribute("aria-expanded", "true")
  expect(screen.getByRole("navigation", { name: "Public" })).toHaveClass("site-nav--open")
})

test("shows the sign-in button when nobody is signed in", () => {
  renderHeader("/")

  expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login")
  expect(screen.queryByRole("button", { name: /Account menu/ })).toBeNull()
})

test("shows no sign-in button while the session is loading", () => {
  mockAuth = { user: null, loading: true, isStaff: () => false }
  renderHeader("/")

  expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull()
})

test("shows the signed-in user with an account menu instead of sign in", () => {
  mockAuth = { user: member, loading: false, isStaff: () => false }
  renderHeader("/")

  expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull()
  const toggle = screen.getByRole("button", { name: "Account menu: Abebe Kebede" })
  expect(toggle).toHaveTextContent("AK")
  expect(toggle).toHaveAttribute("aria-expanded", "false")

  fireEvent.click(toggle)
  expect(toggle).toHaveAttribute("aria-expanded", "true")
  expect(screen.getByText("abebe@example.org")).toBeInTheDocument()
  expect(screen.getByRole("menuitem", { name: "My profile" })).toHaveAttribute(
    "href",
    "/membership"
  )
  expect(screen.getByRole("menuitem", { name: "Sign out" })).toHaveAttribute("href", "/logout")
  expect(screen.queryByRole("menuitem", { name: "Staff portal" })).toBeNull()

  fireEvent.keyDown(document, { key: "Escape" })
  expect(toggle).toHaveAttribute("aria-expanded", "false")
})

test("offers the staff portal to staff users", () => {
  mockAuth = {
    user: { ...member, roles: [{ code: "librarian", name: "Librarian" }] },
    loading: false,
    isStaff: () => true,
  }
  renderHeader("/")

  fireEvent.click(screen.getByRole("button", { name: /Account menu/ }))
  expect(screen.getByRole("menuitem", { name: "Staff portal" })).toHaveAttribute("href", "/staff")
})

test("falls back to the username when the user has no name", () => {
  mockAuth = {
    user: { ...member, first_name: "", last_name: "" },
    loading: false,
    isStaff: () => false,
  }
  renderHeader("/")

  const toggle = screen.getByRole("button", { name: "Account menu: abebe" })
  expect(toggle).toHaveTextContent("A")
})
