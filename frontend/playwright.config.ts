import { defineConfig, devices } from "@playwright/test"

const baseURL = "http://localhost:3010"

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: [["html", { open: "never" }], ["list"]],
  use: {
    baseURL,
    trace: "on-first-retry",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: {
    command: "npm run dev",
    url: baseURL,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    // The smoke tests do not require a running backend: use the sample catalogue
    // adapter unless the caller explicitly points at an API-backed dev server.
    env: {
      NEXT_PUBLIC_CATALOGUE_SOURCE: process.env.NEXT_PUBLIC_CATALOGUE_SOURCE ?? "sample",
    },
  },
})
