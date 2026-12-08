"use client"

import { FormEvent, useCallback, useEffect, useState } from "react"
import { RequireRole } from "@/components/RequireRole"
import { errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import {
  createStaffAccount,
  fetchStaffAccounts,
  resendStaffInvite,
  type StaffAccount,
} from "@/lib/registration"
import { assignUserRole, removeUserRole } from "@/lib/roles"
import { ROLE_NAMES, ROLE_SYSTEM_ADMINISTRATOR, STAFF_ROLE_CODES } from "@/lib/roles"

type Draft = {
  username: string
  email: string
  first_name: string
  last_name: string
  roles: string[]
}

const EMPTY: Draft = { username: "", email: "", first_name: "", last_name: "", roles: [] }

function StaffAccountForm({ onAccountCreated }: { onAccountCreated: () => void }) {
  const [draft, setDraft] = useState<Draft>(EMPTY)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [invited, setInvited] = useState<StaffAccount | null>(null)
  const [resending, setResending] = useState(false)
  const [resendMessage, setResendMessage] = useState<string | null>(null)

  function set(key: Exclude<keyof Draft, "roles">, value: string) {
    setDraft((current) => ({ ...current, [key]: value }))
  }

  function toggleRole(code: string, checked: boolean) {
    setDraft((current) => ({
      ...current,
      roles: checked ? [...current.roles, code] : current.roles.filter((role) => role !== code),
    }))
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setInvited(null)
    setResendMessage(null)
    const clientErrors: FieldErrors = {}
    if (!draft.username.trim()) clientErrors.username = "Enter a username."
    if (!draft.email.trim()) clientErrors.email = "Enter an email address."
    if (draft.roles.length === 0) clientErrors.roles = "Choose at least one role."
    setFieldErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) return

    setSaving(true)
    try {
      const account = await createStaffAccount({
        ...draft,
        username: draft.username.trim(),
        email: draft.email.trim(),
      })
      setInvited(account)
      setDraft(EMPTY)
      onAccountCreated()
    } catch (caught) {
      setFieldErrors(errorFields(caught))
      setError(errorMessage(caught, "The staff account could not be created."))
    } finally {
      setSaving(false)
    }
  }

  async function onResend(account: StaffAccount) {
    setResending(true)
    setResendMessage(null)
    try {
      const { detail } = await resendStaffInvite(account.id)
      setInvited({ ...account, email_sent: true })
      setResendMessage(detail)
    } catch (caught) {
      setResendMessage(errorMessage(caught, "The invite could not be sent. Try again later."))
    } finally {
      setResending(false)
    }
  }

  function text(key: Exclude<keyof Draft, "roles">, label: string, type = "text") {
    return (
      <label>
        {label}
        <input
          type={type}
          value={draft[key]}
          onChange={(event) => set(key, event.target.value)}
          disabled={saving}
          aria-invalid={fieldErrors[key] ? true : undefined}
        />
        {fieldErrors[key] ? <span role="alert">{fieldErrors[key]}</span> : null}
      </label>
    )
  }

  return (
    <section className="staff-form-section">
      <h2>Register a staff account</h2>
      <p>
        The new staff member gets an email with a link to set their own password. The account
        can&apos;t sign in until they do.
      </p>
      {invited && invited.email_sent !== false && !resendMessage ? (
        <p role="status" className="staff-alert staff-alert-success">
          Invite sent to {invited.email}.
        </p>
      ) : null}
      {invited && invited.email_sent === false ? (
        <div role="alert" className="staff-alert staff-alert-warning">
          <p>
            The account for {invited.username} was created, but the invite email to {invited.email}{" "}
            could not be sent.
          </p>
          <button
            type="button"
            onClick={() => void onResend(invited)}
            disabled={resending}
            aria-busy={resending}
            className="staff-btn staff-btn-secondary"
          >
            {resending ? "Sending…" : "Resend invite"}
          </button>
        </div>
      ) : null}
      {resendMessage ? (
        <p role="status" className="staff-alert staff-alert-success">
          {resendMessage}
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="staff-alert staff-alert-error">
          {error}
        </p>
      ) : null}
      <form
        onSubmit={onSubmit}
        aria-label="Register a staff account"
        noValidate
        className="staff-form"
      >
        <div className="staff-form-row">
          {text("first_name", "First name")}
          {text("last_name", "Last name")}
        </div>
        <div className="staff-form-row">
          {text("email", "Email", "email")}
          {text("username", "Username")}
        </div>
        <fieldset>
          <legend>Roles</legend>
          {STAFF_ROLE_CODES.map((code) => (
            <label key={code} className="staff-role-label">
              <input
                type="checkbox"
                checked={draft.roles.includes(code)}
                onChange={(event) => toggleRole(code, event.target.checked)}
                disabled={saving}
              />
              {ROLE_NAMES[code]}
            </label>
          ))}
          {fieldErrors.roles ? (
            <span role="alert" className="staff-error">
              {fieldErrors.roles}
            </span>
          ) : null}
        </fieldset>
        <button
          type="submit"
          disabled={saving}
          aria-busy={saving}
          className="staff-btn staff-btn-primary"
        >
          {saving ? "Creating…" : "Create account and send invite"}
        </button>
      </form>
    </section>
  )
}

function StaffAccountRow({
  account,
  onResend,
  onAddRole,
  onRemoveRole,
  resendingId,
  roleActionBusyId,
}: {
  account: StaffAccount
  onResend: (account: StaffAccount) => void
  onAddRole: (account: StaffAccount, roleCode: string) => void
  onRemoveRole: (account: StaffAccount, roleCode: string) => void
  resendingId: number | null
  roleActionBusyId: number | null
}) {
  const isPending = account.status === "pending"
  const emailSent = account.email_sent !== false
  const showResend = isPending && !emailSent

  return (
    <tr>
      <td>{account.username}</td>
      <td>{account.email}</td>
      <td>
        <span className={`staff-status ${account.status}`}>{account.status}</span>
      </td>
      <td>
        <div className="staff-roles">
          {account.roles.map((role) => (
            <span key={role.code} className="staff-role-badge">
              {role.name}
              <button
                type="button"
                className="staff-role-remove"
                onClick={() => onRemoveRole(account, role.code)}
                disabled={roleActionBusyId === account.id}
                aria-label={`Remove ${role.name} role`}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      </td>
      <td>
        <div className="staff-role-add">
          {STAFF_ROLE_CODES.filter((code) => !account.roles.some((r) => r.code === code)).map(
            (code) => (
              <button
                key={code}
                type="button"
                className="staff-btn staff-btn-small staff-btn-outline"
                onClick={() => onAddRole(account, code)}
                disabled={roleActionBusyId === account.id}
              >
                + {ROLE_NAMES[code]}
              </button>
            )
          )}
        </div>
      </td>
      <td>
        {showResend ? (
          <button
            type="button"
            className="staff-btn staff-btn-secondary staff-btn-small"
            onClick={() => onResend(account)}
            disabled={resendingId === account.id}
            aria-busy={resendingId === account.id}
          >
            {resendingId === account.id ? "Sending…" : "Resend invite"}
          </button>
        ) : isPending && emailSent ? (
          <span className="staff-invite-sent">Invite sent</span>
        ) : (
          <span className="staff-active">Active</span>
        )}
      </td>
    </tr>
  )
}

function StaffAccountsTable({
  accounts,
  onResend,
  onAddRole,
  onRemoveRole,
  resendingId,
  roleActionBusyId,
}: {
  accounts: StaffAccount[]
  onResend: (account: StaffAccount) => void
  onAddRole: (account: StaffAccount, roleCode: string) => void
  onRemoveRole: (account: StaffAccount, roleCode: string) => void
  resendingId: number | null
  roleActionBusyId: number | null
}) {
  const staffAccounts = accounts.filter((a) =>
    a.roles.some((r) => STAFF_ROLE_CODES.includes(r.code))
  )

  if (staffAccounts.length === 0) {
    return <p>No staff accounts yet.</p>
  }

  return (
    <div className="staff-table-wrap">
      <table className="staff-table">
        <thead>
          <tr>
            <th scope="col">Username</th>
            <th scope="col">Email</th>
            <th scope="col">Status</th>
            <th scope="col">Roles</th>
            <th scope="col">Add role</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          {staffAccounts.map((account) => (
            <StaffAccountRow
              key={account.id}
              account={account}
              onResend={onResend}
              onAddRole={onAddRole}
              onRemoveRole={onRemoveRole}
              resendingId={resendingId}
              roleActionBusyId={roleActionBusyId}
            />
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function StaffAccountsPage() {
  const [accounts, setAccounts] = useState<StaffAccount[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [resendingId, setResendingId] = useState<number | null>(null)
  const [roleActionBusyId, setRoleActionBusyId] = useState<number | null>(null)

  const loadAccounts = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await fetchStaffAccounts()
      setAccounts(data)
    } catch (caught) {
      setError(errorMessage(caught, "Could not load staff accounts."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadAccounts()
  }, [loadAccounts])

  const handleResend = async (account: StaffAccount) => {
    setResendingId(account.id)
    try {
      await resendStaffInvite(account.id)
      setAccounts(
        (prev) => prev?.map((a) => (a.id === account.id ? { ...a, email_sent: true } : a)) ?? []
      )
    } catch (caught) {
      console.error("Failed to resend invite:", caught)
    } finally {
      setResendingId(null)
    }
  }

  const handleAddRole = async (account: StaffAccount, roleCode: string) => {
    setRoleActionBusyId(account.id)
    try {
      await assignUserRole(account.id, roleCode)
      setAccounts(
        (prev) =>
          prev?.map((a) =>
            a.id === account.id
              ? { ...a, roles: [...a.roles, { code: roleCode, name: ROLE_NAMES[roleCode] }] }
              : a
          ) ?? []
      )
    } catch (caught) {
      console.error("Failed to add role:", caught)
    } finally {
      setRoleActionBusyId(null)
    }
  }

  const handleRemoveRole = async (account: StaffAccount, roleCode: string) => {
    setRoleActionBusyId(account.id)
    try {
      await removeUserRole(account.id, roleCode)
      setAccounts(
        (prev) =>
          prev?.map((a) =>
            a.id === account.id ? { ...a, roles: a.roles.filter((r) => r.code !== roleCode) } : a
          ) ?? []
      )
    } catch (caught) {
      console.error("Failed to remove role:", caught)
    } finally {
      setRoleActionBusyId(null)
    }
  }

  const handleAccountCreated = () => {
    void loadAccounts()
  }

  return (
    <RequireRole role={ROLE_SYSTEM_ADMINISTRATOR}>
      <section aria-labelledby="staff-accounts-heading" className="staff-accounts-page">
        <header className="staff-page-header">
          <h1 id="staff-accounts-heading">Staff accounts</h1>
          <p>
            Manage staff accounts and their roles. New accounts receive an invite to set their
            password.
          </p>
        </header>

        {error ? (
          <p role="alert" className="staff-alert staff-alert-error">
            {error}
          </p>
        ) : null}
        {loading ? <p>Loading…</p> : null}

        <StaffAccountForm onAccountCreated={handleAccountCreated} />

        <section
          aria-labelledby="existing-accounts-heading"
          className="staff-accounts-table-section"
        >
          <h2 id="existing-accounts-heading">Existing staff accounts</h2>
          {accounts !== null && !loading && (
            <StaffAccountsTable
              accounts={accounts}
              onResend={handleResend}
              onAddRole={handleAddRole}
              onRemoveRole={handleRemoveRole}
              resendingId={resendingId}
              roleActionBusyId={roleActionBusyId}
            />
          )}
        </section>
      </section>
    </RequireRole>
  )
}
