/**
 * Role code identifiers and RBAC helpers for the ILMDAS frontend.
 */

export const ROLE_SYSTEM_ADMINISTRATOR = "system_administrator"
export const ROLE_LIBRARIAN = "librarian"
export const ROLE_DIGITAL_ARCHIVIST = "digital_archivist"
export const ROLE_JOURNAL_EDITOR = "journal_editor"
export const ROLE_MEMBER = "member"
export const ROLE_MANAGER = "manager"
export const ROLE_INTEGRATION_ADMINISTRATOR = "integration_administrator"
// Every new account starts as a guest; the member role comes from a membership (ILMDAS-550).
export const ROLE_GUEST = "guest"

export const ALL_ROLE_CODES = [
  ROLE_SYSTEM_ADMINISTRATOR,
  ROLE_LIBRARIAN,
  ROLE_DIGITAL_ARCHIVIST,
  ROLE_JOURNAL_EDITOR,
  ROLE_MEMBER,
  ROLE_MANAGER,
  ROLE_INTEGRATION_ADMINISTRATOR,
  ROLE_GUEST,
]

/** Roles a system administrator can grant when registering staff (ILMDAS-551). */
export const STAFF_ROLE_CODES = [
  ROLE_SYSTEM_ADMINISTRATOR,
  ROLE_LIBRARIAN,
  ROLE_DIGITAL_ARCHIVIST,
  ROLE_JOURNAL_EDITOR,
  ROLE_MANAGER,
  ROLE_INTEGRATION_ADMINISTRATOR,
]

export const ROLE_NAMES: Record<string, string> = {
  [ROLE_SYSTEM_ADMINISTRATOR]: "System Administrator",
  [ROLE_LIBRARIAN]: "Librarian",
  [ROLE_DIGITAL_ARCHIVIST]: "Digital Archivist",
  [ROLE_JOURNAL_EDITOR]: "Journal Editor",
  [ROLE_MEMBER]: "Member",
  [ROLE_MANAGER]: "Manager",
  [ROLE_INTEGRATION_ADMINISTRATOR]: "Integration Administrator",
  [ROLE_GUEST]: "Guest",
}

export type UserRole = {
  code: string
  name: string
}

export type AuthUser = {
  id: number
  username: string
  email: string
  first_name?: string
  last_name?: string
  roles: UserRole[]
}

export function hasRole(user: AuthUser | null | undefined, roleCode: string): boolean {
  if (!user) return false
  return user.roles.some((r) => r.code === roleCode)
}

export function hasAnyRole(user: AuthUser | null | undefined, roleCodes: string[]): boolean {
  if (!user) return false
  return user.roles.some((r) => roleCodes.includes(r.code))
}

export function isSystemAdministrator(user: AuthUser | null | undefined): boolean {
  return hasRole(user, ROLE_SYSTEM_ADMINISTRATOR)
}

export function isStaff(user: AuthUser | null | undefined): boolean {
  if (!user) return false
  return user.roles.some((r) => STAFF_ROLE_CODES.includes(r.code))
}

import { sendJson } from "@/lib/apiErrors"

export async function assignUserRole(userId: number, roleCode: string): Promise<void> {
  await sendJson(
    `/api/v1/users/${userId}/roles/`,
    { role_code: roleCode },
    "The role could not be assigned."
  )
}

export async function removeUserRole(userId: number, roleCode: string): Promise<void> {
  await sendJson(
    `/api/v1/users/${userId}/roles/${roleCode}/`,
    undefined,
    "The role could not be removed.",
    "DELETE"
  )
}
