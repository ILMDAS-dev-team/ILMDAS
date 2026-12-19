import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { ResourceRegistry } from "./ResourceRegistry"
import { ApiRequestError } from "@/lib/apiErrors"
import { DEFAULT_METADATA, type Resource } from "@/lib/catalogue"

jest.mock("@/lib/catalogue", () => ({
  ...jest.requireActual("@/lib/catalogue"),
  fetchResources: jest.fn(),
  fetchResource: jest.fn(),
  fetchCatalogueMetadata: jest.fn(),
  createResource: jest.fn(),
  createPhysicalItem: jest.fn(),
  updateResource: jest.fn(),
  publishResource: jest.fn(),
  submitReviewResource: jest.fn(),
  archiveResource: jest.fn(),
  restoreResource: jest.fn(),
  retryResourceIndex: jest.fn(),
  uploadResourceAsset: jest.fn(),
  removeResourceAsset: jest.fn(),
}))

jest.mock("@/lib/archive", () => ({
  ...jest.requireActual("@/lib/archive"),
  fetchObjects: jest.fn(),
  registerObject: jest.fn(),
  uploadObjectFile: jest.fn(),
  deleteObject: jest.fn(),
}))

let roles: string[] = ["digital_archivist"]
jest.mock("@/context/AuthContext", () => ({
  useOptionalAuth: () => ({ hasRole: (role: string) => roles.includes(role) }),
}))

import {
  archiveResource,
  createPhysicalItem,
  createResource,
  fetchCatalogueMetadata,
  fetchResource,
  fetchResources,
  publishResource,
  removeResourceAsset,
  restoreResource,
  retryResourceIndex,
  submitReviewResource,
  updateResource,
  uploadResourceAsset,
} from "@/lib/catalogue"
import {
  deleteObject,
  fetchObjects,
  registerObject,
  uploadObjectFile,
  type DigitalObject,
} from "@/lib/archive"

const resource: Resource = {
  id: 7,
  identifier: "RES-abc123",
  title: "Rural water systems in Ethiopia",
  subtitle: "A field study",
  creator: "Chaltu Bekele",
  resource_type: "ebook",
  resource_type_label: "E-book",
  publication_date: "2024-05",
  language: "en",
  language_label: "English",
  ownership: "library",
  ownership_label: "Library owned",
  category: "social_sciences",
  category_label: "Social sciences",
  creators: [
    {
      id: 1,
      name: "Chaltu Bekele",
      role: "author",
      role_label: "Author",
      affiliation: "",
      authority_record: null,
      authority_record_name: "",
      sort_order: 0,
    },
  ],
  access_level: "public",
  access_level_label: "Public",
  access_scope: "public",
  access_scope_label: "Public",
  carrier: "online_resource",
  carrier_label: "Online resource",
  publisher: "Addis Ababa University Press",
  publication_year: 2024,
  acquisition_model: "purchased",
  acquisition_model_label: "Purchased",
  vendor_url: "",
  file_format: "pdf",
  file_format_label: "PDF",
  e_isbn: "9789994412345",
  doi: "10.1000/ilmdas.ebook.007",
  oclc_number: "1234567890",
  edition_statement: "1st ed.",
  lcsh_headings: ["Water supply -- Ethiopia"],
  mesh_headings: ["Water Supply"],
  ddc_classification: "628.1",
  lc_call_number: "TD319.E8 B45 2024",
  summary: "A field study of rural water systems.",
  table_of_contents: "1. Introduction\n2. Field sites",
  related_print_record: null,
  license_statement: "Creative Commons Attribution 4.0",
  creative_commons_uri: "https://creativecommons.org/licenses/by/4.0/",
  vendor_contract_id: "",
  concurrent_user_limit: 5,
  loan_period_days: 7,
  drm_enabled: true,
  offline_download_allowed: false,
  printing_allowed: false,
  copy_quota: 2,
  embargo_start_date: null,
  subscription_expiry_date: null,
  screen_reader_ready: true,
  has_alt_text: true,
  tagged_pdf: false,
  wcag_level: "AA",
  wcag_level_label: "Level AA",
  cover_image_reference: "",
  description: "",
  has_cover: false,
  has_file: true,
  file_name: "water.pdf",
  file_mime: "application/pdf",
  file_size: 2 * 1024 * 1024,
  file_sha256: "ab".repeat(32),
  pages: 240,
  reflowable: false,
  scan_status: "clean",
  scan_status_label: "Scan clean",
  ocr_status: "approved",
  fulltext_index_status: "indexed",
  storage_object_key: "catalogue/7/water.pdf",
  status: "draft",
  status_label: "Draft",
  published_at: null,
  index_status: "not_indexed",
  index_status_label: "Not indexed",
  index_error: "",
  indexed_at: null,
  last_index_attempt_at: null,
  created_by: 1,
  created_by_name: "lib1",
  updated_by: 1,
  updated_by_name: "lib1",
  created_at: "2026-12-01T09:00:00Z",
  updated_at: "2026-12-01T09:00:00Z",
}

const published: Resource = {
  ...resource,
  status: "published",
  status_label: "Published",
  published_at: "2026-12-02T10:00:00Z",
}

beforeEach(() => {
  jest.clearAllMocks()
  roles = ["digital_archivist"]
  ;(fetchObjects as jest.Mock).mockResolvedValue([])
  ;(fetchResources as jest.Mock).mockResolvedValue([])
  ;(fetchCatalogueMetadata as jest.Mock).mockResolvedValue(DEFAULT_METADATA)
})

function fillEbookRequired(form: HTMLElement, creator = "Chaltu Bekele") {
  const creatorRow = within(form).getByTestId("ebook-creator-0")
  fireEvent.change(within(creatorRow).getByLabelText("Name"), { target: { value: creator } })
  fireEvent.change(within(form).getByLabelText(/^Language/), { target: { value: "en" } })
  fireEvent.change(within(form).getByLabelText(/^Publisher/), {
    target: { value: "Test Press" },
  })
  fireEvent.change(within(form).getByLabelText(/^Publication year/), {
    target: { value: "2024" },
  })
  fireEvent.change(within(form).getByLabelText(/^Acquisition model/), {
    target: { value: "purchased" },
  })
}

function fillRequired(form: HTMLElement, creator = "Chaltu Bekele") {
  fireEvent.change(within(form).getByLabelText(/^Title/), {
    target: { value: "Rural water systems in Ethiopia" },
  })
  fireEvent.change(within(form).getByLabelText(/^Resource type/), {
    target: { value: "ebook" },
  })
  fillEbookRequired(form, creator)
}

test("creates a resource and shows the generated identifier", async () => {
  ;(createResource as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fillRequired(form)
  fireEvent.change(within(form).getByLabelText(/^Publication date/), {
    target: { value: "2024-05" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Members only" }))
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  await waitFor(() =>
    expect(createResource).toHaveBeenCalledWith(
      expect.objectContaining({
        title: "Rural water systems in Ethiopia",
        creator: "Chaltu Bekele",
        creators: [expect.objectContaining({ name: "Chaltu Bekele", role: "author" })],
        resource_type: "ebook",
        publication_date: "2024-05",
        language: "en",
        publisher: "Test Press",
        publication_year: 2024,
        acquisition_model: "purchased",
        carrier: "online_resource",
        file_format: "epub",
        access_level: "member",
        access_scope: "registered_members",
      })
    )
  )
  const payload = (createResource as jest.Mock).mock.calls[0][0]
  expect(payload).not.toHaveProperty("identifier")
  expect(await screen.findByRole("status")).toHaveTextContent("RES-abc123")
  expect(screen.getByRole("status")).toHaveTextContent("Catalogue record created.")
  expect(await screen.findByRole("form", { name: "Edit resource" })).toBeInTheDocument()
})

test("required title and resource type show field-level errors", async () => {
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  expect(await within(form).findByText(/Enter the title to save this resource/)).toBeInTheDocument()
  expect(within(form).getByText("⚠ Choose a resource type.")).toBeInTheDocument()
  expect(createResource).not.toHaveBeenCalled()
})

test("a malformed partial date is rejected before saving", async () => {
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fillRequired(form)
  fireEvent.change(within(form).getByLabelText(/^Publication date/), {
    target: { value: "May 2024" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  expect(await within(form).findByText("⚠ Use YYYY, YYYY-MM or YYYY-MM-DD.")).toBeInTheDocument()
  expect(createResource).not.toHaveBeenCalled()
})

test("a backend field error is shown on the field", async () => {
  ;(createResource as jest.Mock).mockRejectedValue(
    new ApiRequestError("The resource could not be created.", 400, {
      title: "This title is not allowed.",
    })
  )
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fillRequired(form)
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  expect(await within(form).findByText("⚠ This title is not allowed.")).toBeInTheDocument()
})

test("editing loads the record and saves without changing the identifier", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(updateResource as jest.Mock).mockResolvedValue({ ...resource, title: "Updated title" })
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  await waitFor(() => expect(fetchResource).toHaveBeenCalledWith(7))

  const form = await screen.findByRole("form", { name: "Edit resource" })
  expect(within(form).getByLabelText(/^Title/)).toHaveValue("Rural water systems in Ethiopia")
  const details = screen.getByRole("complementary", { name: "Resource details" })
  expect(within(details).getByText("RES-abc123")).toBeInTheDocument()

  fireEvent.change(within(form).getByLabelText(/^Title/), {
    target: { value: "Updated title" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  await waitFor(() =>
    expect(updateResource).toHaveBeenCalledWith(
      7,
      expect.objectContaining({ title: "Updated title" })
    )
  )
  const payload = (updateResource as jest.Mock).mock.calls[0][1]
  expect(payload).not.toHaveProperty("identifier")
  expect(await screen.findByRole("status")).toHaveTextContent("Catalogue record updated.")
  expect(screen.getByRole("status")).toHaveTextContent("RES-abc123")
})

test("leaving an edited record opens the unsaved changes dialog", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit resource" })
  fireEvent.change(within(form).getByLabelText(/^Title/), { target: { value: "Unsaved title" } })
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }))

  const dialog = screen.getByRole("dialog", { name: "You have unsaved changes" })
  expect(dialog).toHaveTextContent("RES-abc123")

  fireEvent.click(within(dialog).getByRole("button", { name: "Keep editing" }))
  expect(screen.queryByRole("dialog", { name: "You have unsaved changes" })).not.toBeInTheDocument()
  expect(within(form).getByLabelText(/^Title/)).toHaveValue("Unsaved title")

  fireEvent.click(screen.getByRole("button", { name: "Cancel" }))
  fireEvent.click(screen.getByRole("button", { name: "Discard changes" }))

  expect(await screen.findByRole("form", { name: "New resource" })).toBeInTheDocument()
})

test("save and leave saves the edits before clearing the form", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(updateResource as jest.Mock).mockResolvedValue({ ...resource, title: "Saved on leave" })
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit resource" })
  fireEvent.change(within(form).getByLabelText(/^Title/), {
    target: { value: "Saved on leave" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }))
  fireEvent.click(screen.getByRole("button", { name: "Save and leave" }))

  await waitFor(() =>
    expect(updateResource).toHaveBeenCalledWith(
      7,
      expect.objectContaining({ title: "Saved on leave" })
    )
  )
  expect(await screen.findByRole("form", { name: "New resource" })).toBeInTheDocument()
})

test("publishing a draft shows the published status", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(publishResource as jest.Mock).mockResolvedValue(published)
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  await screen.findByRole("form", { name: "Edit resource" })
  fireEvent.click(screen.getByRole("button", { name: "Publish record" }))

  await waitFor(() => expect(publishResource).toHaveBeenCalledWith(7))
  expect(await screen.findByRole("status")).toHaveTextContent("Catalogue record published.")
  const details = screen.getByRole("complementary", { name: "Resource details" })
  expect(within(details).getByText("Published")).toBeInTheDocument()
  expect(screen.queryByRole("button", { name: "Publish record" })).not.toBeInTheDocument()
})

test("the Create e-book shortcut starts a fresh form", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit resource" })
  fireEvent.change(within(form).getByLabelText(/^Title/), { target: { value: "Unsaved" } })

  fireEvent(window, new Event("ilmdas:new-ebook"))

  const dialog = screen.getByRole("dialog", { name: "You have unsaved changes" })
  fireEvent.click(within(dialog).getByRole("button", { name: "Discard changes" }))

  expect(await screen.findByRole("form", { name: "New resource" })).toBeInTheDocument()
})

test("an indexing failure is visible on the saved record and can be retried", async () => {
  const failed: Resource = {
    ...published,
    index_status: "failed",
    index_status_label: "Indexing failed",
    index_error: "Search node is unreachable.",
    indexed_at: null,
    last_index_attempt_at: "2026-12-02T10:01:00Z",
  }
  ;(fetchResources as jest.Mock).mockResolvedValue([failed])
  ;(fetchResource as jest.Mock).mockResolvedValue(failed)
  ;(retryResourceIndex as jest.Mock).mockResolvedValue({
    ...failed,
    index_status: "indexed",
    index_status_label: "Indexed",
    index_error: "",
    indexed_at: "2026-12-02T10:02:00Z",
  })
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  expect(await screen.findByText(/Saved, but search indexing failed/)).toBeInTheDocument()
  const details = screen.getByRole("complementary", { name: "Resource details" })
  expect(within(details).getByText("Indexing failed")).toBeInTheDocument()

  fireEvent.click(screen.getByRole("button", { name: "Retry indexing" }))

  await waitFor(() => expect(retryResourceIndex).toHaveBeenCalledWith(7))
  expect(within(details).getByText("Indexed")).toBeInTheDocument()
  await waitFor(() =>
    expect(screen.queryByText(/Saved, but search indexing failed/)).not.toBeInTheDocument()
  )
})

test("the list shows the identifier, metadata and status", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  render(<ResourceRegistry />)

  expect(await screen.findByText("RES-abc123")).toBeInTheDocument()
  const table = screen.getByRole("table")
  expect(within(table).getByText("E-book")).toBeInTheDocument()
  expect(within(table).getByText("Public")).toBeInTheDocument()
  expect(within(table).getByText("Draft")).toBeInTheDocument()
  expect(within(table).getByText("Chaltu Bekele")).toBeInTheDocument()
})

test("the description is saved with the record and limited to 2000 characters", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(updateResource as jest.Mock).mockResolvedValue({ ...resource, description: "A study." })
  render(<ResourceRegistry />)
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const description = await screen.findByLabelText(/^Description/)

  fireEvent.change(description, { target: { value: "x".repeat(2001) } })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))
  expect(await screen.findByText(/Keep the description to 2000 characters/)).toBeInTheDocument()
  expect(updateResource).not.toHaveBeenCalled()

  fireEvent.change(description, { target: { value: "  A study.  " } })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))
  await waitFor(() =>
    expect(updateResource).toHaveBeenCalledWith(
      7,
      expect.objectContaining({ description: "A study." })
    )
  )
})

const pdfObject: DigitalObject = {
  id: 31,
  identifier: "DO-0000000000000031",
  resource: 7,
  resource_identifier: "RES-abc123",
  kind: "pdf",
  kind_label: "PDF document",
  role: "access",
  label: "",
  sequence: 1,
  file_name: "water.pdf",
  mime: "application/pdf",
  size: 2 * 1024 * 1024,
  sha256: "ab".repeat(32),
  uploaded_at: "2026-12-01T10:00:00Z",
  status: "complete",
  status_label: "Complete",
  failure_reason: "",
  duration_seconds: null,
  access_level: "",
  effective_access_level: "public",
  rights_statement: "",
  attribution: "",
  source_url: "",
  resource_title: "Water and land",
  role_label: "Access copy",
  pages: null,
  width: null,
  height: null,
  watermark_required: false,
  ocr_status: "none",
  ocr_status_label: "No text",
  transcript: "",
  ocr_reviewed_at: null,
  ocr_reviewed_by_name: "",
  fixity_ok: true,
  fixity_checked_at: null,
  is_deliverable: true,
  updated_at: "2026-12-01T10:00:00Z",
}

test("a saved record takes a cover, stored at once", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(uploadResourceAsset as jest.Mock).mockResolvedValue({ ...resource, has_cover: true })
  ;(removeResourceAsset as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  const card = within(screen.getByRole("region", { name: "Cover and digital files" }))
  expect(card.getByText(/Save the record first/)).toBeInTheDocument()

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const cover = new File(["png"], "cover.png", { type: "image/png" })
  fireEvent.change(await card.findByLabelText("Cover image file"), { target: { files: [cover] } })
  await waitFor(() => expect(uploadResourceAsset).toHaveBeenCalledWith(7, "cover", cover))
  expect(await card.findByRole("status")).toHaveTextContent("Cover saved.")

  fireEvent.click(card.getByRole("button", { name: "Remove cover" }))
  await waitFor(() => expect(removeResourceAsset).toHaveBeenCalledWith(7, "cover"))
})

test("an archivist registers and uploads a digital file, then removes it", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(registerObject as jest.Mock).mockResolvedValue({ ...pdfObject, status: "pending" })
  ;(uploadObjectFile as jest.Mock).mockResolvedValue(pdfObject)
  ;(deleteObject as jest.Mock).mockResolvedValue(undefined)
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const card = within(screen.getByRole("region", { name: "Cover and digital files" }))
  expect(await card.findByText(/No digital files yet/)).toBeInTheDocument()
  expect(card.getByLabelText("File type")).toHaveValue("pdf") // the e-book default

  ;(fetchObjects as jest.Mock).mockResolvedValue([pdfObject])
  const pdf = new File(["%PDF-1.4"], "water.pdf", { type: "application/pdf" })
  fireEvent.change(card.getByLabelText("Digital file"), { target: { files: [pdf] } })

  await waitFor(() => expect(registerObject).toHaveBeenCalledWith(7, "pdf", ""))
  expect(uploadObjectFile).toHaveBeenCalledWith(31, pdf, expect.any(Function))
  expect(await card.findByText("water.pdf · 2.0 MB")).toBeInTheDocument()
  expect(card.getByRole("status")).toHaveTextContent("water.pdf uploaded and checksum verified.")

  fireEvent.click(card.getByRole("button", { name: "Remove PDF document" }))
  await waitFor(() => expect(deleteObject).toHaveBeenCalledWith(31))
  expect(await card.findByText(/No digital files yet/)).toBeInTheDocument()
})

test("a failed upload shows its reason and is retried on the same object", async () => {
  const failed = {
    ...pdfObject,
    status: "failed" as const,
    status_label: "Failed",
    failure_reason: "Checksum mismatch.",
    file_name: "",
  }
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(fetchObjects as jest.Mock).mockResolvedValue([failed])
  ;(uploadObjectFile as jest.Mock).mockResolvedValue(pdfObject)
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const card = within(screen.getByRole("region", { name: "Cover and digital files" }))
  expect(await card.findByText("Checksum mismatch.")).toBeInTheDocument()
  fireEvent.click(card.getByRole("button", { name: "Retry upload" }))
  const pdf = new File(["%PDF-1.4"], "water.pdf", { type: "application/pdf" })
  fireEvent.change(card.getByLabelText("Digital file"), { target: { files: [pdf] } })
  await waitFor(() => expect(uploadObjectFile).toHaveBeenCalledWith(31, pdf, expect.any(Function)))
  expect(registerObject).not.toHaveBeenCalled()
})

test("a librarian sees the files but cannot add or remove them", async () => {
  roles = ["librarian"]
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(fetchObjects as jest.Mock).mockResolvedValue([pdfObject])
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const card = within(screen.getByRole("region", { name: "Cover and digital files" }))
  expect(await card.findByText("water.pdf · 2.0 MB")).toBeInTheDocument()
  expect(card.getByText("Only Digital Archivists can add or replace files.")).toBeInTheDocument()
  expect(card.queryByRole("button", { name: "Add file" })).not.toBeInTheDocument()
  expect(card.queryByRole("button", { name: /^Remove PDF/ })).not.toBeInTheDocument()
})

test("the form shows physical, digital and material fields for the selected configured type", async () => {
  render(<ResourceRegistry />)
  const form = await screen.findByRole("form", { name: "New resource" })

  expect(screen.queryByTestId("physical-fields")).not.toBeInTheDocument()
  expect(screen.queryByTestId("digital-fields")).not.toBeInTheDocument()

  fireEvent.change(within(form).getByLabelText(/^Resource type/), { target: { value: "book" } })
  expect(await screen.findByTestId("physical-fields")).toBeInTheDocument()
  expect(screen.queryByTestId("digital-fields")).not.toBeInTheDocument()
  expect(within(form).getByLabelText("Call number")).toBeInTheDocument()

  fireEvent.change(within(form).getByLabelText(/^Resource type/), { target: { value: "ebook" } })
  expect(screen.getByTestId("digital-fields")).toBeInTheDocument()
  expect(screen.queryByTestId("physical-fields")).not.toBeInTheDocument()
  expect(within(form).getByLabelText(/Default file format/)).toBeInTheDocument()

  fireEvent.change(within(form).getByLabelText(/^Resource type/), { target: { value: "journal" } })
  expect(screen.getByRole("heading", { name: "Journal details" })).toBeInTheDocument()
  fireEvent.change(within(form).getByLabelText(/^Resource type/), { target: { value: "article" } })
  expect(screen.getByRole("heading", { name: "Article details" })).toBeInTheDocument()
  fireEvent.change(within(form).getByLabelText(/^Resource type/), { target: { value: "report" } })
  expect(screen.getByRole("heading", { name: "Report details" })).toBeInTheDocument()
})

test("new physical types register their physical copy when saved", async () => {
  const book: Resource = {
    ...resource,
    resource_type: "book",
    resource_type_label: "Book",
  }
  ;(createResource as jest.Mock).mockResolvedValue(book)
  ;(createPhysicalItem as jest.Mock).mockResolvedValue({ id: 21, barcode: "PI-1" })
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fireEvent.change(within(form).getByLabelText(/^Title/), { target: { value: "A printed book" } })
  fireEvent.change(within(form).getByLabelText(/^Resource type/), { target: { value: "book" } })
  fireEvent.change(within(form).getByLabelText("Call number"), { target: { value: "001 A" } })
  fireEvent.change(within(form).getByLabelText("Location room"), { target: { value: "Main" } })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  await waitFor(() =>
    expect(createPhysicalItem).toHaveBeenCalledWith(
      expect.objectContaining({
        resource: 7,
        call_number: "001 A",
        location_room: "Main",
        circulation_eligible: true,
      })
    )
  )
})

test("configured resource types from the API drive the form and its allowed formats", async () => {
  const podcast = {
    value: "podcast",
    label: "Podcast",
    code: "podcast",
    name: "Podcast",
    is_physical: false,
    is_digital: true,
    allowed_formats: ["audio"],
    default_access_level: "public" as const,
    active: true,
    sort_order: 1,
  }
  ;(fetchCatalogueMetadata as jest.Mock).mockResolvedValue({
    ...DEFAULT_METADATA,
    resource_types: [...DEFAULT_METADATA.resource_types, { value: "podcast", label: "Podcast" }],
    resource_type_options: [...(DEFAULT_METADATA.resource_type_options ?? []), podcast],
  })
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  const typeSelect = within(form).getByLabelText(/^Resource type/)
  await waitFor(() => expect(typeSelect).toHaveTextContent("Podcast"))
  fireEvent.change(typeSelect, { target: { value: "podcast" } })
  expect(await screen.findByTestId("digital-fields")).toBeInTheDocument()
  expect(screen.queryByTestId("physical-fields")).not.toBeInTheDocument()
  expect(within(form).getByLabelText(/Default file format/)).toHaveValue("audio")
})

test("new e-books require first-version metadata before saving", async () => {
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fireEvent.change(within(form).getByLabelText(/^Title/), {
    target: { value: "A new e-book" },
  })
  fireEvent.change(within(form).getByLabelText(/^Resource type/), {
    target: { value: "ebook" },
  })

  // Defaults from the selected type and the form.
  expect(within(form).getByLabelText(/^Carrier/)).toHaveValue("online_resource")
  expect(within(form).getByLabelText(/^File format/)).toHaveValue("epub")
  expect(within(form).getByLabelText(/^Access scope/)).toHaveValue("public")

  // Clear optional-at-first defaults to check every required message.
  fireEvent.change(within(form).getByLabelText(/^Carrier/), { target: { value: "" } })
  fireEvent.change(within(form).getByLabelText(/^File format/), { target: { value: "" } })
  fireEvent.change(within(form).getByLabelText(/^Access scope/), { target: { value: "" } })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  expect(
    await within(form).findByText("⚠ Add at least one creator for an e-book.")
  ).toBeInTheDocument()
  expect(within(form).getByText("⚠ Choose the language of the e-book.")).toBeInTheDocument()
  expect(within(form).getByText("⚠ Enter the publisher.")).toBeInTheDocument()
  expect(within(form).getByText("⚠ Enter the publication year.")).toBeInTheDocument()
  expect(within(form).getByText("⚠ Choose an acquisition model.")).toBeInTheDocument()
  expect(within(form).getByText("⚠ Choose the file format.")).toBeInTheDocument()
  expect(within(form).getByText("⚠ Choose a carrier.")).toBeInTheDocument()
  expect(within(form).getByText("⚠ Choose an access scope.")).toBeInTheDocument()
  expect(createResource).not.toHaveBeenCalled()
})

test("e-book access scope and access level stay in sync", async () => {
  render(<ResourceRegistry />)
  const form = await screen.findByRole("form", { name: "New resource" })
  fireEvent.change(within(form).getByLabelText(/^Resource type/), {
    target: { value: "ebook" },
  })

  const scope = within(form).getByLabelText(/^Access scope/)
  expect(scope).toHaveValue("public")
  expect(screen.getByRole("button", { name: "Public" })).toHaveAttribute("aria-pressed", "true")

  fireEvent.click(screen.getByRole("button", { name: "Restricted" }))
  expect(scope).toHaveValue("on_campus_only")
  expect(screen.getByRole("button", { name: "Restricted" })).toHaveAttribute("aria-pressed", "true")

  fireEvent.change(scope, { target: { value: "staff_only" } })
  expect(screen.getByRole("button", { name: "Staff only" })).toHaveAttribute("aria-pressed", "true")

  fireEvent.change(scope, { target: { value: "registered_members" } })
  expect(screen.getByRole("button", { name: "Members only" })).toHaveAttribute(
    "aria-pressed",
    "true"
  )
})

test("e-book optional metadata and creator roles are sent when creating a record", async () => {
  ;(createResource as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fillRequired(form)
  fireEvent.change(within(form).getByLabelText(/^Publication date/), {
    target: { value: "2024-05" },
  })

  fireEvent.change(within(form).getByLabelText(/^Subtitle/), {
    target: { value: "A field study" },
  })
  fireEvent.click(within(form).getByRole("button", { name: "Add creator" }))
  const secondCreator = within(form).getByTestId("ebook-creator-1")
  fireEvent.change(within(secondCreator).getByLabelText("Name"), {
    target: { value: "Dawit Alemu" },
  })
  fireEvent.change(within(secondCreator).getByLabelText("Role"), {
    target: { value: "editor" },
  })
  fireEvent.change(within(secondCreator).getByLabelText("Affiliation (optional)"), {
    target: { value: "ILMDAS" },
  })
  fireEvent.change(within(secondCreator).getByLabelText(/^Authority record ID/), {
    target: { value: "AUTH-0001" },
  })

  fireEvent.change(within(form).getByLabelText("e-ISBN"), {
    target: { value: "9789994412345" },
  })
  fireEvent.change(within(form).getByLabelText("DOI"), {
    target: { value: "10.1000/ilmdas.ebook.007" },
  })
  fireEvent.change(within(form).getByLabelText("OCLC number"), {
    target: { value: "1234567890" },
  })
  fireEvent.change(within(form).getByLabelText("Edition statement"), {
    target: { value: "2nd ed." },
  })
  fireEvent.change(within(form).getByLabelText("DDC classification"), {
    target: { value: "628.1" },
  })
  fireEvent.change(within(form).getByLabelText("LC call number"), {
    target: { value: "TD319.E8 B45 2024" },
  })
  fireEvent.change(within(form).getByLabelText("LCSH headings"), {
    target: { value: "Water supply -- Ethiopia\nRural development" },
  })
  fireEvent.change(within(form).getByLabelText("MeSH headings"), {
    target: { value: "Water Supply" },
  })
  fireEvent.change(within(form).getByLabelText(/^Summary \(abstract/), {
    target: { value: "A field study of rural water systems." },
  })
  fireEvent.change(within(form).getByLabelText("Table of contents"), {
    target: { value: "1. Introduction\n2. Field sites" },
  })
  fireEvent.change(within(form).getByLabelText("Related print record ID"), {
    target: { value: "41" },
  })
  fireEvent.change(within(form).getByLabelText("Licence statement"), {
    target: { value: "Creative Commons Attribution 4.0" },
  })
  fireEvent.change(within(form).getByLabelText("Creative Commons URI"), {
    target: { value: "https://creativecommons.org/licenses/by/4.0/" },
  })
  fireEvent.change(within(form).getByLabelText("Vendor contract ID"), {
    target: { value: "CONTRACT-9" },
  })
  fireEvent.change(within(form).getByLabelText("Concurrent user limit"), {
    target: { value: "3" },
  })
  fireEvent.change(within(form).getByLabelText("Loan period (days)"), {
    target: { value: "14" },
  })
  fireEvent.change(within(form).getByLabelText("DRM enabled"), {
    target: { value: "true" },
  })
  fireEvent.change(within(form).getByLabelText("Offline download allowed"), {
    target: { value: "false" },
  })
  fireEvent.change(within(form).getByLabelText("Printing allowed"), {
    target: { value: "true" },
  })
  fireEvent.change(within(form).getByLabelText("Copy quota"), { target: { value: "5" } })
  fireEvent.change(within(form).getByLabelText("Embargo start date"), {
    target: { value: "2026-01-01" },
  })
  fireEvent.change(within(form).getByLabelText("Subscription expiry date"), {
    target: { value: "2027-01-01" },
  })
  fireEvent.change(within(form).getByLabelText("Screen-reader ready"), {
    target: { value: "true" },
  })
  fireEvent.change(within(form).getByLabelText("Alt text present"), {
    target: { value: "false" },
  })
  fireEvent.change(within(form).getByLabelText("Tagged PDF"), {
    target: { value: "true" },
  })
  fireEvent.change(within(form).getByLabelText("WCAG level"), { target: { value: "AA" } })
  fireEvent.change(within(form).getByLabelText("Cover image reference"), {
    target: { value: "catalogue/covers/7.jpg" },
  })

  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  await waitFor(() => expect(createResource).toHaveBeenCalled())
  const payload = (createResource as jest.Mock).mock.calls[0][0]
  expect(payload).toEqual(
    expect.objectContaining({
      subtitle: "A field study",
      creators: [
        expect.objectContaining({ name: "Chaltu Bekele", role: "author" }),
        expect.objectContaining({
          name: "Dawit Alemu",
          role: "editor",
          affiliation: "ILMDAS",
          authority_record: "AUTH-0001",
        }),
      ],
      e_isbn: "9789994412345",
      doi: "10.1000/ilmdas.ebook.007",
      oclc_number: "1234567890",
      edition_statement: "2nd ed.",
      lcsh_headings: ["Water supply -- Ethiopia", "Rural development"],
      mesh_headings: ["Water Supply"],
      ddc_classification: "628.1",
      lc_call_number: "TD319.E8 B45 2024",
      summary: "A field study of rural water systems.",
      table_of_contents: "1. Introduction\n2. Field sites",
      related_print_record: 41,
      license_statement: "Creative Commons Attribution 4.0",
      creative_commons_uri: "https://creativecommons.org/licenses/by/4.0/",
      vendor_contract_id: "CONTRACT-9",
      concurrent_user_limit: 3,
      loan_period_days: 14,
      drm_enabled: true,
      offline_download_allowed: false,
      printing_allowed: true,
      copy_quota: 5,
      embargo_start_date: "2026-01-01",
      subscription_expiry_date: "2027-01-01",
      screen_reader_ready: true,
      has_alt_text: false,
      tagged_pdf: true,
      wcag_level: "AA",
      cover_image_reference: "catalogue/covers/7.jpg",
    })
  )
}, 60000)

test("editing a legacy e-book without the new required metadata still saves", async () => {
  const legacy: Resource = {
    ...resource,
    creator: "",
    creators: [],
    language: "",
    language_label: "",
    publisher: "",
    publication_year: null,
    acquisition_model: "",
    acquisition_model_label: "",
    file_format: "",
    file_format_label: "",
    access_scope: "",
    access_scope_label: "",
    has_file: false,
    file_name: "",
    file_mime: "",
    file_size: null,
    file_sha256: "",
    pages: null,
    reflowable: null,
    scan_status: "",
    scan_status_label: "",
    ocr_status: "",
    fulltext_index_status: "",
    storage_object_key: "",
  }
  ;(fetchResources as jest.Mock).mockResolvedValue([legacy])
  ;(fetchResource as jest.Mock).mockResolvedValue(legacy)
  ;(updateResource as jest.Mock).mockResolvedValue({ ...legacy, title: "Renamed legacy e-book" })
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit resource" })
  expect(within(form).getByLabelText(/^Title/)).toHaveValue("Rural water systems in Ethiopia")
  fireEvent.change(within(form).getByLabelText(/^Title/), {
    target: { value: "Renamed legacy e-book" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  await waitFor(() => expect(updateResource).toHaveBeenCalled())
  expect((updateResource as jest.Mock).mock.calls[0][1]).toEqual(
    expect.objectContaining({ title: "Renamed legacy e-book" })
  )
  expect(screen.queryByText(/Add at least one creator for an e-book/)).not.toBeInTheDocument()
  expect(screen.queryByText(/Enter the publisher/)).not.toBeInTheDocument()
})

test("system-generated file metadata is shown read-only for a stored e-book file", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit resource" })
  const card = within(screen.getByRole("region", { name: "Cover and digital files" }))
  const metadata = await card.findByTestId("system-file-metadata")

  expect(within(metadata).getByText("water.pdf · application/pdf")).toBeInTheDocument()
  expect(within(metadata).getByText("2.0 MB")).toBeInTheDocument()
  expect(within(metadata).getByText("ab".repeat(32))).toBeInTheDocument()
  expect(within(metadata).getByText("240")).toBeInTheDocument()
  expect(within(metadata).getByText("No")).toBeInTheDocument()
  expect(within(metadata).getByText("Scan clean")).toBeInTheDocument()
  expect(within(metadata).getByText("Approved for search")).toBeInTheDocument()
  expect(within(metadata).getByText("Indexed for search")).toBeInTheDocument()
  expect(within(metadata).getByText("catalogue/7/water.pdf")).toBeInTheDocument()

  const storageKey = within(form).getByLabelText(/Storage object key/)
  expect(storageKey).toHaveAttribute("readonly")
  expect(storageKey).toHaveValue("catalogue/7/water.pdf")
  expect(within(metadata).getByText("SHA-256 checksum").tagName).toBe("DT")
  expect(within(metadata).getByText("File size").tagName).toBe("DT")
  expect(within(metadata).getByText("Pages").tagName).toBe("DT")
  expect(metadata.querySelector("input, textarea")).toBeNull()
})

test("new bibliographic, discovery and internal fields are saved", async () => {
  ;(createResource as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fillRequired(form)
  fireEvent.change(within(form).getByLabelText("Place of publication"), {
    target: { value: "Finfinne" },
  })
  fireEvent.change(within(form).getByLabelText("Series name"), {
    target: { value: "Oromia Studies" },
  })
  fireEvent.change(within(form).getByLabelText("Series volume"), { target: { value: "4" } })
  fireEvent.change(within(form).getByLabelText("Target audience"), {
    target: { value: "Undergraduate students" },
  })
  fireEvent.change(within(form).getByLabelText("Reading level"), {
    target: { value: "Introductory" },
  })
  fireEvent.change(within(form).getByLabelText(/^Free-text tags/), {
    target: { value: "Oromo history\nGadaa" },
  })
  fireEvent.change(within(form).getByLabelText("Internal accession number"), {
    target: { value: "ACC-2024-0187" },
  })
  fireEvent.change(within(form).getByLabelText("Collection / department"), {
    target: { value: "Oromia Studies collection" },
  })
  fireEvent.change(within(form).getByLabelText("Acquisition source"), {
    target: { value: "IQQO Press (vendor)" },
  })
  fireEvent.change(within(form).getByLabelText(/^Acquisition cost/), {
    target: { value: "1250.50" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))

  await waitFor(() =>
    expect(createResource).toHaveBeenCalledWith(
      expect.objectContaining({
        place_of_publication: "Finfinne",
        series_name: "Oromia Studies",
        series_volume: "4",
        target_audience: "Undergraduate students",
        reading_level: "Introductory",
        tags: ["Oromo history", "Gadaa"],
        accession_number: "ACC-2024-0187",
        collection: "Oromia Studies collection",
        acquisition_source: "IQQO Press (vendor)",
        acquisition_cost: "1250.50",
      })
    )
  )
}, 20_000)

test("acquisition cost rejects invalid values before saving", async () => {
  render(<ResourceRegistry />)
  const form = await screen.findByRole("form", { name: "New resource" })
  fillRequired(form)
  fireEvent.change(within(form).getByLabelText(/^Acquisition cost/), {
    target: { value: "-5" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Save resource" }))
  expect(await within(form).findByText(/Enter a cost as a non-negative number/)).toBeInTheDocument()
  expect(createResource).not.toHaveBeenCalled()
})

test("e-books default ownership to licensed digital", async () => {
  render(<ResourceRegistry />)
  const form = await screen.findByRole("form", { name: "New resource" })
  fireEvent.change(within(form).getByLabelText(/^Resource type/), {
    target: { value: "ebook" },
  })
  expect(within(form).getByRole("combobox", { name: /^Ownership/ })).toHaveValue("licensed_digital")
}, 20_000)

test("description, summary and access fields explain their different purposes", async () => {
  render(<ResourceRegistry />)
  const form = await screen.findByRole("form", { name: "New resource" })
  fireEvent.change(within(form).getByLabelText(/^Resource type/), {
    target: { value: "ebook" },
  })

  expect(within(form).getByLabelText(/^Description/)).toBeInTheDocument()
  expect(within(form).getByText(/Short public blurb shown on the record page/)).toBeInTheDocument()
  expect(within(form).getByLabelText(/^Summary \(abstract/)).toBeInTheDocument()
  expect(within(form).getByText(/longer abstract used in search and indexing/)).toBeInTheDocument()
  expect(within(form).getByText(/Access level is the catalogue tier/)).toBeInTheDocument()
  expect(
    within(form).getByText(/Access scope is the e-book licence\/permission setting/)
  ).toBeInTheDocument()
}, 20_000)

test("record status is visible in the form and workflow actions update it", async () => {
  const pending: Resource = {
    ...resource,
    status: "pending_review",
    status_label: "Pending review",
  }
  const archived: Resource = {
    ...resource,
    status: "archived",
    status_label: "Archived",
  }
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(submitReviewResource as jest.Mock).mockResolvedValue(pending)
  ;(archiveResource as jest.Mock).mockResolvedValue(archived)
  ;(restoreResource as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  expect(await screen.findByTestId("form-record-status")).toHaveTextContent("Draft")
  fireEvent.click(screen.getByRole("button", { name: "Submit for review" }))
  await waitFor(() => expect(submitReviewResource).toHaveBeenCalledWith(7))
  expect(await screen.findByTestId("form-record-status")).toHaveTextContent("Pending review")

  ;(fetchResource as jest.Mock).mockResolvedValue(pending)
  fireEvent.click(screen.getByRole("button", { name: "Archive record" }))
  await waitFor(() => expect(archiveResource).toHaveBeenCalledWith(7))
  expect(await screen.findByTestId("form-record-status")).toHaveTextContent("Archived")
  expect(screen.queryByRole("button", { name: "Publish record" })).not.toBeInTheDocument()

  ;(fetchResource as jest.Mock).mockResolvedValue(archived)
  fireEvent.click(screen.getByRole("button", { name: "Restore to draft" }))
  await waitFor(() => expect(restoreResource).toHaveBeenCalledWith(7))
  expect(await screen.findByTestId("form-record-status")).toHaveTextContent("Draft")
}, 20_000)

test("automatically converts Gregorian publication date into Ethiopian calendar label", async () => {
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  const gcInput = within(form).getByLabelText(/^Publication date/)
  const ecInput = within(form).getByLabelText(/^Original calendar label/)

  fireEvent.change(gcInput, { target: { value: "2020-01-03" } })
  expect(ecInput).toHaveValue("2012-04-24 EC")

  fireEvent.change(gcInput, { target: { value: "2024-09-11" } })
  expect(ecInput).toHaveValue("2017-01-01 EC")

  // Manual edits to the EC field are preserved on subsequent GC edits.
  fireEvent.change(ecInput, { target: { value: "2017 Meskerem 1" } })
  fireEvent.change(gcInput, { target: { value: "2024-05" } })
  expect(ecInput).toHaveValue("2017 Meskerem 1")
})

test("deduplicates language options in the Language dropdown", async () => {
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  const languageSelect = within(form).getByLabelText(/^Language/)
  const labels = Array.from(languageSelect.querySelectorAll("option")).map(
    (option) => option.textContent
  )

  expect(labels).toEqual(["Select a language", "Afaan Oromoo", "English", "Amharic"])
})

test("deduplicates resource type options in the Resource type dropdown", async () => {
  ;(fetchCatalogueMetadata as jest.Mock).mockResolvedValueOnce({
    ...DEFAULT_METADATA,
    resource_type_options: [
      ...DEFAULT_METADATA.resource_type_options!,
      {
        value: "book_dup",
        label: "Book",
        code: "book_dup",
        name: "Book",
        is_physical: true,
        is_digital: false,
        allowed_formats: [],
        default_access_level: "public",
        active: true,
        sort_order: 99,
      },
    ],
  })
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  const typeSelect = within(form).getByLabelText(/^Resource type/)
  const bookOptions = Array.from(typeSelect.querySelectorAll("option")).filter((option) =>
    option.textContent?.startsWith("Book (")
  )

  expect(bookOptions).toHaveLength(1)
})
