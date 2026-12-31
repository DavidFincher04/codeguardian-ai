import fs from "node:fs";
import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import type { Result } from "axe-core";

import {
  SAMPLE_PROJECT_DIR,
  openWorkspaceTab,
  registerViaUi,
  uniqueEmail,
  waitForTerminalScan,
} from "./helpers";

const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

const SAMPLE_FILES = fs
  .readdirSync(SAMPLE_PROJECT_DIR)
  .filter((name) => /\.(py|js|ts|c|cpp|h)$/i.test(name))
  .sort()
  .map((name) => path.join(SAMPLE_PROJECT_DIR, name));

async function analyzePage(page: Page): Promise<Result[]> {
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  return results.violations;
}

function formatViolations(violations: Result[]): string {
  return violations
    .map((violation) => {
      const targets = violation.nodes
        .slice(0, 5)
        .map((node) => node.target.join(" "))
        .join(" | ");
      return `- [${violation.impact ?? "unknown"}] ${violation.id}: ${violation.help} (${violation.nodes.length} node(s)): ${targets}`;
    })
    .join("\n");
}

async function expectAccessible(page: Page, label: string): Promise<void> {
  const violations = await analyzePage(page);
  expect(
    violations,
    `${label} has axe WCAG A/AA violations:\n${formatViolations(violations)}`,
  ).toEqual([]);
}

test.describe("Accessibility (axe-core WCAG 2.0/2.1 A + AA)", () => {
  // The app's reduced-motion CSS collapses transitions/animations to 0.01ms,
  // so axe never samples mid-transition colour blends.
  test.use({ reducedMotion: "reduce" });

  test("public pages have no axe WCAG A/AA violations", async ({ page }) => {
    test.setTimeout(120_000);

    const publicPages: Array<{ path: string; heading: string }> = [
      { path: "/", heading: "CodeGuardian AI" },
      { path: "/login", heading: "Sign in" },
      { path: "/register", heading: "Create account" },
      { path: "/methodology", heading: "Methodology" },
    ];

    for (const { path, heading } of publicPages) {
      await page.goto(path);
      await expect(
        page.getByRole("heading", { name: heading, level: 1 }),
      ).toBeVisible();
      if (path === "/methodology") {
        await expect(page.getByText("0.5311").first()).toBeVisible({
          timeout: 30_000,
        });
      }
      await expectAccessible(page, path);
    }
  });

  test("authenticated dashboard, intake, workspace tabs, report and graph explorer have no axe WCAG A/AA violations", async ({
    page,
  }) => {
    test.setTimeout(300_000);

    await registerViaUi(page, uniqueEmail("axe"), "Axe Tester");
    await expect(page.getByText("Loading dashboard summary.")).toHaveCount(0, {
      timeout: 30_000,
    });
    await expect(
      page.getByRole("heading", { name: "No scans yet" }),
    ).toBeVisible({ timeout: 30_000 });
    await expectAccessible(page, "/app dashboard");

    await page.goto("/app/scan/new");
    await expect(
      page.getByRole("heading", { name: "New scan", level: 1 }),
    ).toBeVisible();
    await expectAccessible(page, "/app/scan/new (paste tab)");
    await page.getByRole("tab", { name: "Upload files" }).click();
    await expect(
      page.getByText("Drag and drop source files here"),
    ).toBeVisible();
    await expectAccessible(page, "/app/scan/new (upload tab)");

    expect(SAMPLE_FILES.length).toBeGreaterThanOrEqual(5);
    await page.locator('input[type="file"]').setInputFiles(SAMPLE_FILES);
    await page.getByRole("button", { name: "Start scan" }).click();
    await expect(page).toHaveURL(/\/app\/scans\/[0-9a-f-]{36}$/, {
      timeout: 30_000,
    });
    const scanId = page.url().split("/").pop() as string;
    await waitForTerminalScan(page, 120_000);

    // Overview
    await expect(
      page.getByRole("heading", { name: "Scan summary" }),
    ).toBeVisible({ timeout: 30_000 });
    await expectAccessible(page, "workspace Overview tab");

    // Findings list + open detail
    await openWorkspaceTab(page, "Findings");
    const findingButtons = page.locator("button[data-finding-id]");
    await expect(findingButtons.first()).toBeVisible({ timeout: 30_000 });
    await expectAccessible(page, "workspace Findings tab");
    const firstTitle = (await findingButtons.first().innerText()).trim();
    await findingButtons.first().click();
    const detail = page.getByRole("region", { name: firstTitle });
    await expect(detail).toBeVisible();
    await expectAccessible(page, "workspace Findings detail");
    await detail
      .getByRole("button", { name: "Close finding details" })
      .click();
    await expect(detail).toBeHidden();

    // Functions with the live Cytoscape graph visible
    await openWorkspaceTab(page, "Functions");
    const functionTable = page.locator("table", {
      has: page.locator("caption", {
        hasText: "Functions analyzed in this scan",
      }),
    });
    await expect(functionTable).toBeVisible({ timeout: 30_000 });
    await expectAccessible(page, "workspace Functions tab");
    await functionTable.getByRole("button", { name: "copy_name" }).click();
    const graphRegion = page.getByRole("region", {
      name: "Function graph",
      exact: true,
    });
    await expect(graphRegion).toBeVisible({ timeout: 30_000 });
    await expect(graphRegion.getByLabel("Graph statistics")).toBeVisible({
      timeout: 30_000,
    });
    await expectAccessible(page, "workspace Functions graph");
    await graphRegion.getByRole("button", { name: "Table", exact: true }).click();
    await expect(
      graphRegion.locator("table", {
        has: page.locator("th", { hasText: "Kind" }),
      }),
    ).toBeVisible();
    await expectAccessible(page, "workspace Functions graph table view");

    // Report with preview loaded
    await openWorkspaceTab(page, "Report");
    await expect(
      page.getByRole("heading", { name: "Report actions" }),
    ).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/Report version \d/)).toBeVisible({
      timeout: 30_000,
    });
    await expectAccessible(page, "workspace Report tab");

    // Full-page Graph Explorer
    await page.goto(`/app/scans/${scanId}/graph`);
    await expect(
      page.getByRole("heading", { name: "Graph Explorer", level: 1 }),
    ).toBeVisible();
    await expect(
      page
        .getByRole("region", { name: "Function graph", exact: true })
        .getByLabel("Graph statistics"),
    ).toBeVisible({ timeout: 30_000 });
    await expectAccessible(page, "/app/scans/:id/graph Graph Explorer");
  });
});
