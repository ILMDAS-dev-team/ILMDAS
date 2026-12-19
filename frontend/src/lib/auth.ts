import { cookies, headers } from "next/headers"

export const STAFF_ROLE_CODES = [
  "system_administrator",
  "librarian",
  "digital_archivist",
  "journal_editor",
  "manager",
  "integration_administrator",
] as const

export type SessionUser = {
  id?: number
  username?: string
  email?: string
  roles?: Array<{ code?: string; name?: string }>
  authenticated?: boolean
}

function apiBaseUrl(): string {
  const configured =
    process.env.INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8010"
  return configured.replace(/\/$/, "")
}

export function isStaffSessionUser(user: SessionUser | null | undefined): boolean {
  if (!user || user.authenticated === false) return false
  if (!Array.isArray(user.roles)) return false
  return user.roles.some(
    (role) => typeof role?.code === "string" && STAFF_ROLE_CODES.includes(role.code as never)
  )
}

/**
 * Validate the current browser session against the backend.
 *
 * A sessionid cookie can be forged or stale, so its presence proves nothing. The
 * backend's `/api/v1/auth/me/` endpoint is the authority, and the caller's cookie
 * header is forwarded so Django can resolve the session server-to-server.
 */
export async function fetchSessionUser(cookieHeader: string | null): Promise<SessionUser | null> {
  if (!cookieHeader) return null
  try {
    const response = await fetch(`${apiBaseUrl()}/api/v1/auth/me/`, {
      method: "GET",
      headers: {
        Accept: "application/json",
        Cookie: cookieHeader,
      },
      cache: "no-store",
    })
    if (!response.ok) return null
    const body = (await response.json()) as SessionUser
    return body && body.authenticated !== false ? body : null
  } catch {
    return null
  }
}

export async function verifyStaffSession(): Promise<boolean> {
  const cookieStore = await cookies()
  const requestHeaders = await headers()
  const cookieHeader =
    requestHeaders.get("cookie") ||
    (cookieStore.get("sessionid")
      ? `sessionid=${encodeURIComponent(cookieStore.get("sessionid")!.value)}`
      : "")
  const user = await fetchSessionUser(cookieHeader)
  return isStaffSessionUser(user)
}
