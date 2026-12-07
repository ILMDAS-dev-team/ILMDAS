import { render, screen, waitFor } from "@testing-library/react"
import { CatalogueLanding } from "@/components/CatalogueLanding"
import { LanguageProvider } from "@/context/LanguageContext"
import { apiFetch } from "@/lib/api"

jest.mock("@/lib/api", () => ({
  apiFetch: jest.fn(),
  createCorrelationId: jest.fn(() => "test-correlation-id"),
}))

const mockApiFetch = apiFetch as jest.MockedFunction<typeof apiFetch>

const mockResourcesResponse = {
  results: [
    {
      id: 1,
      identifier: "RES-abc123",
      title: "Test Book",
      subtitle: "A subtitle",
      creator: "Test Author",
      resource_type: "book",
      resource_type_label: "Book",
      edition: "1st",
      publication_date: "2023",
      publisher: "Test Publisher",
      place_of_publication: "Test City",
      isbn_issn: "978-1234567890",
      language: "en",
      language_label: "English",
      number_of_pages: 200,
      physical_format: "Paperback",
      dimensions: "20 x 13 cm",
      illustrations: "None",
      accompanying_materials: "",
      ddc_classification: "800",
      ddc_description: "Literature",
      abstract_description: "A test book description.",
      thumbnail_path: "",
      detail_path: "/catalogue/resources/1/",
      published_at: "2023-01-01T00:00:00Z",
    },
  ],
  count: 1,
  page: 1,
  page_size: 20,
  total_pages: 1,
}

beforeEach(() => {
  mockApiFetch.mockResolvedValue({
    response: {
      ok: true,
      json: async () => mockResourcesResponse,
    },
    correlationId: "test-correlation-id",
  })
})

afterEach(() => {
  jest.clearAllMocks()
})

test("catalogue page loads and displays resources from the public API", async () => {
  render(
    <LanguageProvider>
      <CatalogueLanding />
    </LanguageProvider>
  )

  expect(screen.getByRole("heading", { name: "Catalogue", level: 1 })).toBeInTheDocument()

  // Wait for resources to load
  await waitFor(() => {
    expect(screen.getByText("Test Book")).toBeInTheDocument()
  })

  // Verify API was called
  await waitFor(() => {
    expect(mockApiFetch).toHaveBeenCalled()
    const callArgs = mockApiFetch.mock.calls[0]
    expect(callArgs[0]).toContain("/api/v1/catalogue/public/resources/")
  })
})
