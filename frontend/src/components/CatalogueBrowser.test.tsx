import { fireEvent, render, screen, within } from "@testing-library/react"
import { CatalogueBrowser } from "@/components/CatalogueBrowser"
import { LanguageProvider } from "@/context/LanguageContext"
import { DEFAULT_FILTERS, type CatalogueFilters } from "@/lib/publicCatalogue"

const push = jest.fn()
jest.mock("next/navigation", () => ({ useRouter: () => ({ push }) }))

beforeEach(() => {
  push.mockReset()
  document.cookie = "ilmdas_lang=; path=/; max-age=0"
})

function renderBrowser(filters: Partial<CatalogueFilters>, droppedCategory: string | null = null) {
  return render(
    <LanguageProvider>
      <CatalogueBrowser
        filters={{ ...DEFAULT_FILTERS, ...filters }}
        droppedCategory={droppedCategory}
      />
    </LanguageProvider>
  )
}

test("the Books tab shows its hero, tabs, subjects, results and pages", async () => {
  renderBrowser({ format: "books" })

  expect(screen.getByRole("heading", { level: 1, name: "E-books and books" })).toBeInTheDocument()
  expect(screen.getByText(/Demo data/)).toBeInTheDocument()
  const tabs = screen.getByRole("navigation", { name: "Formats" })
  expect(within(tabs).getByRole("link", { name: /Books/ })).toHaveAttribute("aria-current", "page")
  expect(within(tabs).getByRole("link", { name: /Video/ })).toHaveAttribute(
    "href",
    "/catalogue?format=video"
  )
  // The search keeps the tab.
  expect(document.querySelector('form[role="search"] input[name="format"]')).toHaveValue("books")

  expect(await screen.findByText("14 items")).toHaveAttribute("role", "status")
  // Role queries over the whole page are slow in jsdom: look inside the results only.
  const results = within(document.querySelector<HTMLElement>(".catalogue-results")!)
  expect(results.getAllByRole("article")).toHaveLength(14)
  expect(results.getByRole("link", { name: "The Gadaa System Explained" })).toHaveAttribute(
    "href",
    "/catalogue/2"
  )

  const subjects = screen.getByRole("region", { name: "Browse by subject" })
  expect(await within(subjects).findByRole("link", { name: /History/ })).toHaveAttribute(
    "href",
    "/catalogue?format=books&category=history"
  )
  expect(within(subjects).getByText("Coming soon")).toBeInTheDocument()
  // Some results need a plan, so the membership banner shows.
  const banner = within(document.querySelector<HTMLElement>(".membership-section")!)
  expect(banner.getByRole("link", { name: /See membership plans/ })).toHaveAttribute(
    "href",
    "/plans"
  )
  // The whole page renders here (24 cards a page), so allow for a loaded CI machine.
}, 15_000)

test("shows the search in the box and an empty state with a way out", async () => {
  renderBrowser({ format: "books", q: "no such title" })

  expect(screen.getByRole("searchbox")).toHaveValue("no such title")
  expect(
    await screen.findByRole("heading", { name: "Nothing matches your search" })
  ).toBeInTheDocument()
  expect(screen.queryByRole("region", { name: "Browse by subject" })).toBeNull()
  const clear = screen.getAllByRole("link", { name: "Clear filters" })
  expect(clear[0]).toHaveAttribute("href", "/catalogue?format=books")
})

test("a page past the end offers the first page", async () => {
  renderBrowser({ format: "books", page: 7 })

  expect(
    await screen.findByRole("heading", { name: "This page doesn't exist" })
  ).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Go to the first page" })).toHaveAttribute(
    "href",
    "/catalogue?format=books"
  )
})

test("says when a subject from a link is unknown", () => {
  renderBrowser({ q: "oromo" }, "ebooks")
  expect(screen.getByText(/couldn't find the subject “ebooks”/)).toBeInTheDocument()
})

test("the Video tab features its newest item with a preview placeholder", async () => {
  renderBrowser({ format: "video" })

  const featured = await screen.findByRole("complementary", {
    name: "Coffee Ceremony: A Documentary",
  })
  expect(within(featured).getByText("Preview coming soon")).toBeInTheDocument()
})

test("filters are links, and the subject and sort menus change the URL", async () => {
  renderBrowser({ format: "audio", language: "om" })

  const language = screen.getByRole("group", { name: "Language" })
  expect(within(language).getByRole("link", { name: "Afaan Oromoo" })).toHaveAttribute(
    "aria-current",
    "true"
  )
  expect(within(language).getByRole("link", { name: "English" })).toHaveAttribute(
    "href",
    "/catalogue?format=audio&language=en"
  )

  // Changing a menu doesn't navigate on its own; Apply does.
  fireEvent.change(screen.getByRole("combobox", { name: "Sort by" }), {
    target: { value: "title" },
  })
  fireEvent.change(screen.getByRole("combobox", { name: "Category" }), {
    target: { value: "history" },
  })
  expect(push).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole("button", { name: "Apply" }))
  expect(push).toHaveBeenCalledWith(
    "/catalogue?format=audio&category=history&language=om&sort=title"
  )
  await screen.findByText(/item/, { selector: ".catalogue-results-count" })
})

test("offers physical, digital, type and category filters from configured options", async () => {
  renderBrowser({ format: "all" })

  const availability = screen.getByRole("group", { name: "Format" })
  expect(within(availability).getByRole("link", { name: "Physical" })).toHaveAttribute(
    "href",
    "/catalogue?physical=1"
  )
  expect(within(availability).getByRole("link", { name: "Digital" })).toHaveAttribute(
    "href",
    "/catalogue?digital=1"
  )
  fireEvent.change(screen.getByRole("combobox", { name: "Type" }), {
    target: { value: "report" },
  })
  fireEvent.change(screen.getByRole("combobox", { name: "Category" }), {
    target: { value: "science" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Apply" }))
  expect(push).toHaveBeenCalledWith("/catalogue?type=report&category=science")
})
