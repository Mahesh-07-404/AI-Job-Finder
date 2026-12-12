import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const runId = "156a6c18-fe86-4445-8f21-035530bc85b2";
const jobId = "b3b473d0-4501-42ef-ac54-6e4e1adf7a13";

test("submits analysis after sign in and shows evidence without trusting source text", async ({ page }) => {
  await page.route("http://127.0.0.1:8000/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    const census: Record<string, unknown> = {
      "/v1/me": { user_id: jobId },
      "/v1/settings/capabilities": { mode: "operator", job_analysis: true, contact_reports: true, budget: {} },
      "/v1/jobs": [],
      "/v1/jobs/analyze": { run_id: runId },
      [`/v1/jobs/analysis/${runId}`]: { percent: 100, pending: 0, failed: 0, active_steps: [], message: "Completed" },
      [`/v1/jobs/analysis/${runId}/result`]: { job: { id: jobId, title: "Fixture Engineer", company_name: "Fixture Company" }, limitations: [] },
      [`/v1/jobs/${jobId}/contact-intelligence`]: { run_id: runId },
      [`/v1/reports/${runId}`]: { id: runId, status: "not_found", job: { id: jobId, title: "Fixture Engineer" }, recruitment_routes: [], verification: [], official_application_fallback: "https://example.org/careers", limitations: [{ code: "none", description: "No verified mailbox." }] },
      [`/v1/reports/${runId}/evidence`]: [{ id: "citation", claim: { statement: "<strong>Vacancy source</strong>" }, status: "supported", source: { url: "https://example.org/careers", source_type: "official_site", retrieved_at: "2026-12-11T00:00:00Z" } }],
    };
    await route.fulfill({ status: 200, json: census[path] ?? {}, headers: { "access-control-allow-origin": "*", "access-control-allow-headers": "authorization, content-type, idempotency-key" } });
  });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Research workspace" })).toBeVisible();
  if (process.env.WORKSPACE_SCREENSHOT) await page.screenshot({ path: process.env.WORKSPACE_SCREENSHOT, caret: "initial" });
  await page.getByRole("button", { name: "Analyze job" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Enter a valid" })).toBeVisible();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByLabel("Operator token").fill("fixture-local-token");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  await page.getByLabel("Job posting URL").fill("https://example.org/jobs/engineer");
  await page.getByRole("button", { name: "Analyze job" }).click();
  await expect(page.getByRole("heading", { name: "Fixture Engineer" })).toBeVisible();
  await page.getByRole("button", { name: "Run contact intelligence" }).click();
  await expect(page.getByRole("heading", { name: "Contact intelligence", exact: true })).toBeVisible();
  await expect(page.getByText("<strong>Vacancy source</strong>", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Official application fallback" })).toHaveAttribute("href", "https://example.org/careers");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
});

test("can navigate at a narrow viewport without horizontal scrolling", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Analyze a job" })).toBeVisible();
  const checks = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(checks.violations).toEqual([]);
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.getByRole("link", { name: "Drafts" }).click();
  await expect(page.getByRole("heading", { name: "Drafts", exact: true })).toBeVisible();
  await expect(page.getByText("Sign in to continue")).toBeVisible();
});
