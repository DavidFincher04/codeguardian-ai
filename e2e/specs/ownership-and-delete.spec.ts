import { expect, test } from "@playwright/test";

import {
  E2E_PASSWORD,
  loginViaUi,
  registerViaUi,
  signOut,
  submitPasteScan,
  uniqueEmail,
} from "./helpers";

const SIMPLE_CODE = [
  "import subprocess",
  "",
  "def run(cmd):",
  "    return subprocess.run(cmd, shell=True)",
  "",
].join("\n");

test.describe("Ownership isolation and scan deletion", () => {
  test("another user cannot open the scan; the owner can cancel or confirm deletion", async ({
    page,
  }) => {
    test.setTimeout(180_000);

    const ownerEmail = uniqueEmail("owner");
    const otherEmail = uniqueEmail("other");

    // Owner creates a scan.
    await registerViaUi(page, ownerEmail, "Owner");
    const scanId = await submitPasteScan(page, "run.py", SIMPLE_CODE);
    const scanUrl = `/app/scans/${scanId}`;
    await signOut(page);

    // A different account sees the same not-found state (ownership 404).
    await registerViaUi(page, otherEmail, "Other");
    await page.goto(scanUrl);
    await expect(
      page.getByRole("heading", { name: "Scan not found" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Scan workspace", level: 1 }),
    ).toBeVisible();
    await expect(page.locator("button[data-finding-id]")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Delete scan" })).toHaveCount(0);
    await signOut(page);

    // Owner signs back in and deletes the scan with confirmation.
    await loginViaUi(page, ownerEmail, E2E_PASSWORD);
    await expect(page).toHaveURL(/\/app$/);
    await page.goto(scanUrl);
    await expect(page.getByRole("heading", { name: "Scan workspace" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Delete scan" })).toBeVisible();

    // Cancel keeps the scan.
    await page.getByRole("button", { name: "Delete scan" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await expect(
      dialog.getByRole("heading", { name: "Delete this scan?" }),
    ).toBeVisible();
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(dialog).toBeHidden();
    await expect(page).toHaveURL(new RegExp(`${scanUrl}$`));

    // Confirm deletes the scan and returns to the dashboard.
    await page.getByRole("button", { name: "Delete scan" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.getByRole("button", { name: "Delete permanently" }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByText("No scans yet")).toBeVisible();

    // The deleted scan is gone even for its owner.
    await page.goto(scanUrl);
    await expect(
      page.getByRole("heading", { name: "Scan not found" }),
    ).toBeVisible();
  });
});
