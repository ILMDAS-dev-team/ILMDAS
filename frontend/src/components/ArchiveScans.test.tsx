import { fireEvent, render, screen } from "@testing-library/react"
import { ArchiveScans } from "@/components/ArchiveScans"
import { watermarkText } from "@/components/ScanViewer"
import { LanguageProvider } from "@/context/LanguageContext"
import type { CatalogueItemDetail, ItemMedia } from "@/lib/publicCatalogue"

let user: { username: string; first_name?: string; last_name?: string } | null = null
jest.mock("@/context/AuthContext", () => ({
  useOptionalAuth: () => ({ user }),
}))

beforeEach(() => {
  document.cookie = "ilmdas_lang=; path=/; max-age=0"
  user = null
})

function scan(overrides: Partial<ItemMedia> = {}): ItemMedia {
  return {
    id: 71,
    kind: "image",
    label: "",
    mime: "image/png",
    size: 1000,
    duration_seconds: null,
    pages: null,
    rights_statement: "",
    attribution: "",
    source_url: "",
    watermark_required: false,
    transcript: "",
    can_open: true,
    ...overrides,
  }
}

const item = {
  id: 27,
  title: "Letter from Finfinne",
  language: "om",
} as CatalogueItemDetail

function renderScans(scans: ItemMedia[]) {
  render(
    <LanguageProvider>
      <ArchiveScans item={item} scans={scans} />
    </LanguageProvider>
  )
}

test("pages through the scans, zooms, and shows each page's approved text", () => {
  renderScans([scan({ id: 71, transcript: "Page one text" }), scan({ id: 72, label: "Reverse" })])

  const image = screen.getByRole("img")
  expect(image).toHaveAttribute("src", expect.stringContaining("/catalogue/items/27/media/71/"))
  expect(screen.getByText("Page 1 of 2")).toBeInTheDocument()
  expect(screen.getByText("Page one text")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled()

  fireEvent.click(screen.getByRole("button", { name: "Zoom in" }))
  expect(screen.getByRole("button", { name: "Reset zoom" })).toHaveTextContent("125%")

  fireEvent.click(screen.getByRole("button", { name: "Next page" }))
  expect(screen.getByText("Page 2 of 2")).toBeInTheDocument()
  expect(screen.getByRole("img", { name: "Reverse" })).toHaveAttribute(
    "src",
    expect.stringContaining("/media/72/")
  )
  // Turning the page resets the zoom, and this page has no approved text.
  expect(screen.getByRole("button", { name: "Reset zoom" })).toHaveTextContent("100%")
  expect(screen.getByText(/No transcription has been approved/)).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled()
})

test("draws the watermark only on flagged files, naming the reader", () => {
  user = { username: "abebe", first_name: "Abebe", last_name: "Kebede" }
  renderScans([scan({ watermark_required: true })])
  const mark = screen.getByTestId("watermark")
  expect(mark).toHaveTextContent(/IQQO · Abebe Kebede · \d{4}-\d{2}-\d{2}/)
})

test("no watermark when the file is not flagged", () => {
  renderScans([scan()])
  expect(screen.queryByTestId("watermark")).not.toBeInTheDocument()
})

test("the watermark names a guest when nobody is signed in", () => {
  expect(watermarkText(null, "Guest", new Date("2026-12-09T10:00:00Z"))).toBe(
    "IQQO · Guest · 2026-12-09"
  )
  expect(watermarkText({ id: 1, username: "lib", email: "", roles: [] }, "Guest")).toMatch(
    /^IQQO · lib · /
  )
})
