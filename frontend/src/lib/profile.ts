/**
 * The signed-in member's own profile and circulation history (ILMDAS-35).
 *
 * The endpoint takes no member id: the server always answers for the signed-in
 * account, so this client never sends one.
 */

import { getJson } from "@/lib/apiErrors"
import type { MemberStatus } from "@/lib/members"
import type { Subscription } from "@/lib/membership"

export type ProfileAccount = {
  username: string
  first_name: string
  last_name: string
  email: string
}

export type ProfileMember = {
  member_number: string
  digital_id: string
  first_name: string
  last_name: string
  email: string
  phone: string
  category: string
  category_name: string
  status: MemberStatus
  status_name: string
  is_active_member: boolean
  created_at: string
}

/** A loan as circulation reports it. */
export type ProfileLoan = {
  id: number
  title: string
  /** Present once the backend returns a physical copy. */
  author?: string
  barcode?: string
  status?: string
  borrowed_at: string
  due_at: string
  returned_at: string | null
}

export type MyProfile = {
  account: ProfileAccount
  isMember: boolean
  member: ProfileMember | null
  subscription: Subscription | null
  loans: { active: ProfileLoan[]; history: ProfileLoan[] }
}

export function fetchMyProfile(): Promise<MyProfile> {
  return getJson("/api/v1/membership/me/profile/", "Could not load your profile.")
}
