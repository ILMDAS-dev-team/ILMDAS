/**
 * Whether the signed-in account (or a visitor) may read a catalogue resource (ILMDAS-547).
 *
 * Public books are free for everyone. Members-only books open with a current plan that
 * covers their subject. The search and reader screens (ILMDAS-41, ILMDAS-55) use this
 * rather than checking access levels themselves.
 */

import { getJson } from "@/lib/apiErrors"

export type AccessReason =
  "public" | "plan" | "staff" | "sign_in" | "no_membership" | "not_in_plan" | "staff_only"

export type UnlockingPlan = {
  slug: string
  name: string
  price_display: string
  is_free: boolean
}

export type ResourceAccess = {
  can_read: boolean
  reason: AccessReason
  access_level: "public" | "member" | "staff" | "restricted"
  category: string
  /** Plans on offer that open this book, free plans first. Empty when it can be read. */
  unlocking_plans: UnlockingPlan[]
}

/** What to tell a reader who can't open a book. */
export const ACCESS_REASON_MESSAGES: Record<AccessReason, string> = {
  public: "Free to read.",
  plan: "Included in your membership plan.",
  staff: "Open to catalogue staff.",
  sign_in: "Sign in with a membership that includes this subject to read it.",
  no_membership: "Your membership has ended or is not active. Renew or choose a plan to read it.",
  not_in_plan: "Your plan doesn't include this subject. Choose a plan that does to read it.",
  staff_only: "This item is only available to library staff.",
}

export function fetchResourceAccess(id: number): Promise<ResourceAccess> {
  return getJson(
    `/api/v1/catalogue/resources/${id}/access/`,
    "Could not check access to this item."
  )
}
