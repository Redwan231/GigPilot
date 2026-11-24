import { expect, test } from "@playwright/test";

/**
 * P4-10 — core-loop e2e smoke (02_AppFlow §5):
 *   signup → onboarding → score → draft → mark used → set outcome → dashboard.
 *
 * Requires the live stack (see playwright.config.ts). If the app is unreachable
 * (no stack in this environment) the whole file skips rather than failing.
 */

const BASE = process.env.E2E_BASE_URL ?? "http://localhost:3000";

test.beforeAll(async ({ request }) => {
  try {
    const res = await request.get(BASE, { timeout: 5_000 });
    test.skip(!res.ok(), `App not reachable at ${BASE} — start the stack to run the e2e smoke.`);
  } catch {
    test.skip(true, `App not reachable at ${BASE} — start the stack to run the e2e smoke.`);
  }
});

test("core loop: signup → onboarding → score → draft → mark used → outcome → dashboard", async ({
  page,
}) => {
  const email = `e2e+${Date.now()}@example.com`;
  const password = "password1";

  // --- Signup (02_AppFlow §4.2) ---
  await page.goto("/signup");
  await page.getByLabel(/^email$/i).fill(email);
  await page.getByLabel(/^password$/i).fill(password);
  await page.getByLabel(/confirm password/i).fill(password);
  await page.getByRole("button", { name: /sign up|create account/i }).click();

  // --- Onboarding wizard (02_AppFlow §4.4) ---
  await page.waitForURL(/\/onboarding/);
  await page.getByLabel(/display name/i).fill("E2E Tester");
  await page.getByLabel(/primary category/i).click();
  await page.getByRole("option").first().click().catch(async () => {
    // Fallback for a native <select>.
    await page.getByLabel(/primary category/i).selectOption({ index: 1 });
  });
  const skillInput = page.getByLabel(/skills/i);
  for (const s of ["python", "fastapi", "postgres"]) {
    await skillInput.fill(s);
    await skillInput.press("Enter");
  }
  await page.getByLabel(/experience level/i).click();
  await page.getByRole("option", { name: /senior/i }).click().catch(async () => {
    await page.getByLabel(/experience level/i).selectOption({ label: "Senior" });
  });
  await page.getByLabel(/hourly rate/i).fill("80");
  await page.getByRole("button", { name: /continue/i }).click();

  // Skip writing samples -> cold-start, then finish.
  await page.getByRole("button", { name: /i'?ll do this later/i }).click();
  await page.getByRole("button", { name: /finish/i }).click();

  // --- Job feed (02_AppFlow §4.5) ---
  await page.waitForURL(/\/app(\/)?$/);
  // Open the first job card (a seeded feed is required — see P4-11).
  await page.locator("a[href*='/app/jobs/']").first().click();
  await page.waitForURL(/\/app\/jobs\//);

  // --- Score (02_AppFlow §4.6) ---
  await page.getByRole("button", { name: /score this job/i }).click();
  await expect(page.getByText(/\/\s*100|score/i).first()).toBeVisible();

  // --- Draft ---
  await page.getByRole("button", { name: /generate proposal/i }).click();
  const draft = page.getByRole("textbox");
  await expect(draft.first()).toBeVisible();
  await expect
    .poll(async () => (await draft.first().inputValue()).trim().length, { timeout: 30_000 })
    .toBeGreaterThan(0);

  // --- Mark as used -> creates a Proposal ---
  await page.getByRole("button", { name: /^mark as used$/i }).click();
  await expect(page.getByRole("button", { name: /marked as used/i })).toBeVisible();

  // --- Proposals: set outcome Won (02_AppFlow §4.7) ---
  await page.goto("/app/proposals");
  const outcome = page.getByRole("combobox").first();
  await outcome.selectOption({ label: "Won" }).catch(async () => {
    await outcome.click();
    await page.getByRole("option", { name: /won/i }).click();
  });

  // --- Dashboard: win-rate visible (02_AppFlow §4.9) ---
  await page.goto("/app/dashboard");
  await expect(page.getByText(/win rate/i)).toBeVisible();
});
