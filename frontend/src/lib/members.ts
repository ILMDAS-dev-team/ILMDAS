/**
 * Member register API (ILMDAS-32).
 *
 * Staff register members and maintain their profiles. The server generates the
 * member number and digital ID; duplicate detection warns before a record is
 * written and staff must confirm to proceed.
 */

import { getJson, sendJson } from "@/lib/apiErrors"

export type MemberStatus = "active" | "suspended" | "inactive"

export const MEMBER_STATUS_LABELS: Record<MemberStatus, string> = {
  active: "Active",
  suspended: "Suspended",
  inactive: "Inactive",
}

export const MEMBER_STATUSES = Object.keys(MEMBER_STATUS_LABELS) as MemberStatus[]

export type Member = {
  id: number
  member_number: string
  digital_id: string
  first_name: string
  last_name: string
  /** Masked in list responses; full in the detail response. */
  email: string
  /** Masked in list responses; full in the detail response. */
  phone: string
  /** Membership plan slug used as the member category. */
  category: string
  /** Display name of the membership plan used as the member category. */
  category_name: string
  status: MemberStatus
  user: number | null
  created_at: string
}

export type MemberInput = {
  first_name: string
  last_name: string
  email: string
  phone: string
  category: string
  status: MemberStatus
  user?: number | null
  /** Set when staff confirm a duplicate warning and want to write the record anyway. */
  confirm_duplicate?: boolean
}

export type DuplicateQuery = {
  first_name: string
  last_name: string
  email?: string
  phone?: string
}

export function fetchMembers(): Promise<Member[]> {
  return getJson("/api/v1/membership/manage/members/", "Could not load members.")
}

export function fetchMember(id: number): Promise<Member> {
  return getJson(`/api/v1/membership/manage/members/${id}/`, "Could not load this member.")
}

export function createMember(input: MemberInput): Promise<Member> {
  return sendJson(
    "/api/v1/membership/manage/members/",
    input,
    "The member could not be registered."
  )
}

export function updateMember(id: number, input: MemberInput): Promise<Member> {
  return sendJson(
    `/api/v1/membership/manage/members/${id}/`,
    input,
    "The member could not be updated.",
    "PATCH"
  )
}

/** Ask the backend whether the identity details match an existing member. */
export function checkDuplicateMember(query: DuplicateQuery): Promise<{ duplicate: boolean }> {
  const params = new URLSearchParams({
    first_name: query.first_name,
    last_name: query.last_name,
    email: query.email ?? "",
    phone: query.phone ?? "",
  })
  return getJson(
    `/api/v1/membership/manage/members/duplicate/?${params}`,
    "Could not check for duplicates."
  )
}
