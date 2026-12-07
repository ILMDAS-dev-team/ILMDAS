/**
 * Member register API (ILMDAS-32).
 *
 * A member record is created when a paid membership request is approved; staff
 * cannot create one by hand. Staff view the register and maintain a member's
 * profile and status. The server generates the member number and digital ID, and
 * the category follows the approved plan's category. Categories and statuses are
 * reference data kept by a system administrator (ILMDAS-33).
 */

import { getJson, sendJson } from "@/lib/apiErrors"

/** A member status code. Values are configurable (ILMDAS-33), so this is a string. */
export type MemberStatus = string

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
  /** Member category code. */
  category: string
  /** Member category display name. */
  category_name: string
  status: MemberStatus
  /** Display name of the status. */
  status_name: string
  /** Whether the status counts as an active member. */
  is_active_member: boolean
  /** The account that subscribed. */
  user: number
  created_at: string
}

/** What staff may change. Identifiers, category and account are server-owned. */
export type MemberUpdate = {
  first_name: string
  last_name: string
  email: string
  phone: string
  status: MemberStatus
}

export function fetchMembers(): Promise<Member[]> {
  return getJson("/api/v1/membership/manage/members/", "Could not load members.")
}

export function fetchMember(id: number): Promise<Member> {
  return getJson(`/api/v1/membership/manage/members/${id}/`, "Could not load this member.")
}

export function updateMember(id: number, input: MemberUpdate): Promise<Member> {
  return sendJson(
    `/api/v1/membership/manage/members/${id}/`,
    input,
    "The member could not be updated.",
    "PATCH"
  )
}
