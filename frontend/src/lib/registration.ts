/**
 * Account registration API (ILMDAS-551, ILMDAS-552).
 *
 * Self-registration and staff invites both create a pending account. The emailed link
 * carries a `uid` and `token`, which these calls post back to activate the account.
 */

import { getJson, sendJson } from "@/lib/apiErrors"

export type RegistrationInput = {
  username: string
  email: string
  first_name: string
  last_name: string
  password: string
  accept_terms: boolean
}

export type StaffAccountInput = {
  username: string
  email: string
  first_name: string
  last_name: string
  roles: string[]
}

export type StaffAccount = {
  id: number
  username: string
  email: string
  first_name?: string
  last_name?: string
  status: string
  roles: { code: string; name: string }[]
  created_at?: string
  /** False when the account was created but the invite email could not be sent. Not always present in list views. */
  email_sent?: boolean
}

export type StaffProfileInput = {
  first_name: string
  last_name: string
  email: string
}

export type StatusChangeResponse = {
  detail: string
  status: string
}

type DetailResponse = { detail: string }

export type RegistrationResponse = DetailResponse & { status: string; email_sent: boolean }

export function registerAccount(input: RegistrationInput): Promise<RegistrationResponse> {
  return sendJson("/api/v1/auth/register/", input, "Your account could not be created.")
}

export function verifyEmail(uid: string, token: string): Promise<DetailResponse> {
  return sendJson("/api/v1/auth/verify-email/", { uid, token }, "This link could not be used.")
}

export function resendVerification(email: string): Promise<DetailResponse> {
  return sendJson("/api/v1/auth/verify-email/resend/", { email }, "No new link could be sent.")
}

export function acceptInvite(
  uid: string,
  token: string,
  password: string
): Promise<DetailResponse> {
  return sendJson(
    "/api/v1/auth/invite/accept/",
    { uid, token, password },
    "Your password could not be set."
  )
}

export function createStaffAccount(input: StaffAccountInput): Promise<StaffAccount> {
  return sendJson("/api/v1/users/staff/", input, "The staff account could not be created.")
}

/** Send a new invite to a staff account that hasn't set its password yet. */
export function resendStaffInvite(userId: number): Promise<DetailResponse> {
  return sendJson(
    `/api/v1/users/${userId}/invite/resend/`,
    undefined,
    "The invite could not be sent."
  )
}

/** List all staff accounts (system administrators only). */
export function fetchStaffAccounts(): Promise<StaffAccount[]> {
  return getJson("/api/v1/users/", "Could not load staff accounts.")
}

/** Update the editable profile fields of an existing staff account. */
export function updateStaffProfile(
  userId: number,
  input: StaffProfileInput
): Promise<StaffAccount> {
  return sendJson(
    `/api/v1/users/${userId}/`,
    input,
    "The staff profile could not be updated.",
    "PATCH"
  )
}

/**
 * Remove a staff account from the workspace. This follows the existing soft-deletion
 * policy: the account is deactivated, its sessions end, but the record is kept.
 */
export function deactivateStaffAccount(userId: number): Promise<StatusChangeResponse> {
  return sendJson(
    `/api/v1/auth/status/${userId}/`,
    { action: "deactivate" },
    "The staff account could not be removed."
  )
}
