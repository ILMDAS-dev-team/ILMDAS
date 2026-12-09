"use client"

import { FormEvent, useCallback, useEffect, useMemo, useState, type ReactNode } from "react"
import { RequireRole } from "@/components/RequireRole"
import { useAuth } from "@/context/AuthContext"
import { errorFields, errorMessage, type FieldErrors } from "@/lib/apiErrors"
import {
  createStaffAccount,
  deactivateStaffAccount,
  fetchStaffAccounts,
  resendStaffInvite,
  updateStaffProfile,
  type StaffAccount,
} from "@/lib/registration"
import { assignUserRole, removeUserRole } from "@/lib/roles"
import { ROLE_NAMES, ROLE_SYSTEM_ADMINISTRATOR, STAFF_ROLE_CODES } from "@/lib/roles"

const PAGE_SIZE = 8

const STATUS_OPTIONS = ["active", "pending", "inactive", "suspended", "deactivated"]

type Draft = {
  username: string
  email: string
  first_name: string
  last_name: string
  roles: string[]
}

const EMPTY: Draft = { username: "", email: "", first_name: "", last_name: "", roles: [] }

function staffRoles(account: StaffAccount) {
  return account.roles.filter((role) => STAFF_ROLE_CODES.includes(role.code))
}

function isStaffAccount(account: StaffAccount) {
  return staffRoles(account).length > 0
}

function fullName(account: StaffAccount) {
  return `${account.first_name ?? ""} ${account.last_name ?? ""}`.trim() || account.username
}

function statusLabel(status: string) {
  return status.slice(0, 1).toUpperCase() + status.slice(1)
}

function formatDate(value?: string) {
  if (!value) return "—"
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleDateString()
}

// ---- Registration (existing workflow, unchanged) ----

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

// ---- Dialogs ----

function StaffDialog({
  titleId,
  title,
  onClose,
  children,
}: {
  titleId: string
  title: string
  onClose: () => void
  children: ReactNode
}) {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose()
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [onClose])

  return (
    <div className="catalogue-modal-overlay" onClick={onClose}>
      <div
        className="catalogue-modal staff-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(event) => event.stopPropagation()}
      >
        <h2 id={titleId}>{title}</h2>
        {children}
      </div>
    </div>
  )
}

function ProfileEditDialog({
  account,
  onClose,
  onSaved,
}: {
  account: StaffAccount
  onClose: () => void
  onSaved: (account: StaffAccount) => void
}) {
  const [first, setFirst] = useState(account.first_name ?? "")
  const [last, setLast] = useState(account.last_name ?? "")
  const [email, setEmail] = useState(account.email)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    const clientErrors: FieldErrors = {}
    if (!first.trim()) clientErrors.first_name = "Enter a first name."
    if (!email.trim()) {
      clientErrors.email = "Enter an email address."
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      clientErrors.email = "Enter a valid email address."
    }
    setFieldErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) return

    setSaving(true)
    try {
      const updated = await updateStaffProfile(account.id, {
        first_name: first.trim(),
        last_name: last.trim(),
        email: email.trim(),
      })
      onSaved({ ...account, ...updated })
      onClose()
    } catch (caught) {
      setFieldErrors(errorFields(caught))
      setError(errorMessage(caught, "The profile could not be updated."))
    } finally {
      setSaving(false)
    }
  }

  return (
    <StaffDialog
      titleId="edit-profile-title"
      title={`Edit profile: ${account.username}`}
      onClose={onClose}
    >
      {error ? (
        <p role="alert" className="staff-alert staff-alert-error">
          {error}
        </p>
      ) : null}
      <form onSubmit={onSubmit} className="staff-form" noValidate aria-label="Edit staff profile">
        <div className="staff-form-row">
          <label>
            First name
            <input
              value={first}
              onChange={(event) => setFirst(event.target.value)}
              disabled={saving}
              aria-invalid={fieldErrors.first_name ? true : undefined}
            />
            {fieldErrors.first_name ? <span role="alert">{fieldErrors.first_name}</span> : null}
          </label>
          <label>
            Last name
            <input
              value={last}
              onChange={(event) => setLast(event.target.value)}
              disabled={saving}
              aria-invalid={fieldErrors.last_name ? true : undefined}
            />
            {fieldErrors.last_name ? <span role="alert">{fieldErrors.last_name}</span> : null}
          </label>
        </div>
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            disabled={saving}
            aria-invalid={fieldErrors.email ? true : undefined}
          />
          {fieldErrors.email ? <span role="alert">{fieldErrors.email}</span> : null}
        </label>
        <p className="staff-modal-hint">
          Username <strong>{account.username}</strong> cannot be changed.
        </p>
        <div className="catalogue-modal-actions">
          <button
            type="button"
            className="staff-btn staff-btn-secondary"
            onClick={onClose}
            disabled={saving}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="staff-btn staff-btn-primary"
            disabled={saving}
            aria-busy={saving}
          >
            {saving ? "Saving…" : "Save profile"}
          </button>
        </div>
      </form>
    </StaffDialog>
  )
}

function RoleChangeDialog({
  account,
  initialRole,
  onClose,
  onSaved,
  onRefresh,
}: {
  account: StaffAccount
  initialRole?: string
  onClose: () => void
  onSaved: (account: StaffAccount) => void
  onRefresh: () => void
}) {
  const current = staffRoles(account)
  const [role, setRole] = useState(initialRole || current[0]?.code || "")
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!role) {
      setError("Choose a role.")
      return
    }
    setSaving(true)
    setError(null)
    try {
      // Add the chosen role first so the account always keeps a usable role, then
      // remove the staff roles it replaces.
      if (!current.some((item) => item.code === role)) {
        await assignUserRole(account.id, role)
      }
      for (const item of current) {
        if (item.code !== role) {
          await removeUserRole(account.id, item.code)
        }
      }
      const kept = account.roles.filter((item) => !STAFF_ROLE_CODES.includes(item.code))
      onSaved({
        ...account,
        roles: [...kept, { code: role, name: ROLE_NAMES[role] ?? role }],
      })
      onClose()
    } catch (caught) {
      setError(errorMessage(caught, "The role could not be changed."))
      // The server may have applied part of the change; reload the true state.
      onRefresh()
    } finally {
      setSaving(false)
    }
  }

  return (
    <StaffDialog
      titleId="change-role-title"
      title={`Change role: ${account.username}`}
      onClose={onClose}
    >
      {error ? (
        <p role="alert" className="staff-alert staff-alert-error">
          {error}
        </p>
      ) : null}
      <form onSubmit={onSubmit} className="staff-form" aria-label="Change staff role">
        <p className="staff-modal-hint">
          Current role{current.length === 1 ? "" : "s"}:{" "}
          <strong>{current.map((item) => item.name).join(", ") || "None"}</strong>
        </p>
        <label>
          New role
          <select value={role} onChange={(event) => setRole(event.target.value)} disabled={saving}>
            <option value="">Choose a role</option>
            {STAFF_ROLE_CODES.map((code) => (
              <option key={code} value={code}>
                {ROLE_NAMES[code]}
              </option>
            ))}
          </select>
        </label>
        <p className="staff-modal-hint">
          Saving replaces the current staff role. Guest and membership roles are not affected.
        </p>
        <div className="catalogue-modal-actions">
          <button
            type="button"
            className="staff-btn staff-btn-secondary"
            onClick={onClose}
            disabled={saving}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="staff-btn staff-btn-primary"
            disabled={saving || !role}
            aria-busy={saving}
          >
            {saving ? "Saving…" : "Save role"}
          </button>
        </div>
      </form>
    </StaffDialog>
  )
}

function RemoveStaffDialog({
  account,
  onClose,
  onRemoved,
}: {
  account: StaffAccount
  onClose: () => void
  onRemoved: (account: StaffAccount) => void
}) {
  const [error, setError] = useState<string | null>(null)
  const [removing, setRemoving] = useState(false)

  async function onRemove() {
    setRemoving(true)
    setError(null)
    try {
      await deactivateStaffAccount(account.id)
      onRemoved(account)
      onClose()
    } catch (caught) {
      setError(errorMessage(caught, "The staff account could not be removed."))
    } finally {
      setRemoving(false)
    }
  }

  return (
    <StaffDialog titleId="remove-staff-title" title="Remove staff account?" onClose={onClose}>
      {error ? (
        <p role="alert" className="staff-alert staff-alert-error">
          {error}
        </p>
      ) : null}
      <p>
        Remove <strong>{fullName(account)}</strong> ({account.email}) from the workspace? Their
        account will be deactivated and they will be signed out. The record is kept, not permanently
        deleted.
      </p>
      <div className="catalogue-modal-actions">
        <button
          type="button"
          className="staff-btn staff-btn-secondary"
          onClick={onClose}
          disabled={removing}
        >
          Cancel
        </button>
        <button
          type="button"
          className="staff-btn staff-btn-danger"
          onClick={() => void onRemove()}
          disabled={removing}
          aria-busy={removing}
        >
          {removing ? "Removing…" : "Remove account"}
        </button>
      </div>
    </StaffDialog>
  )
}

// ---- Account list ----

function StaffAccountRow({
  account,
  isSelf,
  resending,
  onEdit,
  onSelectRole,
  onRemove,
  onResend,
}: {
  account: StaffAccount
  isSelf: boolean
  resending: boolean
  onEdit: (account: StaffAccount) => void
  onSelectRole: (account: StaffAccount, roleCode: string) => void
  onRemove: (account: StaffAccount) => void
  onResend: (account: StaffAccount) => void
}) {
  const roles = staffRoles(account)
  const removed = account.status === "deactivated"

  return (
    <tr>
      <td>
        <span className="staff-account-name">{fullName(account)}</span>
      </td>
      <td>
        <span className="staff-account-email">{account.email}</span>
        <span className="staff-account-username">@{account.username}</span>
      </td>
      <td>
        <div className="staff-role-cell">
          <div className="staff-roles">
            {roles.map((role) => (
              <span key={role.code} className="staff-role-badge">
                {role.name}
              </span>
            ))}
          </div>
          <label className="staff-role-select-label">
            Roles
            <select
              className="staff-role-select"
              aria-label={`Change role for ${account.username}`}
              value={roles[0]?.code ?? ""}
              onChange={(event) => onSelectRole(account, event.target.value)}
              disabled={removed}
            >
              {roles.length === 0 ? <option value="">No role</option> : null}
              {STAFF_ROLE_CODES.map((code) => (
                <option key={code} value={code}>
                  {ROLE_NAMES[code]}
                </option>
              ))}
            </select>
          </label>
        </div>
      </td>
      <td>
        <span className={`staff-status ${account.status}`}>{statusLabel(account.status)}</span>
      </td>
      <td>{formatDate(account.created_at)}</td>
      <td>
        <div className="staff-row-actions">
          <button
            type="button"
            className="staff-btn staff-btn-small staff-btn-outline"
            onClick={() => onEdit(account)}
          >
            Edit profile
          </button>
          {account.status === "pending" ? (
            <button
              type="button"
              className="staff-btn staff-btn-small staff-btn-outline"
              onClick={() => onResend(account)}
              disabled={resending}
              aria-busy={resending}
            >
              {resending ? "Sending…" : "Resend invite"}
            </button>
          ) : null}
          <button
            type="button"
            className="staff-btn staff-btn-small staff-btn-danger-outline"
            onClick={() => onRemove(account)}
            disabled={isSelf || removed}
            title={
              isSelf
                ? "You cannot remove your own account."
                : removed
                  ? "This account is already deactivated."
                  : undefined
            }
          >
            Remove
          </button>
        </div>
      </td>
    </tr>
  )
}

function StaffAccountsManager() {
  const { user } = useAuth()
  const [accounts, setAccounts] = useState<StaffAccount[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [search, setSearch] = useState("")
  const [roleFilter, setRoleFilter] = useState("")
  const [statusFilter, setStatusFilter] = useState("")
  const [page, setPage] = useState(1)
  const [editTarget, setEditTarget] = useState<StaffAccount | null>(null)
  const [roleTarget, setRoleTarget] = useState<StaffAccount | null>(null)
  const [roleInitial, setRoleInitial] = useState("")
  const [removeTarget, setRemoveTarget] = useState<StaffAccount | null>(null)
  const [resendingId, setResendingId] = useState<number | null>(null)

  const loadAccounts = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setAccounts(await fetchStaffAccounts())
    } catch (caught) {
      setError(errorMessage(caught, "Could not load staff accounts."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadAccounts()
  }, [loadAccounts])

  const staffAccounts = useMemo(
    () => (accounts ?? []).filter((account) => account.id !== user?.id && isStaffAccount(account)),
    [accounts, user?.id]
  )

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase()
    return staffAccounts.filter((account) => {
      if (roleFilter && !account.roles.some((role) => role.code === roleFilter)) return false
      if (statusFilter && account.status !== statusFilter) return false
      if (!term) return true
      return [account.first_name, account.last_name, account.username, account.email]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(term))
    })
  }, [staffAccounts, search, roleFilter, statusFilter])

  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const visible = filtered.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE)

  function updateAccount(updated: StaffAccount) {
    setAccounts(
      (previous) =>
        previous?.map((account) =>
          account.id === updated.id ? { ...account, ...updated } : account
        ) ?? []
    )
  }

  function handleProfileSaved(updated: StaffAccount) {
    updateAccount(updated)
    setNotice(`Profile updated for ${updated.username}.`)
  }

  function handleRoleSaved(updated: StaffAccount) {
    updateAccount(updated)
    setNotice(`Role updated for ${updated.username}.`)
  }

  function startRoleChange(account: StaffAccount, roleCode: string) {
    setRoleInitial(roleCode)
    setRoleTarget(account)
  }

  function handleRemoved(account: StaffAccount) {
    updateAccount({ ...account, status: "deactivated" })
    setNotice(`${fullName(account)} has been removed from the workspace.`)
    // Refresh from the server so the list reflects the persisted soft deletion.
    void loadAccounts()
  }

  async function handleResend(account: StaffAccount) {
    setResendingId(account.id)
    setError(null)
    try {
      const { detail } = await resendStaffInvite(account.id)
      setNotice(detail)
    } catch (caught) {
      setError(errorMessage(caught, "The invite could not be sent."))
    } finally {
      setResendingId(null)
    }
  }

  function handleCreated() {
    void loadAccounts()
  }

  function onSearchChange(value: string) {
    setSearch(value)
    setPage(1)
  }

  function onRoleChange(value: string) {
    setRoleFilter(value)
    setPage(1)
  }

  function onStatusChange(value: string) {
    setStatusFilter(value)
    setPage(1)
  }

  return (
    <>
      <section
        aria-labelledby="staff-accounts-list-heading"
        className="staff-accounts-table-section"
      >
        <h2 id="staff-accounts-list-heading">Staff accounts</h2>
        <p className="staff-section-intro">
          Search, edit, re-role, or remove accounts. Removal deactivates the account and ends its
          sessions; the record stays for audit purposes. Your own account is not listed here.
        </p>

        {notice ? (
          <p role="status" className="staff-alert staff-alert-success">
            {notice}
          </p>
        ) : null}
        {error ? (
          <p role="alert" className="staff-alert staff-alert-error">
            {error}
          </p>
        ) : null}

        <div className="staff-accounts-toolbar" aria-label="Staff account filters">
          <label className="staff-search-field">
            Search
            <input
              type="search"
              value={search}
              placeholder="Name, email, or username"
              onChange={(event) => onSearchChange(event.target.value)}
              disabled={loading}
            />
          </label>
          <label>
            Role
            <select
              value={roleFilter}
              onChange={(event) => onRoleChange(event.target.value)}
              disabled={loading}
            >
              <option value="">All roles</option>
              {STAFF_ROLE_CODES.map((code) => (
                <option key={code} value={code}>
                  {ROLE_NAMES[code]}
                </option>
              ))}
            </select>
          </label>
          <label>
            Status
            <select
              value={statusFilter}
              onChange={(event) => onStatusChange(event.target.value)}
              disabled={loading}
            >
              <option value="">All statuses</option>
              {STATUS_OPTIONS.map((status) => (
                <option key={status} value={status}>
                  {statusLabel(status)}
                </option>
              ))}
            </select>
          </label>
        </div>

        {loading ? (
          <p role="status">Loading…</p>
        ) : staffAccounts.length === 0 ? (
          <p className="staff-empty">No staff accounts yet.</p>
        ) : filtered.length === 0 ? (
          <p className="staff-empty">No staff accounts match your filters.</p>
        ) : (
          <>
            <div className="staff-table-wrap">
              <table className="staff-table">
                <thead>
                  <tr>
                    <th scope="col">Full Name</th>
                    <th scope="col">Email / Username</th>
                    <th scope="col">Assigned Role</th>
                    <th scope="col">Account Status</th>
                    <th scope="col">Date Created</th>
                    <th scope="col">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((account) => (
                    <StaffAccountRow
                      key={account.id}
                      account={account}
                      isSelf={account.id === user?.id}
                      resending={resendingId === account.id}
                      onEdit={setEditTarget}
                      onSelectRole={startRoleChange}
                      onRemove={setRemoveTarget}
                      onResend={handleResend}
                    />
                  ))}
                </tbody>
              </table>
            </div>

            <div className="staff-accounts-pagination">
              <span>
                Showing {(currentPage - 1) * PAGE_SIZE + 1}–
                {Math.min(currentPage * PAGE_SIZE, filtered.length)} of {filtered.length}
              </span>
              <div className="staff-pagination-actions">
                <button
                  type="button"
                  className="staff-btn staff-btn-small staff-btn-outline"
                  onClick={() => setPage((value) => Math.max(1, value - 1))}
                  disabled={currentPage <= 1}
                  aria-label="Previous page"
                >
                  Previous
                </button>
                <span aria-live="polite">
                  Page {currentPage} of {pageCount}
                </span>
                <button
                  type="button"
                  className="staff-btn staff-btn-small staff-btn-outline"
                  onClick={() => setPage((value) => Math.min(pageCount, value + 1))}
                  disabled={currentPage >= pageCount}
                  aria-label="Next page"
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </section>

      {editTarget ? (
        <ProfileEditDialog
          account={editTarget}
          onClose={() => setEditTarget(null)}
          onSaved={handleProfileSaved}
        />
      ) : null}
      {roleTarget ? (
        <RoleChangeDialog
          account={roleTarget}
          initialRole={roleInitial}
          onClose={() => {
            setRoleTarget(null)
            setRoleInitial("")
          }}
          onSaved={handleRoleSaved}
          onRefresh={() => void loadAccounts()}
        />
      ) : null}
      {removeTarget ? (
        <RemoveStaffDialog
          account={removeTarget}
          onClose={() => setRemoveTarget(null)}
          onRemoved={handleRemoved}
        />
      ) : null}

      <StaffAccountForm onAccountCreated={handleCreated} />
    </>
  )
}

export default function StaffAccountsPage() {
  return (
    <RequireRole role={ROLE_SYSTEM_ADMINISTRATOR}>
      <section aria-labelledby="staff-accounts-heading" className="staff-accounts-page">
        <header className="staff-page-header">
          <h1 id="staff-accounts-heading">Existing Staff Accounts</h1>
          <p>Manage staff accounts, roles, profiles, and access.</p>
        </header>

        <StaffAccountsManager />
      </section>
    </RequireRole>
  )
}
