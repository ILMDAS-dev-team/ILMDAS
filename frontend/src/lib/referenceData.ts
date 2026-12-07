/**
 * Member categories and member statuses (ILMDAS-33, FR-MEM-003, FR-MEM-007).
 *
 * Reference data that a system administrator adds, edits and retires. Values are
 * retired, never deleted. A category stores no fee: prices stay on the plans.
 * Plan managers read categories for the plan form; member managers read statuses
 * for the member form.
 */

import { getJson, sendJson } from "@/lib/apiErrors"

export type MemberCategory = {
  id: number
  code: string
  name: string
  description: string
  is_active: boolean
  sort_order: number
}

export type MemberStatusValue = {
  id: number
  code: string
  name: string
  description: string
  /** Whether a member with this status is treated as an active member. */
  counts_as_active: boolean
  is_active: boolean
  /** Used by the system (active, suspended, inactive): can't be retired. */
  is_system: boolean
  sort_order: number
}

export type MemberCategoryInput = Partial<
  Pick<MemberCategory, "code" | "name" | "description" | "is_active" | "sort_order">
>

export type MemberStatusInput = Partial<
  Pick<
    MemberStatusValue,
    "code" | "name" | "description" | "counts_as_active" | "is_active" | "sort_order"
  >
>

const CATEGORIES_URL = "/api/v1/membership/manage/categories/"
const STATUSES_URL = "/api/v1/membership/manage/statuses/"

function listUrl(base: string, activeOnly: boolean): string {
  return activeOnly ? `${base}?active=1` : base
}

export function fetchCategories(activeOnly = false): Promise<MemberCategory[]> {
  return getJson(listUrl(CATEGORIES_URL, activeOnly), "Could not load member categories.")
}

export function createCategory(input: MemberCategoryInput): Promise<MemberCategory> {
  return sendJson(CATEGORIES_URL, input, "The category could not be saved.")
}

export function updateCategory(id: number, input: MemberCategoryInput): Promise<MemberCategory> {
  return sendJson(`${CATEGORIES_URL}${id}/`, input, "The category could not be saved.", "PATCH")
}

export function fetchStatuses(activeOnly = false): Promise<MemberStatusValue[]> {
  return getJson(listUrl(STATUSES_URL, activeOnly), "Could not load member statuses.")
}

export function createStatus(input: MemberStatusInput): Promise<MemberStatusValue> {
  return sendJson(STATUSES_URL, input, "The status could not be saved.")
}

export function updateStatus(id: number, input: MemberStatusInput): Promise<MemberStatusValue> {
  return sendJson(`${STATUSES_URL}${id}/`, input, "The status could not be saved.", "PATCH")
}
