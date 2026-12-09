import { apiFetch } from "@/lib/api"
import { fetchStaffAccounts, updateStaffProfile } from "./registration"

jest.mock("@/lib/api", () => ({
  ...jest.requireActual("@/lib/api"),
  apiFetch: jest.fn(),
  ensureCsrfCookie: jest.fn().mockResolvedValue("token"),
}))

function ok(body: unknown) {
  return {
    response: {
      ok: true,
      status: 200,
      json: async () => body,
    } as Response,
    correlationId: "test",
  }
}

beforeEach(() => {
  jest.clearAllMocks()
})

test("loads the staff list with GET, not POST", async () => {
  ;(apiFetch as jest.Mock).mockResolvedValue(ok([]))

  await expect(fetchStaffAccounts()).resolves.toEqual([])
  expect(apiFetch).toHaveBeenCalledWith("/api/v1/users/", { method: "GET" })
})

test("updates a staff profile with PATCH", async () => {
  ;(apiFetch as jest.Mock).mockResolvedValue(ok({ id: 7 }))

  await updateStaffProfile(7, {
    first_name: "Lensa",
    last_name: "Bekele",
    email: "lensa@example.org",
  })

  const [, init] = (apiFetch as jest.Mock).mock.calls[0]
  expect(apiFetch).toHaveBeenCalledWith(
    "/api/v1/users/7/",
    expect.objectContaining({ method: "PATCH" })
  )
  expect(init.method).toBe("PATCH")
})
