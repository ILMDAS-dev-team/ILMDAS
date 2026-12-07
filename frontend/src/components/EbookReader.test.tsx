import { render, screen, within } from "@testing-library/react"
import { EbookReader } from "@/components/EbookReader"
import { LanguageProvider } from "@/context/LanguageContext"

beforeEach(() => {
  document.cookie = "ilmdas_lang=; path=/; max-age=0"
})

// Sample items (lib/catalogueSample.ts), chosen for their access state.
const OPEN_EBOOK = 1
const SIGN_IN_EBOOK = 3
const EBOOK_WITHOUT_FILE = 8

function renderReader(id: number) {
  render(
    <LanguageProvider>
      <EbookReader id={id} />
    </LanguageProvider>
  )
}

test("opens a readable e-book in the page, with a way back and a new-tab link", async () => {
  renderReader(OPEN_EBOOK)

  const frame = await screen.findByTitle("Seenaa Oromoo: Jalqaba Hanga Har'aa: e-book")
  // Sample data opens the bundled PDF; the API version is covered in publicCatalogue.test.
  expect(frame).toHaveAttribute("src", "/catalogue-sample.pdf")
  expect(
    screen.getByRole("heading", { level: 1, name: "Seenaa Oromoo: Jalqaba Hanga Har'aa" })
  ).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Back to details" })).toHaveAttribute(
    "href",
    "/catalogue/1"
  )
  expect(screen.getByRole("link", { name: "Open in a new tab" })).toHaveAttribute(
    "target",
    "_blank"
  )
})

test("a reader who can't open the book sees why, and no file", async () => {
  renderReader(SIGN_IN_EBOOK)

  const panel = within(await screen.findByRole("region", { name: "Access" }))
  expect(panel.getByRole("link", { name: "Sign in" })).toHaveAttribute(
    "href",
    "/login?next=%2Fcatalogue%2F3"
  )
  expect(document.querySelector("iframe")).toBeNull()
})

test("an e-book without a file says the digital copy is coming", async () => {
  renderReader(EBOOK_WITHOUT_FILE)
  expect(await screen.findByText("Digital copy coming soon")).toBeInTheDocument()
  expect(document.querySelector("iframe")).toBeNull()
})

test("an unknown item says so", async () => {
  renderReader(999)
  expect(
    await screen.findByRole("heading", { name: "This item could not be found." })
  ).toBeInTheDocument()
})
