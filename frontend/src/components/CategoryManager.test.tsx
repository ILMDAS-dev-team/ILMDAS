import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { CategoryManager } from "@/components/CategoryManager"

jest.mock("@/lib/catalogue", () => ({
  ...jest.requireActual("@/lib/catalogue"),
  fetchManagedCategories: jest.fn(),
  createManagedCategory: jest.fn(),
  updateManagedCategory: jest.fn(),
}))

import {
  createManagedCategory,
  fetchManagedCategories,
  updateManagedCategory,
} from "@/lib/catalogue"

const HISTORY = {
  id: 1,
  code: "history",
  name: "History",
  ddc_reference: "900",
  parent: null,
  active: true,
  sort_order: 1,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
}

beforeEach(() => {
  jest.clearAllMocks()
  ;(fetchManagedCategories as jest.Mock).mockResolvedValue([HISTORY])
})

test("lists configured categories and creates a new category", async () => {
  const onChanged = jest.fn()
  const onClose = jest.fn()
  ;(createManagedCategory as jest.Mock).mockResolvedValue({
    ...HISTORY,
    id: 2,
    code: "oromo_literature",
    name: "Oromo Literature",
  })

  render(<CategoryManager onChanged={onChanged} onClose={onClose} />)

  const list = await screen.findByRole("list", { name: "Configured categories" })
  expect(within(list).getByText("History")).toBeInTheDocument()

  fireEvent.change(screen.getByLabelText(/Category name/), {
    target: { value: "Oromo Literature" },
  })
  expect(screen.getByLabelText(/System code/)).toHaveValue("oromo_literature")

  // Colliding category name receives a unique suffix automatically.
  fireEvent.change(screen.getByLabelText(/Category name/), {
    target: { value: "History" },
  })
  expect(screen.getByLabelText(/System code/)).toHaveValue("history_2")

  fireEvent.change(screen.getByLabelText(/Category name/), {
    target: { value: "Oromo Literature" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Add category" }))

  await waitFor(() =>
    expect(createManagedCategory).toHaveBeenCalledWith(
      expect.objectContaining({
        code: "oromo_literature",
        name: "Oromo Literature",
        active: true,
      })
    )
  )
  expect(onChanged).toHaveBeenCalled()
})

test("retires an active category", async () => {
  const onChanged = jest.fn()
  ;(updateManagedCategory as jest.Mock).mockResolvedValue({ ...HISTORY, active: false })

  render(<CategoryManager onChanged={onChanged} onClose={jest.fn()} />)

  fireEvent.click(await screen.findByRole("button", { name: "Retire" }))

  await waitFor(() => expect(updateManagedCategory).toHaveBeenCalledWith(1, { active: false }))
  expect(onChanged).toHaveBeenCalled()
})
