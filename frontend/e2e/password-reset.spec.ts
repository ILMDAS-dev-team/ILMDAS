import { test, expect } from "@playwright/test"

test("reset form removes the token and shows success", async ({ page }) => {
  await page.route("**/api/v1/auth/csrf/", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ csrfToken: "test-csrf-token" }),
    })
  )
  await page.route("**/api/v1/auth/password-reset/confirm/", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ detail: "ok" }),
    })
  )

  await page.goto("/reset-password?uid=test-uid&token=test-token")

  await expect(page).toHaveURL(/\/reset-password$/)
  await page.getByLabel("New password", { exact: true }).fill("Gadaa-Archive-2026!")
  await page.getByLabel("Confirm new password", { exact: true }).fill("Gadaa-Archive-2026!")
  await page.getByRole("button", { name: "Set new password" }).click()

  await expect(page.getByText("Your password has been changed.")).toBeVisible()
})

test("reset form explains a missing token", async ({ page }) => {
  await page.goto("/reset-password")

  await expect(page.getByText("This reset link is incomplete")).toBeVisible()
  await expect(page.getByRole("link", { name: "Request a new link" })).toHaveAttribute(
    "href",
    "/forgot-password"
  )
})
