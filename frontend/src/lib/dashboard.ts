/**
 * Staff dashboard API (ILMDAS-559).
 *
 * One aggregate snapshot of the catalogue, membership and circulation modules.
 * The server exposes it to every staff role, so the dashboard works for journal
 * editors and integration administrators too, without giving them access to the
 * member register or the catalogue management endpoints.
 */

import { getJson } from "@/lib/apiErrors"

export type DashboardFormatKey = "books" | "video" | "audio" | "journals" | "archives"

export type DashboardFormat = {
  key: DashboardFormatKey
  label: string
  count: number
}

export type DashboardCatalogueMonth = {
  month: string
  label: string
} & Record<DashboardFormatKey, number>

export type DashboardCatalogue = {
  total: number
  published: number
  drafts: number
  formats: DashboardFormat[]
  monthly: DashboardCatalogueMonth[]
  books_added_last_six_months: number
}

export type DashboardMembershipStatus = {
  code: string
  label: string
  count: number
}

export type DashboardMembership = {
  total: number
  active: number
  statuses: DashboardMembershipStatus[]
  new_last_six_months: number
}

export type DashboardLoanMonth = {
  month: string
  label: string
  loans: number
  previous: number
}

export type DashboardCirculation = {
  /** False until loan records exist; the dashboard shows a clear empty state. */
  recorded: boolean
  loans: number
  overdue: number
  holds: number
  monthly: DashboardLoanMonth[]
}

export type StaffDashboard = {
  generated_at: string
  catalogue: DashboardCatalogue
  membership: DashboardMembership
  circulation: DashboardCirculation
}

export function fetchStaffDashboard(): Promise<StaffDashboard> {
  return getJson("/api/v1/dashboard/", "Could not load the library dashboard.")
}
