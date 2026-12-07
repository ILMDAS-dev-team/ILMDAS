import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { ResendVerificationForm } from "@/components/ResendVerificationForm"
import { resendVerification } from "@/lib/registration"

jest.mock("@/lib/registration", () => ({
  resendVerification: jest.fn(),
}))

const resend = resendVerification as jest.Mock

beforeEach(() => {
  resend.mockReset()
})

function openForm() {
  render(<ResendVerificationForm />)
  fireEvent.click(screen.getByRole("button", { name: "Send a new link" }))
}

test("is closed until asked for, then shows an email field", () => {
  render(<ResendVerificationForm />)
  expect(screen.queryByLabelText("Email you registered with")).toBeNull()

  fireEvent.click(screen.getByRole("button", { name: "Send a new link" }))
  expect(screen.getByLabelText("Email you registered with")).toBeInTheDocument()
})

test("sends the trimmed email and shows the API's answer", async () => {
  resend.mockResolvedValue({
    detail: "If a pending account uses this email, a new link has been sent.",
  })
  openForm()
  fireEvent.change(screen.getByLabelText("Email you registered with"), {
    target: { value: "  chaltu@example.org  " },
  })
  fireEvent.click(screen.getByRole("button", { name: "Send activation link" }))

  expect(await screen.findByRole("status")).toHaveTextContent(
    "If a pending account uses this email, a new link has been sent."
  )
  expect(resend).toHaveBeenCalledWith("chaltu@example.org")
})

test("asks for a valid email without calling the API", () => {
  openForm()
  fireEvent.change(screen.getByLabelText("Email you registered with"), {
    target: { value: "not-an-email" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Send activation link" }))

  expect(screen.getByText("Enter the email address you registered with.")).toBeInTheDocument()
  expect(resend).not.toHaveBeenCalled()
})

test("shows an error when no link could be sent", async () => {
  resend.mockRejectedValue(new Error("network"))
  openForm()
  fireEvent.change(screen.getByLabelText("Email you registered with"), {
    target: { value: "chaltu@example.org" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Send activation link" }))

  expect(await screen.findByRole("alert")).toBeInTheDocument()
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Send activation link" })).not.toBeDisabled()
  )
})
