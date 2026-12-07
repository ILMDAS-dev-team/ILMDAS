import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { ChangePasswordForm } from "@/components/ChangePasswordForm"
import { PasswordResetError } from "@/lib/passwordReset"

jest.mock("@/lib/passwordReset", () => ({
  ...jest.requireActual("@/lib/passwordReset"),
  changePassword: jest.fn(),
}))

import { changePassword } from "@/lib/passwordReset"

const change = changePassword as jest.Mock
const CURRENT = "Irreecha-Lib-2026!" // pragma: allowlist secret
const NEW_PASSWORD = "Gadaa-Archive-2026!" // pragma: allowlist secret

beforeEach(() => change.mockReset())

function fill(current = CURRENT, next = NEW_PASSWORD, confirmation = NEW_PASSWORD) {
  fireEvent.change(screen.getByLabelText("Current password"), { target: { value: current } })
  fireEvent.change(screen.getByLabelText("New password"), { target: { value: next } })
  fireEvent.change(screen.getByLabelText("Confirm new password"), {
    target: { value: confirmation },
  })
}

test("shows inline errors and does not call the API when fields are empty", async () => {
  render(<ChangePasswordForm />)

  fireEvent.click(screen.getByRole("button", { name: "Change password" }))

  expect(await screen.findByText("Enter your current password.")).toBeInTheDocument()
  expect(screen.getByText("Enter a new password.")).toBeInTheDocument()
  expect(screen.getByText("Confirm your new password.")).toBeInTheDocument()
  expect(change).not.toHaveBeenCalled()
})

test("does not submit when the new passwords do not match", async () => {
  render(<ChangePasswordForm />)

  fill(CURRENT, NEW_PASSWORD, "different-password")
  fireEvent.click(screen.getByRole("button", { name: "Change password" }))

  expect(await screen.findByText("The two passwords do not match.")).toBeInTheDocument()
  expect(change).not.toHaveBeenCalled()
})

test("shows a wrong current-password error inline", async () => {
  change.mockRejectedValue(
    new PasswordResetError("Current password is not correct.", 400, {
      current_password: "Current password is not correct.", // pragma: allowlist secret
    })
  )
  render(<ChangePasswordForm />)

  fill()
  fireEvent.click(screen.getByRole("button", { name: "Change password" }))

  expect(await screen.findByText("Current password is not correct.")).toBeInTheDocument()
  expect(screen.queryByRole("alert")).not.toBeInTheDocument()
})

test("shows a non-field error as an alert instead of a success message", async () => {
  change.mockRejectedValue(
    new PasswordResetError("Too many attempts. Wait a few minutes and try again.", 429)
  )
  render(<ChangePasswordForm />)

  fill()
  fireEvent.click(screen.getByRole("button", { name: "Change password" }))

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Too many attempts. Wait a few minutes and try again."
  )
  expect(screen.queryByRole("status")).not.toBeInTheDocument()
})

test("confirms success without echoing the password", async () => {
  change.mockResolvedValue(undefined)
  render(<ChangePasswordForm />)

  fill()
  fireEvent.click(screen.getByRole("button", { name: "Change password" }))

  expect(await screen.findByRole("status")).toHaveTextContent("Your password has been changed")
  expect(change).toHaveBeenCalledWith(CURRENT, NEW_PASSWORD)
  expect(screen.queryByText(NEW_PASSWORD)).not.toBeInTheDocument()
  expect(screen.getByLabelText("Current password")).toHaveValue("")
})

test("disables the button while saving", async () => {
  let resolveRequest: (value: unknown) => void = () => undefined
  change.mockReturnValue(
    new Promise<unknown>((resolve) => {
      resolveRequest = resolve
    })
  )
  render(<ChangePasswordForm />)

  fill()
  fireEvent.click(screen.getByRole("button", { name: "Change password" }))

  expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled()
  resolveRequest(undefined)
  await waitFor(() => {
    expect(screen.getByRole("status")).toBeInTheDocument()
  })
})
