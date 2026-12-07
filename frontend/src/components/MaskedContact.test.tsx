import { render, screen } from "@testing-library/react"
import { MaskedContact } from "./MaskedContact"

describe("MaskedContact", () => {
  test("shows a full value as-is, with no badge", () => {
    render(<MaskedContact value="chaltu@example.org" />)
    expect(screen.getByText("chaltu@example.org")).toBeInTheDocument()
    expect(screen.queryByText(/masked/)).toBeNull()
  })

  test("labels a masked value so it is not mistaken for the real one", () => {
    render(<MaskedContact value="ch****@example.org" />)
    expect(screen.getByText(/ch\*\*\*\*@example\.org/)).toBeInTheDocument()
    expect(screen.getByText(/masked/)).toBeInTheDocument()
  })

  test("labels a missing value so it is not mistaken for a masked one", () => {
    render(<MaskedContact value={null} />)
    expect(screen.getByText("Not provided")).toBeInTheDocument()
    expect(screen.queryByText(/masked/)).toBeNull()
  })
})
