import { defineConfig, devices } from "@playwright/test";

/**
 * P4-10 end-to-end smoke config (02_AppFlow §5).
 *
 * The smoke drives a REAL, running stack — it is not a unit test:
 *   - frontend on E2E_BASE_URL (default http://localhost:3000),
 *   - backend reachable from the frontend with a seeded job feed (run P4-11),
 *   - working AI keys (scoring + drafting hit the model).
 *
 * Run it with the stack up:
 *   E2E_BASE_URL=http://localhost:3000 npx playwright test
 * If the base URL is unreachable the spec skips itself rather than failing, so
 * `npx playwright test` stays green in environments without the live stack.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
