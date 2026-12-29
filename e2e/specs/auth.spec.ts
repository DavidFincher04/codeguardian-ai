import { expect, test } from "@playwright/test";

import {
  E2E_PASSWORD,
  loginViaUi,
  registerViaUi,
  signOut,
  uniqueEmail,
} from "./helpers";

test.describe("Authentication and protected routes", () => {
  test("anonymous visitors are redirected from /app to sign in", async ({
    page,
  }) => {
    await page.goto("/app");
    await expect(page).toHaveURL(/\/login\?next=%2Fapp$/);
    await expect(
      page.getByRole("heading", { name: "Sign in", level: 1 }),
    ).toBeVisible();
    await expect(page.locator('input[name="email"]')).toBeVisible();
  });

  test("register, empty dashboard, sign out, wrong password and sign back in", async ({
    page,
  }) => {
    const email = uniqueEmail("auth");

    await registerViaUi(page, email, "Auth Tester");

    // Empty dashboard for a brand-new account.
    await expect(page.getByText("No scans yet")).toBeVisible();
    await expect(page.getByText(email)).toBeVisible();

    await signOut(page);
    await expect(
      page.getByRole("heading", { name: "Sign in", level: 1 }),
    ).toBeVisible();

    // Wrong password: accessible error alert, still on /login.
    await loginViaUi(page, email, "WrongPassword!999");
    const alert = page.getByRole("alert").filter({ hasText: "Sign in failed" });
    await expect(alert).toBeVisible();
    await expect(alert).toContainText(
      "The email or password is incorrect. Check both fields and try again.",
    );
    await expect(page).toHaveURL(/\/login$/);

    // Correct password returns to the dashboard.
    await page.locator('input[name="password"]').fill(E2E_PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(
      page.getByRole("heading", { name: "Dashboard", level: 1 }),
    ).toBeVisible();
    await expect(page.getByText("No scans yet")).toBeVisible();
  });
});
