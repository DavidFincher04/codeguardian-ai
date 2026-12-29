import { defineConfig, devices } from "@playwright/test";

/**
 * CodeGuardian AI end-to-end configuration (owner W12).
 *
 * The suite runs against a live backend that also serves the built SPA
 * (`uvicorn app.main:app` with `FRONTEND_DIST_DIR=../frontend/dist`), or any
 * deployment exposing the same origin. Start that server first (see
 * `docs/demo-script.md` / root `README.md`) and point `E2E_BASE_URL` at it.
 *
 * Optional: set `E2E_WEB_SERVER_COMMAND` to let Playwright start the server
 * itself (for example a Docker Compose command). The health endpoint is used
 * as the readiness URL.
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:7860";
const webServerCommand = process.env.E2E_WEB_SERVER_COMMAND;

export default defineConfig({
  testDir: "./specs",
  outputDir: "./test-results",
  timeout: 120_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.CI
    ? [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]]
    : "list",
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: webServerCommand
    ? {
        command: webServerCommand,
        url: `${baseURL}/api/v1/health`,
        reuseExistingServer: true,
        timeout: 120_000,
      }
    : undefined,
});
