import { render, screen, within } from "@testing-library/react"
import { ItemDetail } from "@/components/ItemDetail"
import { LanguageProvider } from "@/context/LanguageContext"

beforeEach(() => {
  document.cookie = "ilmdas_lang=; path=/; max-age=0"
})

// Sample items (lib/catalogueSample.ts) chosen for their access state.
const OPEN_EBOOK = 1
const SIGN_IN_EBOOK = 3
const NOT_IN_PLAN = 5
const EBOOK_WITHOUT_FILE = 8
const PRINTED_BOOK = 10
const NO_PLAN_COVERS_IT = 13
const VIDEO = 20

function renderItem(id: number) {
  render(
    <LanguageProvider>
      <ItemDetail id={id} />
    </LanguageProvider>
  )
}

async function accessPanel() {
  return within(await screen.findByRole("region", { name: "Access" }))
}

test("shows the record, its details and breadcrumb", async () => {
  renderItem(OPEN_EBOOK)

  expect(
    await screen.findByRole("heading", { level: 1, name: "Seenaa Oromoo: Jalqaba Hanga Har'aa" })
  ).toBeInTheDocument()
  expect(screen.getByText(/A short history of the Oromo people/)).toBeInTheDocument()
  expect(screen.getByText("DEMO-0001")).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "History" })).toHaveAttribute(
    "href",
    "/catalogue?format=books&category=history"
  )
  const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" })
  expect(within(crumbs).getByRole("link", { name: "Books" })).toHaveAttribute(
    "href",
    "/catalogue?format=books"
  )
})

test("a readable e-book offers Read online, opening the reader", async () => {
  renderItem(OPEN_EBOOK)
  const panel = await accessPanel()
  expect(panel.getByText("Open access")).toBeInTheDocument()
  expect(panel.getByText("Digital copy: available")).toBeInTheDocument()
  expect(panel.getByRole("link", { name: "Read online" })).toHaveAttribute(
    "href",
    "/catalogue/1/read"
  )
})

test("a guest is asked to sign in and shown the plans that open the item", async () => {
  renderItem(SIGN_IN_EBOOK)
  const panel = await accessPanel()
  expect(panel.getByRole("link", { name: "Sign in" })).toHaveAttribute(
    "href",
    "/login?next=%2Fcatalogue%2F3"
  )
  expect(panel.getByText("History reader")).toBeInTheDocument()
  expect(panel.getByRole("link", { name: "See membership plans" })).toHaveAttribute(
    "href",
    "/plans"
  )
})

test("a member whose plan doesn't cover the subject sees the reason and plans", async () => {
  renderItem(NOT_IN_PLAN)
  const panel = await accessPanel()
  expect(panel.getByText(/Your plan doesn't include this subject/)).toBeInTheDocument()
  expect(panel.queryByRole("link", { name: "Sign in" })).toBeNull()
  expect(panel.getByText("Research")).toBeInTheDocument()
})

test("with no plan on offer, the reader is told to contact the library", async () => {
  renderItem(NO_PLAN_COVERS_IT)
  const panel = await accessPanel()
  expect(panel.getByText("Contact the library")).toBeInTheDocument()
})

test.each([
  [EBOOK_WITHOUT_FILE, "Digital copy coming soon"],
  [PRINTED_BOOK, "Available at the library"],
  [VIDEO, "Digital copy coming soon"],
])("item %i says “%s”", async (id, message) => {
  renderItem(id)
  const panel = await accessPanel()
  expect(panel.getByText(message)).toBeInTheDocument()
  expect(panel.queryByRole("link", { name: "Read online" })).toBeNull()
})

test("an unknown item says so", async () => {
  renderItem(999)
  expect(
    await screen.findByRole("heading", { name: "This item could not be found." })
  ).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Back to the catalogue" })).toHaveAttribute(
    "href",
    "/catalogue"
  )
})

test("an e-book detail shows its approved registration, optional and accessibility metadata", async () => {
  renderItem(OPEN_EBOOK)

  expect(
    await screen.findByRole("heading", { level: 1, name: "Seenaa Oromoo: Jalqaba Hanga Har'aa" })
  ).toBeInTheDocument()
  expect(screen.getByText("Jalqaba Hanga Har'aa")).toBeInTheDocument()
  expect(screen.getByRole("heading", { name: "Summary" })).toBeInTheDocument()
  expect(
    screen.getByText("A concise survey of Oromo history from early times to the present day.")
  ).toBeInTheDocument()
  expect(screen.getByRole("heading", { name: "Table of contents" })).toBeInTheDocument()
  expect(screen.getByText(/1\. Early history/).textContent).toBe(
    "1. Early history\n2. The Gadaa period\n3. Modern times"
  )

  const row = (label: string) => screen.getByText(label).parentElement
  expect(screen.getByText("Finfinne University Press")).toBeInTheDocument()
  expect(row("Place of publication")).toHaveTextContent("Finfinne")
  expect(row("Series name")).toHaveTextContent("Oromo Studies")
  expect(row("Series volume")).toHaveTextContent("4")
  expect(row("Tags")).toHaveTextContent("Oromo history, Gadaa")
  expect(row("Target audience")).toHaveTextContent("General readers")
  expect(row("Reading level")).toHaveTextContent("Introductory")
  expect(row("Acquisition model")).toHaveTextContent("Open access")
  expect(row("Access scope")).toHaveTextContent("Public")
  expect(screen.getByText("2nd ed.")).toBeInTheDocument()
  expect(screen.getByText("9789994412345")).toBeInTheDocument()
  expect(screen.getByText("10.1000/ilmdas.ebook.001")).toBeInTheDocument()
  expect(screen.getByText("1234567890")).toBeInTheDocument()
  expect(screen.getByText("963.2")).toBeInTheDocument()
  expect(screen.getByText("DT390.O7 H37 2019")).toBeInTheDocument()
  expect(
    screen.getByText("Oromo (African people) -- History; Ethiopia -- History")
  ).toBeInTheDocument()
  expect(screen.getByText("History, 20th Century")).toBeInTheDocument()
  expect(screen.getByText("Creative Commons Attribution 4.0 International")).toBeInTheDocument()
  expect(
    screen.getByRole("link", {
      name: "https://creativecommons.org/licenses/by/4.0/",
    })
  ).toHaveAttribute("href", "https://creativecommons.org/licenses/by/4.0/")

  expect(row("Screen-reader ready")).toHaveTextContent("Yes")
  expect(row("Alt text present")).toHaveTextContent("Yes")
  expect(row("Tagged PDF")).toHaveTextContent("No")
  expect(row("WCAG level")).toHaveTextContent("AA")
})
