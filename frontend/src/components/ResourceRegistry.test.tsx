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
  updateResource: jest.fn(),
  publishResource: jest.fn(),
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
  createResource,
  fetchCatalogueMetadata,
  fetchResource,
  fetchResources,
  publishResource,
  removeResourceAsset,
  retryResourceIndex,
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
  access_level: "public",
  access_level_label: "Public",
  description: "",
  has_cover: false,
  has_file: false,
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

function fillRequired(form: HTMLElement) {
  fireEvent.change(within(form).getByLabelText(/^Title/), {
    target: { value: "Rural water systems in Ethiopia" },
  })
  fireEvent.change(within(form).getByLabelText(/^Resource type/), {
    target: { value: "ebook" },
  })
}

test("creates a resource and shows the generated identifier", async () => {
  ;(createResource as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fillRequired(form)
  fireEvent.change(within(form).getByLabelText(/^Creator/), {
    target: { value: "Chaltu Bekele" },
  })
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
        resource_type: "ebook",
        publication_date: "2024-05",
        access_level: "member",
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
