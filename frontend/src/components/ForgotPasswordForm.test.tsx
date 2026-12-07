import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { ForgotPasswordForm } from "@/components/ForgotPasswordForm"
import { LanguageProvider } from "@/context/LanguageContext"

jest.mock("@/lib/api", () => ({
  ...jest.requireActual("@/lib/api"),
  ensureCsrfCookie: jest.fn(),
  apiFetch: jest.fn(),
  csrfHeader: jest.fn(),
}))

import { apiFetch, csrfHeader, ensureCsrfCookie } from "@/lib/api"

const mockApiFetch = apiFetch as jest.Mock
const mockEnsureCsrfCookie = ensureCsrfCookie as jest.Mock
const mockCsrfHeader = csrfHeader as jest.Mock

function renderForm() {
  return render(
    <LanguageProvider>
      <ForgotPasswordForm />
    </LanguageProvider>
  )
}

beforeEach(() => {
  mockApiFetch.mockReset()
  mockEnsureCsrfCookie.mockReset()
  mockCsrfHeader.mockReset()
  mockEnsureCsrfCookie.mockResolvedValue("csrf-token")
  mockCsrfHeader.mockReturnValue({ "X-CSRFToken": "csrf-token" })
})

test("asks for an email before calling the API", async () => {
  renderForm()

  fireEvent.click(screen.getByRole("button", { name: "Send reset link" }))

  expect(await screen.findByText("Enter your email address.")).toBeInTheDocument()
  expect(mockApiFetch).not.toHaveBeenCalled()
})

test("sends the address and shows a generic confirmation", async () => {
  mockApiFetch.mockResolvedValue({ response: { ok: true, status: 200 } })
  renderForm()

  fireEvent.change(screen.getByLabelText("Email address"), {
    target: { value: "chaltu@example.org" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Send reset link" }))

  expect(await screen.findByText(/If an account exists for that address/)).toBeInTheDocument()
  expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/auth/password-reset/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": "csrf-token",
    },
    body: JSON.stringify({ email: "chaltu@example.org" }),
  })
  expect(screen.queryByText("chaltu@example.org")).not.toBeInTheDocument()
  expect(screen.queryByRole("alert")).not.toBeInTheDocument()
})

test("shows when no active account uses the address", async () => {
  mockApiFetch.mockResolvedValue({
    response: {
      ok: true,
      status: 200,
      json: async () => ({ account_exists: false }),
    },
  })
  renderForm()

  fireEvent.change(screen.getByLabelText("Email address"), {
    target: { value: "unknown@example.org" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Send reset link" }))

  expect(await screen.findByText("No ILMDAS account uses that email address.")).toBeInTheDocument()
})

test("shows when the account exists but email delivery failed", async () => {
  mockApiFetch.mockResolvedValue({
    response: {
      ok: true,
      status: 200,
      json: async () => ({ account_exists: true, delivery: "failed" }),
    },
  })
  renderForm()

  fireEvent.change(screen.getByLabelText("Email address"), {
    target: { value: "chaltu@example.org" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Send reset link" }))

  expect(
    await screen.findByText(
      "An account exists, but the reset email could not be sent. Check the email delivery settings."
    )
  ).toBeInTheDocument()
})

test("confirms delivery when the account exists and email was sent", async () => {
  mockApiFetch.mockResolvedValue({
    response: {
      ok: true,
      status: 200,
      json: async () => ({ account_exists: true, delivery: "sent" }),
    },
  })
  renderForm()

  fireEvent.change(screen.getByLabelText("Email address"), {
    target: { value: "chaltu@example.org" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Send reset link" }))

  expect(
    await screen.findByText("A reset link has been sent to that email address.")
  ).toBeInTheDocument()
})

test("shows a server field error inline", async () => {
  mockApiFetch.mockResolvedValue({
    response: {
      ok: false,
      status: 400,
      json: async () => ({
        code: "validation_error",
        errors: { email: ["Enter a valid email address."] },
      }),
    },
  })
  renderForm()

  fireEvent.change(screen.getByLabelText("Email address"), {
    target: { value: "chaltu@example.org" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Send reset link" }))

  expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument()
  expect(screen.queryByRole("alert")).not.toBeInTheDocument()
})

test("disables the button while the request is in flight", async () => {
  let resolveRequest: (value: unknown) => void = () => undefined
  mockApiFetch.mockReturnValue(
    new Promise((resolve) => {
      resolveRequest = resolve
    })
  )
  renderForm()

  fireEvent.change(screen.getByLabelText("Email address"), {
    target: { value: "chaltu@example.org" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Send reset link" }))

  expect(screen.getByRole("button", { name: "Sending…" })).toBeDisabled()
  resolveRequest({ response: { ok: true, status: 200 } })
  await waitFor(() => {
    expect(screen.getByText(/If an account exists for that address/)).toBeInTheDocument()
  })
})
