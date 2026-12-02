import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { ResourceRegistry } from "./ResourceRegistry"
import { ApiRequestError } from "@/lib/apiErrors"
import type { Resource } from "@/lib/catalogue"

jest.mock("@/lib/catalogue", () => ({
  ...jest.requireActual("@/lib/catalogue"),
  fetchResources: jest.fn(),
  fetchResource: jest.fn(),
  createResource: jest.fn(),
  updateResource: jest.fn(),
}))

import { createResource, fetchResource, fetchResources, updateResource } from "@/lib/catalogue"

const resource: Resource = {
  id: 7,
  identifier: "RES-abc123",
  title: "Rural water systems in Ethiopia",
  creator: "Chaltu Bekele",
  resource_type: "ebook",
  resource_type_label: "E-book",
  publication_date: "2024-05-01",
  language: "en",
  ownership: "IQQO collection",
  category: "Water and sanitation",
  access_level: "public",
  access_level_label: "Public",
  created_by: 1,
  created_at: "2026-12-01T09:00:00Z",
  updated_at: "2026-12-01T09:00:00Z",
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchResources as jest.Mock).mockResolvedValue([])
})

function fillRequired(form: HTMLElement) {
  fireEvent.change(within(form).getByLabelText("Title"), {
    target: { value: "Rural water systems in Ethiopia" },
  })
  fireEvent.change(within(form).getByLabelText("Resource type"), {
    target: { value: "ebook" },
  })
}

test("creates a resource and shows the generated identifier", async () => {
  ;(createResource as jest.Mock).mockResolvedValue(resource)
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fillRequired(form)
  fireEvent.change(within(form).getByLabelText("Creator"), {
    target: { value: "Chaltu Bekele" },
  })
  fireEvent.click(within(form).getByRole("button", { name: "Create resource" }))

  await waitFor(() =>
    expect(createResource).toHaveBeenCalledWith(
      expect.objectContaining({
        title: "Rural water systems in Ethiopia",
        creator: "Chaltu Bekele",
        resource_type: "ebook",
        access_level: "public",
      })
    )
  )
  const payload = (createResource as jest.Mock).mock.calls[0][0]
  expect(payload).not.toHaveProperty("identifier")
  expect(await screen.findByRole("status")).toHaveTextContent("RES-abc123")
  expect(screen.getByRole("status")).toHaveTextContent("Catalogue record created.")
})

test("required title and resource type show field-level errors", async () => {
  render(<ResourceRegistry />)

  const form = await screen.findByRole("form", { name: "New resource" })
  fireEvent.click(within(form).getByRole("button", { name: "Create resource" }))

  expect(await within(form).findByText("Enter a title.")).toBeInTheDocument()
  expect(within(form).getByText("Choose a resource type.")).toBeInTheDocument()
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
  fireEvent.click(within(form).getByRole("button", { name: "Create resource" }))

  expect(await within(form).findByText("This title is not allowed.")).toBeInTheDocument()
})

test("editing loads the record and saves without changing the identifier", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  ;(updateResource as jest.Mock).mockResolvedValue({ ...resource, title: "Updated title" })
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  await waitFor(() => expect(fetchResource).toHaveBeenCalledWith(7))

  const form = await screen.findByRole("form", { name: "Edit resource" })
  expect(within(form).getByLabelText("Title")).toHaveValue("Rural water systems in Ethiopia")
  expect(within(form).getByText("RES-abc123")).toBeInTheDocument()

  fireEvent.change(within(form).getByLabelText("Title"), {
    target: { value: "Updated title" },
  })
  fireEvent.click(within(form).getByRole("button", { name: "Save resource" }))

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

test("leaving an edited record asks before discarding changes", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  ;(fetchResource as jest.Mock).mockResolvedValue(resource)
  const confirm = jest.spyOn(window, "confirm").mockReturnValue(false)
  render(<ResourceRegistry />)

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }))
  const form = await screen.findByRole("form", { name: "Edit resource" })
  fireEvent.change(within(form).getByLabelText("Title"), { target: { value: "Unsaved title" } })
  fireEvent.click(within(form).getByRole("button", { name: "Cancel" }))

  expect(confirm).toHaveBeenCalled()
  expect(within(form).getByLabelText("Title")).toHaveValue("Unsaved title")

  confirm.mockReturnValue(true)
  fireEvent.click(within(form).getByRole("button", { name: "Cancel" }))

  expect(await screen.findByRole("form", { name: "New resource" })).toBeInTheDocument()
  confirm.mockRestore()
})

test("the list shows the stable identifier and catalogue fields", async () => {
  ;(fetchResources as jest.Mock).mockResolvedValue([resource])
  render(<ResourceRegistry />)

  expect(await screen.findByText("RES-abc123")).toBeInTheDocument()
  const table = screen.getByRole("table")
  expect(within(table).getByText("E-book")).toBeInTheDocument()
  expect(within(table).getByText("Public")).toBeInTheDocument()
  expect(within(table).getByText("Chaltu Bekele")).toBeInTheDocument()
})
