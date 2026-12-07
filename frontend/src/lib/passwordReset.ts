/**
 * Password reset API client and error parsing.
 *
 * Calls the backend reset endpoints and turns field-level validation errors into a
 * typed `PasswordResetError`. Raw tokens and passwords are never logged.
 */

import { apiFetch, ensureCsrfCookie, csrfHeader } from "@/lib/api"

export class PasswordResetError extends Error {
  readonly status: number
  readonly fieldErrors: Record<string, string>

  constructor(message: string, status: number, fieldErrors: Record<string, string> = {}) {
    super(message)
    this.name = "PasswordResetError"
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

async function parseError(response: Response): Promise<PasswordResetError> {
  let message = "We could not start the reset. Try again."
  const fieldErrors: Record<string, string> = {}
  let firstFieldError: string | null = null

  try {
    const body = (await response.json()) as {
      code?: string
      message?: string
      errors?: Record<string, string[]>
    }
    message = body.message ?? message
    if (body.errors) {
      for (const [field, values] of Object.entries(body.errors)) {
        if (Array.isArray(values) && values.length > 0) {
          fieldErrors[field] = values[0]
          firstFieldError = firstFieldError ?? values[0]
        }
      }
    }
    // Surface the actionable field error instead of the generic envelope message.
    if (firstFieldError) {
      message = firstFieldError
    }
  } catch {
    // Non-JSON error response: keep the generic message.
  }

  return new PasswordResetError(message, response.status, fieldErrors)
}

async function postJson(path: string, body: unknown): Promise<void> {
  const csrfToken = await ensureCsrfCookie()
  const { response } = await apiFetch(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...csrfHeader(csrfToken),
    },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    throw await parseError(response)
  }
}

/** Ask for a reset link. Production stays generic; development may reveal existence. */
export async function requestPasswordReset(email: string): Promise<void> {
  await postJson("/api/v1/auth/password-reset/", { email: email.trim() })
}

/** Redeem a one-time reset link and choose a new password. */
export async function confirmPasswordReset(
  uid: string,
  token: string,
  newPassword: string
): Promise<void> {
  await postJson("/api/v1/auth/password-reset/confirm/", {
    uid,
    token,
    new_password: newPassword,
  })
}

/** Change a known password after proving the current one. */
export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  const csrfToken = await ensureCsrfCookie()
  const { response } = await apiFetch("/api/v1/auth/password/change/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...csrfHeader(csrfToken),
    },
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  })
  if (!response.ok) {
    throw await parseError(response)
  }
}
