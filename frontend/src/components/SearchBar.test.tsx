import { render, screen } from "@testing-library/react"
import { LanguageProvider } from "@/context/LanguageContext"
import { SearchBar } from "@/components/SearchBar"

function renderSearchBar() {
  return render(
    <LanguageProvider>
      <SearchBar
        label="SEARCH THE LIBRARY & ARCHIVE"
        placeholder="Title, author, subject or keyword"
        buttonLabel="Search"
        popularSearches={[{ label: "Afaan Oromo", query: "Afaan Oromo" }]}
        category="ebooks"
      />
    </LanguageProvider>
  )
}

test("search submits to the catalogue with a category filter", () => {
  renderSearchBar()
  const form = screen.getByRole("search")

  expect(form).toHaveAttribute("action", "/catalogue")
  expect(form).toHaveAttribute("method", "get")
  expect(screen.getByPlaceholderText("Title, author, subject or keyword")).toHaveAttribute(
    "name",
    "q"
  )
  expect(document.querySelector('input[name="category"]')).toHaveValue("ebooks")
})

test("popular suggestions link to catalogue searches", () => {
  renderSearchBar()
  expect(screen.getByRole("link", { name: "Afaan Oromo" })).toHaveAttribute(
    "href",
    "/catalogue?q=Afaan%20Oromo"
  )
})

test("shows the current search and keeps the given filters", () => {
  render(
    <LanguageProvider>
      <SearchBar
        label="Search books"
        placeholder="Title, author or identifier"
        buttonLabel="Search"
        variant="section"
        defaultValue="gadaa"
        hiddenFields={{ format: "books", language: "", sort: "title" }}
      />
    </LanguageProvider>
  )

  expect(screen.getByRole("searchbox", { name: "Search books" })).toHaveValue("gadaa")
  expect(document.querySelector('input[name="format"]')).toHaveValue("books")
  expect(document.querySelector('input[name="sort"]')).toHaveValue("title")
  // Empty filters are left out, so the URL stays short.
  expect(document.querySelector('input[name="language"]')).toBeNull()
})
