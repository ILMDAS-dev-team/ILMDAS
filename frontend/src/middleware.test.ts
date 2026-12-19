/** @jest-environment node */
import { NextRequest } from "next/server"
import { middleware } from "./middleware"

function requestWithCookie(cookie: string) {
  return new NextRequest("http://localhost:3010/staff/catalogue", {
    headers: { cookie },
  })
}

describe("staff middleware session validation", () => {
  const originalFetch = global.fetch
  afterEach(() => {
    global.fetch = originalFetch
    jest.restoreAllMocks()
  })

  test("a fake sessionid cookie is rejected by backend session validation", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({}),
    }) as unknown as typeof fetch

    const response = await middleware(requestWithCookie("sessionid=forged-session"))

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/auth/me/"),
      expect.objectContaining({
        headers: expect.objectContaining({ Cookie: "sessionid=forged-session" }),
      })
    )
    expect(response.status).toBe(307)
    expect(response.headers.get("location")).toContain("/login")
  })

  test("a backend-validated staff session reaches the staff workspace", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        id: 1,
        username: "librarian",
        authenticated: true,
        roles: [{ code: "librarian", name: "Librarian" }],
      }),
    }) as unknown as typeof fetch

    const response = await middleware(requestWithCookie("sessionid=real-session"))
    expect(response.status).toBe(200)
  })

  test("a valid non-staff session is redirected away from staff", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        id: 2,
        username: "member",
        authenticated: true,
        roles: [{ code: "member", name: "Member" }],
      }),
    }) as unknown as typeof fetch

    const response = await middleware(requestWithCookie("sessionid=member-session"))
    expect(response.status).toBe(307)
    expect(response.headers.get("location")).toContain("/login")
  })
})
