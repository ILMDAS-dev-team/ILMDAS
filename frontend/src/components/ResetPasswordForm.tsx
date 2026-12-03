"use client"

import { FormEvent, useEffect, useState } from "react"
import Link from "next/link"
import { useLanguage } from "@/context/LanguageContext"
import { PasswordResetError, confirmPasswordReset } from "@/lib/passwordReset"

type FieldErrors = {
  new_password?: string
  confirm_password?: string
  token?: string
  _form?: string
}

// Figma: "Reset-password panel" — public layout, shown after clicking a reset link.
export function ResetPasswordForm({ uid, token }: { uid?: string | null; token?: string | null }) {
  const { t } = useLanguage()
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [loading, setLoading] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [message, setMessage] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)

  const incomplete = !uid || !token

  useEffect(() => {
    // Keep the one-time token out of the address bar and browser history.
    if ((uid || token) && typeof window !== "undefined") {
      window.history.replaceState({}, "", window.location.pathname)
    }
  }, [uid, token])

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage(null)
    setSuccess(false)
    setFieldErrors({})

    if (incomplete) {
      return
    }

    const nextFieldErrors: FieldErrors = {}
    if (!newPassword) {
      nextFieldErrors.new_password = t("resetConfirm.error.newPasswordRequired")
    }
    if (!confirmPassword) {
      nextFieldErrors.confirm_password = t("resetConfirm.error.confirmRequired")
    }
    if (newPassword && confirmPassword && newPassword !== confirmPassword) {
      nextFieldErrors.confirm_password = t("resetConfirm.error.mismatch")
    }
    setFieldErrors(nextFieldErrors)
    if (nextFieldErrors.new_password || nextFieldErrors.confirm_password) {
      return
    }

    setLoading(true)
    try {
      await confirmPasswordReset(uid, token, newPassword)
      setSuccess(true)
      setMessage(t("resetConfirm.successBody"))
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
        setMessage(error.message || t("resetConfirm.error.generic"))
        return
      }
      setMessage(t("resetConfirm.error.generic"))
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="account-panel">
      <h1>{t("resetConfirm.title")}</h1>

      {incomplete ? (
        <>
          <p className="account-note">{t("resetConfirm.incompleteTitle")}</p>
          <p className="account-link-button">
            <Link className="link-button" href="/forgot-password">
              {t("resetConfirm.requestNew")}
            </Link>
          </p>
        </>
      ) : (
        <>
          <p className="account-note">{t("resetConfirm.note")}</p>

          <form className="account-form" onSubmit={onSubmit} noValidate>
            <div className="account-field">
              <label htmlFor="reset-new-password">{t("resetConfirm.newPasswordLabel")}</label>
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
              <label htmlFor="reset-confirm-password">
                {t("resetConfirm.confirmPasswordLabel")}
              </label>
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
              {loading ? t("resetConfirm.saving") : t("resetConfirm.submit")}
            </button>
          </form>

          {fieldErrors.token ? (
            <div className="account-token-error">
              <p className="account-error">{fieldErrors.token}</p>
              <p className="account-link-button">
                <Link className="link-button" href="/forgot-password">
                  {t("resetConfirm.requestNew")}
                </Link>
              </p>
            </div>
          ) : null}

          {message ? (
            success ? (
              <p className="account-success" role="status">
                <strong>{t("resetConfirm.successTitle")}</strong> {message}
              </p>
            ) : (
              <p className="account-error" role="alert">
                {message}
              </p>
            )
          ) : null}

          <p className="account-link-button">
            {t("resetConfirm.rememberPrompt")}{" "}
            <Link className="link-button" href="/login">
              {t("resetConfirm.signIn")}
            </Link>
          </p>
        </>
      )}
    </section>
  )
}
