import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { ResetPasswordForm } from "@/components/ResetPasswordForm"
import { LanguageProvider } from "@/context/LanguageContext"
import { PasswordResetError } from "@/lib/passwordReset"

jest.mock("@/lib/passwordReset", () => ({
  ...jest.requireActual("@/lib/passwordReset"),
  confirmPasswordReset: jest.fn(),
}))

import { confirmPasswordReset } from "@/lib/passwordReset"

const confirmReset = confirmPasswordReset as jest.Mock
const NEW_PASSWORD = "Gadaa-Archive-2026!" // pragma: allowlist secret

beforeEach(() => confirmReset.mockReset())

function renderForm(props: { uid?: string; token?: string } = {}) {
  return render(
    <LanguageProvider>
      <ResetPasswordForm {...props} />
    </LanguageProvider>
  )
}

function fill(password = NEW_PASSWORD, confirmation = NEW_PASSWORD) {
  fireEvent.change(screen.getByLabelText("New password"), { target: { value: password } })
  fireEvent.change(screen.getByLabelText("Confirm new password"), {
    target: { value: confirmation },
  })
}

test("explains an incomplete link without calling the API", () => {
  renderForm()

  expect(screen.getByText("This reset link is incomplete")).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Request a new link" })).toHaveAttribute(
    "href",
    "/forgot-password"
  )
  expect(confirmReset).not.toHaveBeenCalled()
})

test("does not submit when the passwords do not match", async () => {
  renderForm({ uid: "uid-value", token: "token-value" })

  fill(NEW_PASSWORD, "different-password")
  fireEvent.click(screen.getByRole("button", { name: "Set new password" }))

  expect(await screen.findByText("The two passwords do not match.")).toBeInTheDocument()
  expect(confirmReset).not.toHaveBeenCalled()
})

test("submits the token and confirms without echoing the password", async () => {
  confirmReset.mockResolvedValue(undefined)
  renderForm({ uid: "uid-value", token: "token-value" })

  fill()
  fireEvent.click(screen.getByRole("button", { name: "Set new password" }))

  expect(await screen.findByText("Password updated")).toBeInTheDocument()
  expect(confirmReset).toHaveBeenCalledWith("uid-value", "token-value", NEW_PASSWORD)
  expect(screen.getByRole("status")).toHaveTextContent("Your password has been changed")
  expect(screen.queryByText(NEW_PASSWORD)).not.toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login")
})

test("shows an expired-link error with a way to request another", async () => {
  confirmReset.mockRejectedValue(
    new PasswordResetError("This reset link is invalid or has expired.", 400, {
      token: "This reset link is invalid or has expired.",
    })
  )
  renderForm({ uid: "uid-value", token: "token-value" })

  fill()
  fireEvent.click(screen.getByRole("button", { name: "Set new password" }))

  expect(await screen.findByText(/This reset link is invalid or has expired/)).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Request a new link" })).toHaveAttribute(
    "href",
    "/forgot-password"
  )
})

test("removes the reset token from the address bar", () => {
  window.history.replaceState({}, "", "/reset-password?uid=uid-value&token=token-value")

  renderForm({ uid: "uid-value", token: "token-value" })

  expect(window.location.pathname).toBe("/reset-password")
  expect(window.location.search).toBe("")
})

test("disables the button while saving", async () => {
  let resolveRequest: (value: unknown) => void = () => undefined
  confirmReset.mockReturnValue(
    new Promise<unknown>((resolve) => {
      resolveRequest = resolve
    })
  )
  renderForm({ uid: "uid-value", token: "token-value" })

  fill()
  fireEvent.click(screen.getByRole("button", { name: "Set new password" }))

  expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled()
  resolveRequest(undefined)
  await waitFor(() => {
    expect(screen.getByText("Password updated")).toBeInTheDocument()
  })
})
