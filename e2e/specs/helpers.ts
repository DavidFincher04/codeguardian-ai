import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Locator, type Page } from "@playwright/test";

export const E2E_PASSWORD = "E2ePassword!123";

const here = path.dirname(fileURLToPath(import.meta.url));
export const SAMPLE_PROJECT_DIR = path.resolve(
  here,
  "..",
  "..",
  "fixtures",
  "sample-project",
);

let sequence = 0;

export function uniqueEmail(prefix: string): string {
  sequence += 1;
  const stamp = `${Date.now()}-${process.pid}-${sequence}`;
  return `${prefix}-${stamp}@example.com`;
}

export function scanStatusValue(page: Page): Locator {
  return page
    .locator("dl > div")
    .filter({ has: page.locator("dt", { hasText: /^Status$/ }) })
    .locator("dd");
}

export async function registerViaUi(
  page: Page,
  email: string,
  displayName = "E2E Tester",
): Promise<void> {
  await page.goto("/register");
  await expect(page.getByRole("heading", { name: "Create account" })).toBeVisible();
  await page.locator('input[name="email"]').fill(email);
  await page.locator('input[name="display_name"]').fill(displayName);
  await page.locator('input[name="password"]').fill(E2E_PASSWORD);
  await page.locator('input[name="confirm_password"]').fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);
  await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();
}

export async function loginViaUi(
  page: Page,
  email: string,
  password: string,
): Promise<void> {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.locator('input[name="email"]').fill(email);
  await page.locator('input[name="password"]').fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

export async function signOut(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

export async function waitForTerminalScan(
  page: Page,
  timeout = 90_000,
): Promise<string> {
  const status = scanStatusValue(page);
  await expect(status).toHaveText(/Completed|Partial|Failed/, { timeout });
  return (await status.innerText()).trim();
}

export async function openWorkspaceTab(page: Page, name: string): Promise<void> {
  await page.getByRole("tab", { name }).click();
  await expect(page.getByRole("tab", { name })).toHaveAttribute(
    "aria-selected",
    "true",
  );
}

export async function submitPasteScan(
  page: Page,
  filename: string,
  code: string,
): Promise<string> {
  await page.goto("/app/scan/new");
  await expect(page.getByRole("heading", { name: "New scan" })).toBeVisible();
  await page.locator('input[name="filename"]').fill(filename);
  const editor = page.locator('[aria-label="Source code"]');
  await editor.click();
  await page.keyboard.insertText(code);
  await page.getByRole("button", { name: "Start scan" }).click();
  await expect(page).toHaveURL(/\/app\/scans\/[0-9a-f-]{36}$/, {
    timeout: 30_000,
  });
  const match = page.url().match(/\/app\/scans\/([0-9a-f-]{36})$/);
  if (!match) {
    throw new Error(`Unexpected scan URL: ${page.url()}`);
  }
  await waitForTerminalScan(page);
  return match[1];
}
