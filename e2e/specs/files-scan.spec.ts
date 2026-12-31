import fs from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

import {
  SAMPLE_PROJECT_DIR,
  openWorkspaceTab,
  registerViaUi,
  scanStatusValue,
  uniqueEmail,
  waitForTerminalScan,
} from "./helpers";

const SAMPLE_FILES = fs
  .readdirSync(SAMPLE_PROJECT_DIR)
  .filter((name) => /\.(py|js|ts|c|cpp|h)$/i.test(name))
  .sort()
  .map((name) => path.join(SAMPLE_PROJECT_DIR, name));

test.describe("File-upload scan journey", () => {
  test("upload sample project, inspect findings, functions, graph table and methodology", async ({
    page,
  }) => {
    test.setTimeout(240_000);

    await registerViaUi(page, uniqueEmail("files"), "Files Tester");

    await page.goto("/app/scan/new");
    await expect(page.getByRole("heading", { name: "New scan" })).toBeVisible();
    await page.getByRole("tab", { name: "Upload files" }).click();
    await expect(
      page.getByText("Drag and drop source files here"),
    ).toBeVisible();

    expect(SAMPLE_FILES.length).toBeGreaterThanOrEqual(5);
    await page.locator('input[type="file"]').setInputFiles(SAMPLE_FILES);
    await expect(page.getByText("Selected files", { exact: true })).toBeVisible();
    for (const file of SAMPLE_FILES) {
      await expect(
        page.getByText(path.basename(file), { exact: true }),
      ).toBeVisible();
    }

    await page.getByRole("button", { name: "Start scan" }).click();
    await expect(page).toHaveURL(/\/app\/scans\/[0-9a-f-]{36}$/, {
      timeout: 30_000,
    });
    const scanId = page.url().split("/").pop() as string;

    const status = await waitForTerminalScan(page, 120_000);
    // The fixture includes a goto function that the CAG builder skips, so the
    // terminal status is partial with usable output.
    expect(status).toBe("Partial");
    await expect(scanStatusValue(page)).toHaveText("Partial");

    // Overview shows the summary and the skipped-function diagnostic.
    await expect(page.getByRole("heading", { name: "Scan summary" })).toBeVisible();
    await expect(page.getByText(/UNSUPPORTED_CONSTRUCT/).first()).toBeVisible();

    // Findings: list, filters, detail, close.
    await openWorkspaceTab(page, "Findings");
    const findingButtons = page.locator("button[data-finding-id]");
    await expect(findingButtons.first()).toBeVisible({ timeout: 30_000 });
    expect(await findingButtons.count()).toBeGreaterThan(0);
    await expect(page.getByText(/Showing 1–\d+ of \d+ findings/)).toBeVisible();

    const firstFindingTitle = (await findingButtons.first().innerText()).trim();
    await findingButtons.first().click();
    const findingDetail = page.getByRole("region", {
      name: firstFindingTitle,
    });
    await expect(findingDetail).toBeVisible();
    await expect(
      findingDetail.getByRole("heading", { name: firstFindingTitle, level: 3 }),
    ).toBeVisible();
    await expect(
      findingDetail.locator('[aria-label^="Source code for"]'),
    ).toBeVisible();
    await findingDetail
      .getByRole("button", { name: "Close finding details" })
      .click();
    await expect(findingDetail).toBeHidden();

    // Functions: scored + skipped risk bands, detail panel, graph explorer.
    await openWorkspaceTab(page, "Functions");
    const functionTable = page.locator("table", {
      has: page.locator("caption", { hasText: "Functions analyzed in this scan" }),
    });
    await expect(functionTable).toBeVisible({ timeout: 30_000 });
    await expect(functionTable.locator("tbody tr").first()).toBeVisible();
    const rowCount = await functionTable.locator("tbody tr").count();
    expect(rowCount).toBeGreaterThanOrEqual(5);

    // Skipped function from the fixture.
    await functionTable.getByRole("button", { name: "cleanup_example" }).click();
    await expect(
      page.getByRole("heading", { name: "cleanup_example", level: 3 }),
    ).toBeVisible();
    await expect(
      page.getByText("This function was skipped by risk scoring"),
    ).toBeVisible();
    await expect(page.getByText("Insufficient evidence").first()).toBeVisible();
    await page.getByRole("button", { name: "Close function details" }).click();
    await expect(
      page.getByRole("heading", { name: "cleanup_example", level: 3 }),
    ).toHaveCount(0);

    // Scored function: opens the detail panel with its graph.
    await functionTable.getByRole("button", { name: "copy_name" }).click();
    await expect(
      page.getByRole("heading", { name: "copy_name", level: 3 }),
    ).toBeVisible();
    await expect(page.getByText("cag-gnn-v1").first()).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Diagnostics" }),
    ).toBeVisible();

    const graphRegion = page.getByRole("region", {
      name: "Function graph",
      exact: true,
    });
    await expect(graphRegion).toBeVisible({ timeout: 30_000 });
    await expect(graphRegion.getByLabel("Function")).toHaveValue(/.+/);
    await expect(graphRegion.getByLabel("Graph statistics")).toBeVisible({
      timeout: 30_000,
    });
    await expect(graphRegion.getByRole("heading", { name: "Inspector" })).toBeVisible();

    // Table fallback: node and edge tables, select a node and inspect it.
    await graphRegion.getByRole("button", { name: "Table", exact: true }).click();
    const nodeTable = graphRegion.locator("table", {
      has: page.locator("th", { hasText: "Kind" }),
    });
    await expect(nodeTable).toBeVisible();
    await expect(
      nodeTable.locator("thead").getByText("Attention", { exact: true }),
    ).toBeVisible();
    const firstNodeButton = nodeTable.locator("tbody tr button").first();
    const nodeId = (await firstNodeButton.innerText()).trim();
    await firstNodeButton.click();
    await expect(
      graphRegion.getByText("Select a node or edge in the graph"),
    ).toHaveCount(0);
    await expect(graphRegion.locator("code", { hasText: nodeId }).first()).toBeVisible();

    // Report tab: preview and caveat.
    await openWorkspaceTab(page, "Report");
    await expect(
      page.getByRole("heading", { name: "Report actions" }),
    ).toBeVisible({ timeout: 30_000 });
    await expect(
      page.getByText(/demonstration signal, not a working detector/),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Report preview" }),
    ).toBeVisible();
    await expect(page.getByText(scanId).first()).toBeVisible();

    // Public methodology page: real model card numbers and rule summary.
    await page.goto("/methodology");
    await expect(
      page.getByRole("heading", { name: "Model card" }),
    ).toBeVisible();
    await expect(page.getByText("0.5311").first()).toBeVisible({
      timeout: 30_000,
    });
    await expect(page.getByText("0.5078").first()).toBeVisible();
    await expect(
      page
        .getByText(
          /treat risk bands as a demonstration signal rather than a working vulnerability detector/,
        )
        .first(),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Active rule summary" }),
    ).toBeVisible();
    await expect(page.getByText(/Semgrep OSS local rules/).first()).toBeVisible();
  });
});
