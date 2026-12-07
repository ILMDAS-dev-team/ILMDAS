import {
  changePassword,
  confirmPasswordReset,
  PasswordResetError,
  requestPasswordReset,
} from "@/lib/passwordReset"

const ensureCsrfCookie = jest.fn()
const apiFetch = jest.fn()

jest.mock("@/lib/api", () => ({
  ...jest.requireActual("@/lib/api"),
  ensureCsrfCookie: (...args: unknown[]) => ensureCsrfCookie(...args),
  apiFetch: (...args: unknown[]) => apiFetch(...args),
}))

beforeEach(() => {
  ensureCsrfCookie.mockReset()
  apiFetch.mockReset()
  ensureCsrfCookie.mockResolvedValue("csrf-token")
})

test("requests a reset with the trimmed address and CSRF token", async () => {
  apiFetch.mockResolvedValue({ response: { ok: true, status: 200 } })

  await requestPasswordReset("  chaltu@example.org  ")

  expect(apiFetch).toHaveBeenCalledWith("/api/v1/auth/password-reset/", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": "csrf-token" },
    body: JSON.stringify({ email: "chaltu@example.org" }),
  })
})

test("confirms a reset with the uid, token and new password", async () => {
  apiFetch.mockResolvedValue({ response: { ok: true, status: 200 } })

  await confirmPasswordReset("uid-value", "token-value", "Gadaa-Archive-2026!")

  expect(apiFetch).toHaveBeenCalledWith("/api/v1/auth/password-reset/confirm/", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": "csrf-token" },
    body: JSON.stringify({
      uid: "uid-value",
      token: "token-value",
      new_password: "Gadaa-Archive-2026!", // pragma: allowlist secret
    }),
  })
})

test("changes a known password with both secrets", async () => {
  apiFetch.mockResolvedValue({ response: { ok: true, status: 200 } })

  await changePassword("Irreecha-Lib-2026!", "Gadaa-Archive-2026!")

  expect(apiFetch).toHaveBeenCalledWith("/api/v1/auth/password/change/", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": "csrf-token" },
    body: JSON.stringify({
      current_password: "Irreecha-Lib-2026!", // pragma: allowlist secret
      new_password: "Gadaa-Archive-2026!", // pragma: allowlist secret
    }),
  })
})

test("turns field errors into a typed error with the field message", async () => {
  apiFetch.mockResolvedValue({
    response: {
      ok: false,
      status: 400,
      json: async () => ({
        code: "validation_error",
        message: "The request is not valid.",
        errors: { new_password: ["This password is too short."] },
      }),
    },
  })

  await expect(confirmPasswordReset("uid", "token", "short")).rejects.toMatchObject({
    name: "PasswordResetError",
    status: 400,
    message: "This password is too short.",
    fieldErrors: { new_password: "This password is too short." }, // pragma: allowlist secret
  } satisfies Partial<PasswordResetError>)
})

test("keeps the safe backend message when there are no field errors", async () => {
  apiFetch.mockResolvedValue({
    response: {
      ok: false,
      status: 429,
      json: async () => ({
        code: "rate_limit",
        message: "Too many requests. Try again later.",
      }),
    },
  })

  await expect(requestPasswordReset("chaltu@example.org")).rejects.toMatchObject({
    status: 429,
    message: "Too many requests. Try again later.",
    fieldErrors: {},
  } satisfies Partial<PasswordResetError>)
})
