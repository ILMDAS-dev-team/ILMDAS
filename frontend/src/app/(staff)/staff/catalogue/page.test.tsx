import { render, screen } from "@testing-library/react"
import CatalogueStaffPage from "./page"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn(), useOptionalAuth: () => null }))
jest.mock("@/lib/catalogue", () => ({
  ...jest.requireActual("@/lib/catalogue"),
  fetchResources: jest.fn(),
  fetchCatalogueMetadata: jest.fn(),
}))

import { useAuth } from "@/context/AuthContext"
import { DEFAULT_METADATA } from "@/lib/catalogue"
import { fetchCatalogueMetadata, fetchResources } from "@/lib/catalogue"

function user(code: string) {
  return { id: 1, username: code, email: "", roles: [{ code, name: code }] }
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchResources as jest.Mock).mockResolvedValue([])
  ;(fetchCatalogueMetadata as jest.Mock).mockResolvedValue(DEFAULT_METADATA)
})

test("an unauthorized member sees access denied and no resources are loaded", () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("member"), loading: false })
  render(<CatalogueStaffPage />)

  expect(screen.getByText("Access Denied")).toBeInTheDocument()
  expect(fetchResources).not.toHaveBeenCalled()
})

test("a librarian sees the catalogue workspace", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("librarian"), loading: false })
  render(<CatalogueStaffPage />)

  expect(
    await screen.findByRole("heading", { name: "New catalogue resource", level: 1 })
  ).toBeInTheDocument()
  expect(screen.getByRole("heading", { name: "Catalogue resources", level: 2 })).toBeInTheDocument()
  expect(fetchResources).toHaveBeenCalled()
})
