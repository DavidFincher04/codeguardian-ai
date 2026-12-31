import { expect, test, type Locator, type Page } from "@playwright/test";

import {
  E2E_PASSWORD,
  openWorkspaceTab,
  uniqueEmail,
  waitForTerminalScan,
} from "./helpers";

// C source so the scan also produces CAG function-level results and a graph,
// exercising the Functions table and function detail panel on a phone.
const MOBILE_CODE = [
  "#include <string.h>",
  "",
  "void copy_name(char *dst, const char *src) {",
  "    strcpy(dst, src);",
  "}",
  "",
  "int add_one(int value) {",
  "    return value + 1;",
  "}",
  "",
].join("\n");

interface OverflowReport {
  scrollWidth: number;
  clientWidth: number;
  bodyScrollWidth: number;
  viewportWidth: number;
}

async function measureOverflow(page: Page): Promise<OverflowReport> {
  return page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
    bodyScrollWidth: document.body.scrollWidth,
    viewportWidth: window.innerWidth,
  }));
}

async function expectNoHorizontalOverflow(
  page: Page,
  label: string,
): Promise<void> {
  await expect
    .poll(async () => {
      const m = await measureOverflow(page);
      return Math.max(m.scrollWidth, m.bodyScrollWidth) <= m.clientWidth + 1;
    }, {
      timeout: 10_000,
      message: `Page should not overflow horizontally on a mobile viewport: ${label}`,
    })
    .toBe(true);
  const m = await measureOverflow(page);
  expect(
    Math.max(m.scrollWidth, m.bodyScrollWidth),
    `${label} overflowed horizontally (scrollWidth ${m.scrollWidth}, body ${m.bodyScrollWidth}, clientWidth ${m.clientWidth})`,
  ).toBeLessThanOrEqual(m.clientWidth + 1);
}

async function expectTouchTargets(locator: Locator, label: string) {
  const count = await locator.count();
  expect(count, `${label} should have at least one item`).toBeGreaterThan(0);
  for (let i = 0; i < count; i += 1) {
    const item = locator.nth(i);
    await expect(item).toBeVisible();
    const box = await item.boundingBox();
    expect(box, `${label} item ${i} should have a bounding box`).not.toBeNull();
    // WCAG 2.2 target size (minimum) is 24x24 CSS px; allow 0.5px rounding.
    expect(box!.height, `${label} item ${i} height`).toBeGreaterThanOrEqual(
      23.5,
    );
    expect(box!.width, `${label} item ${i} width`).toBeGreaterThanOrEqual(
      23.5,
    );
    // Every visible control must sit inside the viewport horizontally.
    expect(box!.x, `${label} item ${i} left edge`).toBeGreaterThanOrEqual(-1);
    expect(
      box!.x + box!.width,
      `${label} item ${i} right edge`,
    ).toBeLessThanOrEqual(390 + 1);
  }
}

test.describe("Mobile viewport (390x844, touch)", () => {
  test.use({
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    isMobile: true,
  });

  test("public pages, auth, scan workspace, report and methodology fit a phone viewport", async ({
    page,
  }) => {
    test.setTimeout(240_000);

    // ------------------------------------------------------------------
    // Public pages: no horizontal overflow, header nav touch targets work.
    // ------------------------------------------------------------------
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "CodeGuardian AI", level: 1 }),
    ).toBeVisible();
    const publicNav = page.locator('nav[aria-label="Primary"]');
    await expect(publicNav).toBeVisible();
    await expectTouchTargets(publicNav.locator("a"), "Public nav link");
    await expectNoHorizontalOverflow(page, "/ landing");

    // Skip link is the first keyboard stop and moves focus to <main>.
    await page.keyboard.press("Tab");
    const skipLink = page.locator(".cg-skip-link");
    await expect(skipLink).toBeFocused();
    await page.keyboard.press("Enter");
    await expect
      .poll(() =>
        page.evaluate(() => document.activeElement?.id ?? ""),
      )
      .toBe("main");

    await publicNav.getByRole("link", { name: "Methodology" }).click();
    await expect(page).toHaveURL(/\/methodology$/);
    await expect(
      page.getByRole("heading", { name: "Methodology", level: 1 }),
    ).toBeVisible();
    await expect(
      page.getByText("How CodeGuardian AI analyzes code", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Model card" }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page, "/methodology");

    await publicNav.getByRole("link", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/login$/);
    await expect(
      page.getByRole("heading", { name: "Sign in", level: 1 }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page, "/login");

    await publicNav.getByRole("link", { name: "Create account" }).click();
    await expect(page).toHaveURL(/\/register$/);
    await expect(
      page.getByRole("heading", { name: "Create account", level: 1 }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page, "/register");

    // ------------------------------------------------------------------
    // Register on the phone viewport -> dashboard.
    // ------------------------------------------------------------------
    const email = uniqueEmail("mobile");
    await page.locator('input[name="email"]').fill(email);
    await page.locator('input[name="display_name"]').fill("Mobile Tester");
    await page.locator('input[name="password"]').fill(E2E_PASSWORD);
    await page.locator('input[name="confirm_password"]').fill(E2E_PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(
      page.getByRole("heading", { name: "Dashboard", level: 1 }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page, "/app dashboard");

    const appNav = page.locator('nav[aria-label="App"]');
    await expect(appNav).toBeVisible();
    await expectTouchTargets(appNav.locator("a"), "App nav link");
    await expect(
      page.getByRole("button", { name: "Sign out" }),
    ).toBeVisible();

    // ------------------------------------------------------------------
    // New scan -> paste -> workspace tabs.
    // ------------------------------------------------------------------
    await appNav.getByRole("link", { name: "New scan" }).click();
    await expect(page).toHaveURL(/\/app\/scan\/new$/);
    await expect(
      page.getByRole("heading", { name: "New scan", level: 1 }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page, "/app/scan/new");

    await page.locator('input[name="filename"]').fill("buffer.c");
    const editor = page.locator('[aria-label="Source code"]');
    await editor.click();
    await page.keyboard.insertText(MOBILE_CODE);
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
    await expectNoHorizontalOverflow(page, "workspace Overview tab");
    await expectTouchTargets(
      page.locator('[role="tablist"] [role="tab"]'),
      "Workspace tab",
    );

    // Findings: open the first finding, inspect its detail, close it.
    await openWorkspaceTab(page, "Findings");
    const findingButtons = page.locator("button[data-finding-id]");
    await expect(findingButtons.first()).toBeVisible({ timeout: 30_000 });
    await expectNoHorizontalOverflow(page, "workspace Findings tab");
    const firstTitle = (await findingButtons.first().innerText()).trim();
    await findingButtons.first().click();
    const detail = page.getByRole("region", { name: firstTitle });
    await expect(detail).toBeVisible();
    await expect(
      detail.locator('[aria-label^="Source code for"]'),
    ).toBeVisible();
    await expectNoHorizontalOverflow(
      page,
      "workspace Findings detail open",
    );
    await detail
      .getByRole("button", { name: "Close finding details" })
      .click();
    await expect(detail).toBeHidden();

    // Functions: the function table and risk details fit.
    await openWorkspaceTab(page, "Functions");
    const functionTable = page.locator("table", {
      has: page.locator("caption", {
        hasText: "Functions analyzed in this scan",
      }),
    });
    await expect(functionTable).toBeVisible({ timeout: 30_000 });
    await expectNoHorizontalOverflow(page, "workspace Functions tab");
    await functionTable.getByRole("button", { name: "copy_name" }).click();
    await expect(
      page.getByRole("heading", { name: "copy_name", level: 3 }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(
      page,
      "workspace Functions detail open",
    );

    // Report: actions and preview fit; primary controls stay inside the viewport.
    await openWorkspaceTab(page, "Report");
    await expect(
      page.getByRole("heading", { name: "Report actions" }),
    ).toBeVisible({ timeout: 30_000 });
    await expect(
      page.getByRole("heading", { name: "Report preview" }),
    ).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(scanId).first()).toBeVisible();
    await expectNoHorizontalOverflow(page, "workspace Report tab");

    const printButton = page.getByRole("button", {
      name: "Print / Save as PDF",
    });
    const downloadButton = page.getByRole("button", {
      name: "Download JSON report",
    });
    const htmlLink = page.getByRole("link", { name: "Open printable HTML" });
    for (const control of [printButton, downloadButton, htmlLink]) {
      await expect(control).toBeVisible();
      const box = await control.boundingBox();
      expect(box).not.toBeNull();
      expect(box!.x).toBeGreaterThanOrEqual(-1);
      expect(box!.x + box!.width).toBeLessThanOrEqual(390 + 1);
    }

    // ------------------------------------------------------------------
    // Methodology from the app shell still fits on a phone.
    // ------------------------------------------------------------------
    await appNav.getByRole("link", { name: "Methodology" }).click();
    await expect(page).toHaveURL(/\/methodology$/);
    await expect(
      page.getByRole("heading", { name: "Methodology", level: 1 }),
    ).toBeVisible();
    await expect(page.getByText("0.5311").first()).toBeVisible({
      timeout: 30_000,
    });
    await expectNoHorizontalOverflow(page, "mobile /methodology from app nav");
  });
});
