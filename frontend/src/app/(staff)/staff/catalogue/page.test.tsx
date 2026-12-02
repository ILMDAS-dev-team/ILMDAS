import { render, screen } from "@testing-library/react"
import CatalogueStaffPage from "./page"

jest.mock("@/context/AuthContext", () => ({ useAuth: jest.fn() }))
jest.mock("@/lib/catalogue", () => ({
  ...jest.requireActual("@/lib/catalogue"),
  fetchResources: jest.fn(),
}))

import { useAuth } from "@/context/AuthContext"
import { fetchResources } from "@/lib/catalogue"

function user(code: string) {
  return { id: 1, username: code, email: "", roles: [{ code, name: code }] }
}

test("an unauthorized member sees access denied and no resources are loaded", () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("member"), loading: false })
  render(<CatalogueStaffPage />)

  expect(screen.getByText("Access Denied")).toBeInTheDocument()
  expect(fetchResources).not.toHaveBeenCalled()
})

test("a librarian sees the catalogue workspace", async () => {
  ;(useAuth as jest.Mock).mockReturnValue({ user: user("librarian"), loading: false })
  ;(fetchResources as jest.Mock).mockResolvedValue([])
  render(<CatalogueStaffPage />)

  expect(await screen.findByRole("heading", { name: "Catalogue", level: 1 })).toBeInTheDocument()
  expect(screen.getByRole("heading", { name: "Catalogue resources", level: 2 })).toBeInTheDocument()
  expect(fetchResources).toHaveBeenCalled()
})
