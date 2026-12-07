"use client"

import { FormEvent, useEffect, useState } from "react"
import { errorMessage } from "@/lib/apiErrors"
import { resendVerification } from "@/lib/registration"

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/**
 * Ask for a new activation link for a self-registered account (ILMDAS-552).
 *
 * Shown on the sign-in page so someone who left the "Check your email" screen can
 * still activate their account. The API answers the same way whether or not a
 * pending account uses the address, so this never reveals which emails are registered.
 */
type Props = {
  /** Opens the form, filled with this email, e.g. after sign-in finds the account not activated. */
  prefillEmail?: string | null
}

export function ResendVerificationForm({ prefillEmail = null }: Props) {
  const [open, setOpen] = useState(prefillEmail !== null)
  const [email, setEmail] = useState(prefillEmail ?? "")

  useEffect(() => {
    if (prefillEmail === null) return
    setOpen(true)
    if (prefillEmail) setEmail(prefillEmail)
  }, [prefillEmail])
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage(null)
    setError(null)
    const trimmed = email.trim()
    if (!EMAIL_PATTERN.test(trimmed)) {
      setFieldError("Enter the email address you registered with.")
      return
    }
    setFieldError(null)
    setSending(true)
    try {
      const { detail } = await resendVerification(trimmed)
      setMessage(detail)
    } catch (caught) {
      setError(errorMessage(caught, "No new link could be sent. Try again later."))
    } finally {
      setSending(false)
    }
  }

  if (!open) {
    return (
      <p className="login-footer">
        <span>Didn&apos;t get the activation email?</span>
        <button type="button" className="login-link-button" onClick={() => setOpen(true)}>
          Send a new link
        </button>
      </p>
    )
  }

  return (
    <form
      className="login-form resend-verification"
      onSubmit={onSubmit}
      noValidate
      aria-labelledby="resend-verification-title"
    >
      <h2 id="resend-verification-title" className="resend-verification-title">
        Send a new activation link
      </h2>
      <div className="login-field">
        <label htmlFor="resend-email">Email you registered with</label>
        <input
          id="resend-email"
          name="email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          disabled={sending}
          aria-invalid={fieldError ? true : undefined}
          aria-describedby={fieldError ? "resend-email-error" : undefined}
        />
        {fieldError ? (
          <p id="resend-email-error" className="login-error">
            {fieldError}
          </p>
        ) : null}
      </div>
      {message ? (
        <p className="login-subtitle" role="status">
          {message}
        </p>
      ) : null}
      {error ? (
        <p className="login-error" role="alert">
          {error}
        </p>
      ) : null}
      <button type="submit" className="login-submit" disabled={sending} aria-busy={sending}>
        {sending ? "Sending…" : "Send activation link"}
      </button>
    </form>
  )
}
