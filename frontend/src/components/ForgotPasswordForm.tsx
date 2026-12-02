"use client"

import { FormEvent, useState } from "react"
import { apiFetch, csrfHeader, ensureCsrfCookie } from "@/lib/api"
import Link from "next/link"

const GENERIC_RESET_RESPONSE = "If an account exists for that address, a reset link has been sent."
const NO_ACCOUNT_RESPONSE = "No ILMDAS account uses that email address."
const DELIVERY_FAILED_RESPONSE =
  "An account exists, but the reset email could not be sent. Check the email delivery settings."
const RESET_SENT_RESPONSE = "A reset link has been sent to that email address."

type FieldErrors = {
  email?: string
}

type ResetRequestResult = {
  account_exists?: boolean
  delivery?: string
}

// Figma: "Forgot-password panel" — public layout, enumeration-safe.
export function ForgotPasswordForm() {
  const [email, setEmail] = useState("")
  const [loading, setLoading] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [message, setMessage] = useState<string | null>(null)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage(null)
    setFieldErrors({})

    const nextFieldErrors: FieldErrors = {}
    if (!email.trim()) {
      nextFieldErrors.email = "Enter your email address."
    }
    setFieldErrors(nextFieldErrors)
    if (nextFieldErrors.email) {
      return
    }

    setLoading(true)
    try {
      const csrfToken = await ensureCsrfCookie()
      const { response } = await apiFetch("/api/v1/auth/password-reset/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...csrfHeader(csrfToken),
        },
        body: JSON.stringify({ email: email.trim() }),
      })
      if (!response.ok) {
        // Validation error (e.g. bad email format): show inline field error.
        if (response.status === 400) {
          try {
            const body = (await response.json()) as { errors?: Record<string, string[]> }
            const emailError = body.errors?.email?.[0]
            if (emailError) {
              setFieldErrors({ email: emailError })
              return
            }
          } catch {
            // Ignore parse errors; fall through to generic message.
          }
        }
        setMessage("We could not start the reset. Try again.")
        return
      }

      let result: ResetRequestResult = {}
      try {
        result = (await response.json()) as ResetRequestResult
      } catch {
        // Older responses may not expose account details.
      }

      if (result.account_exists === false) {
        setMessage(NO_ACCOUNT_RESPONSE)
      } else if (result.account_exists === true) {
        setMessage(result.delivery === "sent" ? RESET_SENT_RESPONSE : DELIVERY_FAILED_RESPONSE)
      } else {
        setMessage(GENERIC_RESET_RESPONSE)
      }
      setEmail("")
    } catch {
      setMessage("We could not start the reset. Try again.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="account-panel">
      <h1>Reset your password</h1>
      <p className="account-note">
        Enter the email address on your ILMDAS account. We will send a time-limited, single-use
        reset link.
      </p>

      <form className="account-form" onSubmit={onSubmit} noValidate>
        <div className="account-field">
          <label htmlFor="reset-email">Email address</label>
          <input
            id="reset-email"
            name="email"
            autoComplete="email"
            type="email"
            placeholder="e.g. name@library.et"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            disabled={loading}
            aria-invalid={fieldErrors.email ? true : undefined}
            aria-describedby={fieldErrors.email ? "reset-email-error" : undefined}
          />
          {fieldErrors.email ? (
            <p id="reset-email-error" className="account-error">
              {fieldErrors.email}
            </p>
          ) : null}
        </div>

        <button type="submit" className="account-submit" disabled={loading} aria-busy={loading}>
          {loading ? "Sending…" : "Send reset link"}
        </button>
      </form>

      {message ? (
        <p className="account-success" role="status">
          {message}
        </p>
      ) : null}

      <p className="account-link-button">
        Already remember your password?{" "}
        <Link className="link-button" href="/login">
          Sign in
        </Link>
      </p>
    </section>
  )
}
