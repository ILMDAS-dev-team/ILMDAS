/**
 * Member register API (ILMDAS-32).
 *
 * A member record is created when a paid membership request is approved; staff
 * cannot create one by hand. Staff view the register and maintain a member's
 * profile and status. The server generates the member number and digital ID, and
 * the category follows the approved plan.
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
