"use client"

import { FormEvent, useState } from "react"
import { apiFetch, csrfHeader, ensureCsrfCookie } from "@/lib/api"
import { useLanguage } from "@/context/LanguageContext"
import Link from "next/link"

type FieldErrors = {
  email?: string
}

type ResetRequestResult = {
  account_exists?: boolean
  delivery?: string
}

// Figma: "Forgot-password panel" — public layout, enumeration-safe.
export function ForgotPasswordForm() {
  const { t } = useLanguage()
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
      nextFieldErrors.email = t("reset.error.emptyEmail")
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
        setMessage(t("reset.error.generic"))
        return
      }

      let result: ResetRequestResult = {}
      try {
        result = (await response.json()) as ResetRequestResult
      } catch {
        // Older responses may not expose account details.
      }

      if (result.account_exists === false) {
        setMessage(t("reset.result.noAccount"))
      } else if (result.account_exists === true) {
        if (result.delivery === "sent") {
          setMessage(t("reset.result.sent"))
        } else if (result.delivery === "pending") {
          setMessage(t("reset.result.queued"))
        } else {
          setMessage(t("reset.result.deliveryFailed"))
        }
      } else {
        setMessage(t("reset.result.generic"))
      }
      setEmail("")
    } catch {
      setMessage(t("reset.error.generic"))
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="account-panel">
      <h1>{t("reset.title")}</h1>
      <p className="account-note">{t("reset.note")}</p>

      <form className="account-form" onSubmit={onSubmit} noValidate>
        <div className="account-field">
          <label htmlFor="reset-email">{t("reset.emailLabel")}</label>
          <input
            id="reset-email"
            name="email"
            autoComplete="email"
            type="email"
            placeholder={t("reset.emailPlaceholder")}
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
          {loading ? t("reset.sending") : t("reset.submit")}
        </button>
      </form>

      {message ? (
        <p className="account-success" role="status">
          {message}
        </p>
      ) : null}

      <p className="account-link-button">
        {t("reset.rememberPrompt")}{" "}
        <Link className="link-button" href="/login">
          {t("reset.signIn")}
        </Link>
      </p>
    </section>
  )
}
