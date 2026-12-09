import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { ArchiveReview } from "@/components/ArchiveReview"
import { ArchiveWorkspace } from "@/components/ArchiveWorkspace"
import { LanguageProvider } from "@/context/LanguageContext"
import type { DigitalObject } from "@/lib/archive"

jest.mock("next/navigation", () => ({ useRouter: () => ({ push: jest.fn() }) }))

jest.mock("@/lib/archive", () => ({
  ...jest.requireActual("@/lib/archive"),
  fetchWorkspace: jest.fn(),
  fetchObject: jest.fn(),
  saveTranscript: jest.fn(),
  approveTranscript: jest.fn(),
  checkFixity: jest.fn(),
  updateObject: jest.fn(),
}))

let roles: string[] = ["digital_archivist"]
jest.mock("@/context/AuthContext", () => ({
  useOptionalAuth: () => ({
    user: { id: 1, username: "archivist", email: "", roles: [] },
    hasRole: (role: string) => roles.includes(role),
  }),
}))

import {
  approveTranscript,
  checkFixity,
  fetchObject,
  fetchWorkspace,
  saveTranscript,
} from "@/lib/archive"

function object(overrides: Partial<DigitalObject> = {}): DigitalObject {
  return {
    id: 5,
    identifier: "DO-000005",
    resource: 27,
    resource_identifier: "DEMO-0027",
    resource_title: "Letter from Finfinne",
    kind: "image",
    kind_label: "Image",
    role: "access",
    role_label: "Access copy",
    label: "",
    sequence: 0,
    file_name: "letter.png",
    mime: "image/png",
    size: 2048,
    sha256: "a".repeat(64),
    uploaded_at: "2026-12-01T10:00:00Z",
    status: "complete",
    status_label: "Complete",
    failure_reason: "",
    duration_seconds: null,
    pages: null,
    width: null,
    height: null,
    access_level: "",
    effective_access_level: "public",
    rights_statement: "",
    attribution: "",
    source_url: "",
    watermark_required: false,
    ocr_status: "none",
    ocr_status_label: "No text",
    transcript: "",
    ocr_reviewed_at: null,
    ocr_reviewed_by_name: "",
    fixity_ok: null,
    fixity_checked_at: null,
    is_deliverable: true,
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  }
}

function renderWith(node: React.ReactNode) {
  return render(<LanguageProvider>{node}</LanguageProvider>)
}

beforeEach(() => {
  jest.clearAllMocks()
  roles = ["digital_archivist"]
})

test("lists objects with their states, failed ones with a reason and Retry", async () => {
  ;(fetchWorkspace as jest.Mock).mockResolvedValue({
    count: 2,
    page: 1,
    total_pages: 1,
    results: [
      object({ ocr_status: "pending", ocr_status_label: "Pending review", fixity_ok: true }),
      object({
        id: 6,
        identifier: "DO-000006",
        status: "failed",
        status_label: "Failed",
        failure_reason: "The checksum did not match.",
        sha256: "",
      }),
    ],
  })
  renderWith(<ArchiveWorkspace />)

  const table = await screen.findByRole("table")
  expect(within(table).getByText("Pending review")).toBeInTheDocument()
  expect(within(table).getByText("Checksum verified")).toBeInTheDocument()
  expect(within(table).getByText("The checksum did not match.")).toBeInTheDocument()
  expect(within(table).getByRole("link", { name: "Retry" })).toHaveAttribute(
    "href",
    "/staff/archive/6#upload"
  )
  expect(screen.getByRole("button", { name: /Register and upload/ })).toBeInTheDocument()

  fireEvent.change(screen.getByLabelText("Text"), { target: { value: "pending" } })
  await waitFor(() =>
    expect(fetchWorkspace).toHaveBeenLastCalledWith({ page: 1, ocr_status: "pending" })
  )
})

test("a librarian sees the list but cannot register or retry", async () => {
  roles = ["librarian"]
  ;(fetchWorkspace as jest.Mock).mockResolvedValue({
    count: 1,
    page: 1,
    total_pages: 1,
    results: [object({ status: "failed", status_label: "Failed", failure_reason: "Bad" })],
  })
  renderWith(<ArchiveWorkspace />)
  await screen.findByRole("table")
  expect(screen.queryByRole("link", { name: "Retry" })).not.toBeInTheDocument()
  expect(screen.queryByRole("button", { name: /Register and upload/ })).not.toBeInTheDocument()
})

test("review: save text, approve it for search, and check the file", async () => {
  ;(fetchObject as jest.Mock).mockResolvedValue(object())
  ;(saveTranscript as jest.Mock).mockResolvedValue(
    object({ ocr_status: "pending", ocr_status_label: "Pending review", transcript: "Text" })
  )
  ;(approveTranscript as jest.Mock).mockResolvedValue(
    object({
      ocr_status: "approved",
      ocr_status_label: "Approved for search",
      transcript: "Text",
      ocr_reviewed_at: "2026-12-09T10:00:00Z",
      ocr_reviewed_by_name: "Archivist",
    })
  )
  ;(checkFixity as jest.Mock).mockResolvedValue(
    object({ fixity_ok: false, fixity_checked_at: "2026-12-09T10:00:00Z" })
  )
  renderWith(<ArchiveReview id={5} />)

  expect(
    await screen.findByRole("heading", { level: 1, name: "Letter from Finfinne" })
  ).toBeInTheDocument()
  expect(screen.getByRole("img")).toHaveAttribute(
    "src",
    expect.stringContaining("/archive/objects/5/content/")
  )
  const approve = screen.getByRole("button", { name: "Approve for search" })
  expect(approve).toBeDisabled()

  fireEvent.change(screen.getByLabelText("Text"), { target: { value: "Text" } })
  fireEvent.click(screen.getByRole("button", { name: "Save text" }))
  expect(await screen.findByText("Saved. It is pending review.")).toBeInTheDocument()
  expect(saveTranscript).toHaveBeenCalledWith(5, "Text")

  fireEvent.click(screen.getByRole("button", { name: "Approve for search" }))
  expect(await screen.findByText(/Approved by Archivist/)).toBeInTheDocument()

  fireEvent.click(screen.getByRole("button", { name: "Check now" }))
  expect(await screen.findByText("Mismatch")).toBeInTheDocument()
  expect(screen.getByText(/no longer matches its checksum/)).toBeInTheDocument()
})

test("review: the watermark shows on flagged scans, and librarians only read", async () => {
  roles = ["librarian"]
  ;(fetchObject as jest.Mock).mockResolvedValue(object({ watermark_required: true }))
  renderWith(<ArchiveReview id={5} />)
  expect(await screen.findByTestId("watermark")).toHaveTextContent(/IQQO · archivist ·/)
  expect(screen.queryByRole("button", { name: "Check now" })).not.toBeInTheDocument()
  expect(screen.queryByRole("button", { name: "Approve for search" })).not.toBeInTheDocument()
  expect(screen.getByLabelText("Text")).toHaveAttribute("readonly")
})

test("review: a staff-only file shows Staff only in its access setting", async () => {
  ;(fetchObject as jest.Mock).mockResolvedValue(object({ access_level: "staff" }))
  renderWith(<ArchiveReview id={5} />)
  const access = await screen.findByLabelText(/Access/)
  expect(access).toHaveValue("staff")
  expect(screen.getByRole("option", { name: "Staff only" })).toBeInTheDocument()
})
