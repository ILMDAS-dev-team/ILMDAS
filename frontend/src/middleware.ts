import { NextResponse } from "next/server"
import type { NextRequest } from "next/server"
import { fetchSessionUser, isStaffSessionUser } from "@/lib/auth"

function redirectToLogin(request: NextRequest) {
  const signInUrl = new URL("/login", request.url)
  signInUrl.searchParams.set("next", request.nextUrl.pathname)
  return NextResponse.redirect(signInUrl)
}

export async function middleware(request: NextRequest) {
  if (request.nextUrl.pathname.startsWith("/staff")) {
    const sessionId = request.cookies.get("sessionid")?.value
    if (!sessionId) {
      return redirectToLogin(request)
    }
    const cookieHeader =
      request.headers.get("cookie") ?? `sessionid=${encodeURIComponent(sessionId)}`
    const user = await fetchSessionUser(cookieHeader)
    if (!isStaffSessionUser(user)) {
      return redirectToLogin(request)
    }
  }
  return NextResponse.next()
}

export const config = {
  matcher: ["/staff/:path*"],
}
