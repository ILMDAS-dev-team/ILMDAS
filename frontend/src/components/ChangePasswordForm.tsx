"use client"

import { FormEvent, useState } from "react"
import { PasswordResetError, changePassword } from "@/lib/passwordReset"

type FieldErrors = {
  current_password?: string
  new_password?: string
  confirm_password?: string
  _form?: string
}

// Figma: "Profile password-change panel" — authenticated settings page.
export function ChangePasswordForm() {
  const [currentPassword, setCurrentPassword] = useState("")
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [loading, setLoading] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [message, setMessage] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage(null)
    setSuccess(false)
    setFieldErrors({})

    const nextFieldErrors: FieldErrors = {}
    if (!currentPassword) {
      nextFieldErrors.current_password = "Enter your current password." // pragma: allowlist secret
    }
    if (!newPassword) {
      nextFieldErrors.new_password = "Enter a new password." // pragma: allowlist secret
    }
    if (!confirmPassword) {
      nextFieldErrors.confirm_password = "Confirm your new password." // pragma: allowlist secret
    }
    if (newPassword && confirmPassword && newPassword !== confirmPassword) {
      nextFieldErrors.confirm_password = "The two passwords do not match." // pragma: allowlist secret
    }
    setFieldErrors(nextFieldErrors)
    if (
      nextFieldErrors.current_password ||
      nextFieldErrors.new_password ||
      nextFieldErrors.confirm_password
    ) {
      return
    }

    setLoading(true)
    try {
      await changePassword(currentPassword, newPassword)
      setSuccess(true)
      setMessage("Your password has been changed")
      setCurrentPassword("")
      setNewPassword("")
      setConfirmPassword("")
    } catch (error) {
      if (error instanceof PasswordResetError) {
        if (error.fieldErrors.current_password) {
          setFieldErrors({ current_password: error.fieldErrors.current_password })
          return
        }
        if (error.fieldErrors.new_password) {
          setFieldErrors({ new_password: error.fieldErrors.new_password })
          return
        }
        setMessage(error.message || "We could not change the password. Try again.")
        return
      }
      setMessage("We could not change the password. Try again.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="account-panel account-panel--wide">
      <h2>Change your password</h2>
      <p className="account-note">
        Enter your current password and choose a new one. Your new password must be different from
        your current one.
      </p>

      <form className="account-form" onSubmit={onSubmit} noValidate>
        <div className="account-field">
          <label htmlFor="change-current-password">Current password</label>
          <input
            id="change-current-password"
            name="current_password"
            autoComplete="current-password"
            type="password"
            value={currentPassword}
            onChange={(event) => setCurrentPassword(event.target.value)}
            disabled={loading}
            aria-invalid={fieldErrors.current_password ? true : undefined}
            aria-describedby={
              fieldErrors.current_password ? "change-current-password-error" : undefined
            }
          />
          {fieldErrors.current_password ? (
            <p id="change-current-password-error" className="account-error">
              {fieldErrors.current_password}
            </p>
          ) : null}
        </div>

        <div className="account-field">
          <label htmlFor="change-new-password">New password</label>
          <input
            id="change-new-password"
            name="new_password"
            autoComplete="new-password"
            type="password"
            value={newPassword}
            onChange={(event) => setNewPassword(event.target.value)}
            disabled={loading}
            aria-invalid={fieldErrors.new_password ? true : undefined}
            aria-describedby={fieldErrors.new_password ? "change-new-password-error" : undefined}
          />
          {fieldErrors.new_password ? (
            <p id="change-new-password-error" className="account-error">
              {fieldErrors.new_password}
            </p>
          ) : null}
        </div>

        <div className="account-field">
          <label htmlFor="change-confirm-password">Confirm new password</label>
          <input
            id="change-confirm-password"
            name="confirm_password"
            autoComplete="new-password"
            type="password"
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
            disabled={loading}
            aria-invalid={fieldErrors.confirm_password ? true : undefined}
            aria-describedby={
              fieldErrors.confirm_password ? "change-confirm-password-error" : undefined
            }
          />
          {fieldErrors.confirm_password ? (
            <p id="change-confirm-password-error" className="account-error">
              {fieldErrors.confirm_password}
            </p>
          ) : null}
        </div>

        <button type="submit" className="account-submit" disabled={loading} aria-busy={loading}>
          {loading ? "Saving…" : "Change password"}
        </button>
      </form>

      {message ? (
        success ? (
          <p className="account-success" role="status">
            {message}
          </p>
        ) : (
          <p className="account-error" role="alert">
            {message}
          </p>
        )
      ) : null}
    </section>
  )
}
