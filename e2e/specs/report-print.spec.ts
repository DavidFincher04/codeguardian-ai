import { expect, test, type Page } from "@playwright/test";

import {
  openWorkspaceTab,
  registerViaUi,
  submitPasteScan,
  uniqueEmail,
} from "./helpers";

const PASTE_CODE = [
  "import subprocess",
  "",
  "def run_command(user_input):",
  "    return subprocess.run(user_input, shell=True)",
  "",
  "def evaluate(user_input):",
  "    return eval(user_input)",
  "",
].join("\n");

/**
 * Counts the stubbed `window.print()` calls across every frame that loaded the
 * printable report endpoint. The stub is installed with `addInitScript`, so it
 * runs before the report iframe's own document and replaces the native print
 * dialog (which cannot be driven by Playwright).
 */
async function printableFramePrintCalls(page: Page): Promise<number> {
  let total = 0;
  for (const frame of page.frames()) {
    if (!frame.url().includes("/report")) continue;
    try {
      total += await frame.evaluate(
        () =>
          (window as unknown as { __cgPrintCalls?: number }).__cgPrintCalls ??
          0,
      );
    } catch {
      // Frame may be navigating or detached; the poll will retry.
    }
  }
  return total;
}

test.describe("Printable report and browser PDF", () => {
  test("Print / Save as PDF loads the printable iframe, calls print, and the report renders to a valid PDF", async ({
    page,
    context,
  }) => {
    test.setTimeout(180_000);

    await registerViaUi(page, uniqueEmail("print"), "Print Tester");
    const scanId = await submitPasteScan(page, "vulnerable.py", PASTE_CODE);

    await openWorkspaceTab(page, "Report");
    await expect(
      page.getByRole("heading", { name: "Report actions" }),
    ).toBeVisible({ timeout: 30_000 });
    await expect(
      page.getByRole("heading", { name: "Report preview" }),
    ).toBeVisible({ timeout: 30_000 });

    const printButton = page.getByRole("button", {
      name: "Print / Save as PDF",
    });
    await expect(printButton).toBeVisible();
    await expect(
      page.getByText(
        "Use your browser's Print → Save as PDF; no server-side PDF is generated.",
      ),
    ).toBeVisible();

    const htmlLink = page.getByRole("link", { name: "Open printable HTML" });
    const href = await htmlLink.getAttribute("href");
    expect(href).toBe(`/api/v1/scans/${scanId}/report?format=html`);

    // Install the print stub before the iframe is created.
    await page.addInitScript(() => {
      const target = window as unknown as { __cgPrintCalls?: number };
      target.__cgPrintCalls = 0;
      window.print = () => {
        target.__cgPrintCalls = (target.__cgPrintCalls ?? 0) + 1;
      };
    });

    const popups: string[] = [];
    context.on("page", (popup) => {
      if (popup !== page) {
        popups.push(popup.url());
      }
    });

    await printButton.click();

    const printFrame = page.locator('iframe[title="Printable report"]');
    await expect(printFrame).toHaveCount(1);
    await expect(printFrame).toHaveAttribute(
      "src",
      `/api/v1/scans/${scanId}/report?format=html`,
    );

    // The hidden iframe loads the real printable report.
    const reportFrame = page.frameLocator('iframe[title="Printable report"]');
    await expect(reportFrame.locator("h1")).toContainText(
      "CodeGuardian AI",
      { timeout: 30_000 },
    );
    await expect(reportFrame.locator("body")).toContainText(scanId);
    await expect(reportFrame.locator("body")).toContainText(
      "demonstration signal",
    );

    // The iframe's onLoad handler calls print exactly once (the popup fallback
    // must not be used when print() is available).
    await expect
      .poll(() => printableFramePrintCalls(page), {
        timeout: 15_000,
        message: "Printable iframe should call window.print() once on load",
      })
      .toBe(1);
    expect(popups).toEqual([]);

    // Clicking the button again prints the already-open frame without
    // creating a second iframe.
    await printButton.click();
    await expect
      .poll(() => printableFramePrintCalls(page), {
        timeout: 15_000,
        message: "Second print click should call window.print() again",
      })
      .toBe(2);
    await expect(printFrame).toHaveCount(1);
    expect(popups).toEqual([]);

    // Open the same printable HTML in a top-level tab and render it to PDF
    // with Chromium's print pipeline (authenticated by the shared context).
    const reportPage = await context.newPage();
    try {
      await reportPage.goto(href as string, { waitUntil: "load" });
      await expect(reportPage.locator("h1")).toContainText(
        "CodeGuardian AI",
      );
      await expect(reportPage.locator("body")).toContainText(scanId);
      await expect(reportPage.locator("body")).toContainText(
        "demonstration signal",
      );

      await reportPage.emulateMedia({ media: "print" });
      const pdf = await reportPage.pdf({
        format: "A4",
        printBackground: true,
        margin: { top: "16mm", bottom: "16mm", left: "16mm", right: "16mm" },
      });

      expect(pdf.subarray(0, 5).toString("latin1")).toBe("%PDF-");
      expect(pdf.length).toBeGreaterThan(10_000);
      // Chromium's PDF writer emits uncompressed page objects; a scan with
      // findings, functions and methodology must span more than one page.
      const pageObjects = pdf
        .toString("latin1")
        .match(/\/Type\s*\/Page\b/g);
      expect(pageObjects?.length ?? 0).toBeGreaterThanOrEqual(2);
    } finally {
      await reportPage.close();
    }
  });
});
