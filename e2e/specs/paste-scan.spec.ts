import fs from "node:fs/promises";

import { expect, test } from "@playwright/test";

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
  'XSS_MARKER = "<img src=x onerror=alert(1)>"',
  "",
].join("\n");

test.describe("Paste-code scan journey", () => {
  test("paste Python, review a finding, download JSON and HTML report", async ({
    page,
  }) => {
    test.setTimeout(180_000);

    const dialogs: string[] = [];
    page.on("dialog", async (dialog) => {
      dialogs.push(dialog.message());
      await dialog.dismiss();
    });

    await registerViaUi(page, uniqueEmail("paste"), "Paste Tester");

    const scanId = await submitPasteScan(page, "vulnerable.py", PASTE_CODE);

    // Findings tab: list, open detail, highlighted code, escaped text.
    await openWorkspaceTab(page, "Findings");
    const findingButtons = page.locator("button[data-finding-id]");
    await expect(findingButtons.first()).toBeVisible({ timeout: 30_000 });
    const firstTitle = (
      await findingButtons.first().innerText()
    ).trim();
    await findingButtons.first().click();

    const detail = page.getByRole("region", { name: firstTitle });
    await expect(detail).toBeVisible();
    await expect(
      detail.getByRole("heading", { name: firstTitle, level: 3 }),
    ).toBeVisible();
    await expect(detail.getByText("Explanation")).toBeVisible();
    await expect(detail.getByText("Remediation")).toBeVisible();

    const codeViewer = detail.locator('[aria-label^="Source code for"]');
    await expect(codeViewer).toBeVisible();
    await expect(
      detail.locator('[data-highlighted="true"]').first(),
    ).toBeVisible();
    // Untrusted source text is rendered as escaped text, never as markup.
    await expect(codeViewer).toContainText(
      '<img src=x onerror=alert(1)>',
    );
    await expect(page.locator('img[src="x"]')).toHaveCount(0);
    expect(dialogs).toEqual([]);
    expect(await page.evaluate(() => (window as unknown as Record<string, unknown>).__xss)).toBeUndefined();

    await detail.getByRole("button", { name: "Close finding details" }).click();
    await expect(detail).toBeHidden();

    // Report tab: caveat copy, JSON download, printable HTML response.
    await openWorkspaceTab(page, "Report");
    await expect(
      page.getByRole("heading", { name: "Report actions" }),
    ).toBeVisible({ timeout: 30_000 });
    await expect(
      page.getByText(/Demo signal: risk bands are security-defect risk signals/i),
    ).toBeVisible();
    await expect(
      page.getByText(/demonstration signal, not a working detector/),
    ).toBeVisible();

    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download JSON report" }).click();
    const download = await downloadPromise;
    const suggested = download.suggestedFilename();
    expect(suggested).toMatch(/\.json$/);
    const savedPath = await download.path();
    expect(savedPath).toBeTruthy();
    const raw = await fs.readFile(savedPath as string, "utf-8");
    const report = JSON.parse(raw) as {
      report_version: string;
      scan: { id: string; status: string; model_version: string | null };
      summary: { findings_total: number; functions_total: number };
      findings: unknown[];
      methodology: { statement: string; limitations: string[] };
    };
    expect(report.report_version).toBe("1.0");
    expect(report.scan.id).toBe(scanId);
    // A Python-only paste scan does not run the C/C++ CAG model.
    expect(report.scan.model_version).toBeNull();
    expect(report.summary.findings_total).toBeGreaterThan(0);
    expect(report.findings.length).toBe(report.summary.findings_total);
    expect(report.methodology.statement.toLowerCase()).toContain(
      "demonstration",
    );
    expect(report.methodology.limitations.length).toBeGreaterThan(0);

    const htmlLink = page.getByRole("link", { name: "Open printable HTML" });
    const href = await htmlLink.getAttribute("href");
    expect(href).toBeTruthy();
    const htmlResponse = await page.request.get(
      new URL(href as string, page.url()).toString(),
    );
    expect(htmlResponse.status()).toBe(200);
    expect(htmlResponse.headers()["content-type"] ?? "").toContain("text/html");
    const html = await htmlResponse.text();
    expect(html).toContain(scanId);
    expect(html).toMatch(/demonstration/i);
    // The report must be self-contained: no external scripts, stylesheets,
    // images, iframes, CSS imports or url() references. Plain-text provenance
    // URLs in the model card are allowed because nothing fetches them.
    expect(html).not.toMatch(/<(?:script|link|img|iframe|object|embed)\b[^>]*\b(?:src|href)\s*=\s*["']?https?:/i);
    expect(html).not.toMatch(/@import\s+(?:url\()?["']?https?:/i);
    expect(html).not.toMatch(/url\(\s*["']?https?:/i);

    // Back to dashboard: the scan is listed.
    await page.getByRole("link", { name: "Dashboard", exact: true }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByText("No scans yet")).toHaveCount(0);
    await expect(
      page.getByRole("link", { name: `Open workspace for scan ${scanId}` }),
    ).toBeVisible();
  });
});
