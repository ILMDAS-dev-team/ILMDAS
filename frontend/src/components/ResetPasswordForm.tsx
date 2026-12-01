"use client"

import { FormEvent, useState } from "react"
import Link from "next/link"
import { PasswordResetError, confirmPasswordReset } from "@/lib/passwordReset"

type FieldErrors = {
  new_password?: string
  confirm_password?: string
  token?: string
  _form?: string
}

// Figma: "Reset-password panel" — public layout, shown after clicking a reset link.
export function ResetPasswordForm({ uid, token }: { uid?: string | null; token?: string | null }) {
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [loading, setLoading] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [message, setMessage] = useState<string | null>(null)

  const incomplete = !uid || !token

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage(null)
    setFieldErrors({})

    if (incomplete) {
      return
    }

    const nextFieldErrors: FieldErrors = {}
    if (!newPassword) {
      nextFieldErrors.new_password = "Enter a new password."
    }
    if (!confirmPassword) {
      nextFieldErrors.confirm_password = "Confirm your new password."
    }
    if (newPassword && confirmPassword && newPassword !== confirmPassword) {
      nextFieldErrors.confirm_password = "The two passwords do not match."
    }
    setFieldErrors(nextFieldErrors)
    if (nextFieldErrors.new_password || nextFieldErrors.confirm_password) {
      return
    }

    setLoading(true)
    try {
      await confirmPasswordReset(uid, token, newPassword)
      setMessage("Your password has been changed")
      setNewPassword("")
      setConfirmPassword("")
    } catch (error) {
      if (error instanceof PasswordResetError) {
        if (error.fieldErrors.token) {
          setFieldErrors({ token: error.fieldErrors.token })
          return
        }
        if (error.fieldErrors.new_password) {
          setFieldErrors({ new_password: error.fieldErrors.new_password })
          return
        }
        setMessage(error.message || "We could not reset the password. Try again.")
        return
      }
      setMessage("We could not reset the password. Try again.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="account-panel">
      <h1>Choose a new password</h1>

      {incomplete ? (
        <>
          <p className="account-note">This reset link is incomplete</p>
          <p className="account-link-button">
            <Link className="link-button" href="/forgot-password">
              Request a new link
            </Link>
          </p>
        </>
      ) : (
        <>
          <p className="account-note">
            Use at least 12 characters. The link is time-limited and works once.
          </p>

          <form className="account-form" onSubmit={onSubmit} noValidate>
            <div className="account-field">
              <label htmlFor="reset-new-password">New password</label>
              <input
                id="reset-new-password"
                name="new_password"
                autoComplete="new-password"
                type="password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                disabled={loading}
                aria-invalid={fieldErrors.new_password ? true : undefined}
                aria-describedby={fieldErrors.new_password ? "reset-new-password-error" : undefined}
              />
              {fieldErrors.new_password ? (
                <p id="reset-new-password-error" className="account-error">
                  {fieldErrors.new_password}
                </p>
              ) : null}
            </div>

            <div className="account-field">
              <label htmlFor="reset-confirm-password">Confirm new password</label>
              <input
                id="reset-confirm-password"
                name="confirm_password"
                autoComplete="new-password"
                type="password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                disabled={loading}
                aria-invalid={fieldErrors.confirm_password ? true : undefined}
                aria-describedby={
                  fieldErrors.confirm_password ? "reset-confirm-password-error" : undefined
                }
              />
              {fieldErrors.confirm_password ? (
                <p id="reset-confirm-password-error" className="account-error">
                  {fieldErrors.confirm_password}
                </p>
              ) : null}
            </div>

            <button
              type="submit"
              className="account-submit"
              disabled={loading || incomplete}
              aria-busy={loading}
            >
              {loading ? "Saving…" : "Set new password"}
            </button>
          </form>

          {fieldErrors.token ? (
            <div className="account-token-error">
              <p className="account-error">{fieldErrors.token}</p>
              <p className="account-link-button">
                <Link className="link-button" href="/forgot-password">
                  Request a new link
                </Link>
              </p>
            </div>
          ) : null}

          {message ? (
            <p className="account-success" role="status">
              <strong>Password updated</strong> {message}
            </p>
          ) : null}

          <p className="account-link-button">
            Remembered your password?{" "}
            <Link className="link-button" href="/login">
              Sign in
            </Link>
          </p>
        </>
      )}
    </section>
  )
}
