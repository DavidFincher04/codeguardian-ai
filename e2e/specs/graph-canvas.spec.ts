import fs from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import {
  SAMPLE_PROJECT_DIR,
  openWorkspaceTab,
  registerViaUi,
  uniqueEmail,
  waitForTerminalScan,
} from "./helpers";

const SAMPLE_FILES = fs
  .readdirSync(SAMPLE_PROJECT_DIR)
  .filter((name) => /\.(py|js|ts|c|cpp|h)$/i.test(name))
  .sort()
  .map((name) => path.join(SAMPLE_PROJECT_DIR, name));

interface CanvasLayerProbe {
  width: number;
  height: number;
  cssWidth: number;
  cssHeight: number;
  opaquePixels: number;
  hash: string;
}

interface CanvasProbe {
  canvasCount: number;
  paintedLayers: number;
  totalOpaquePixels: number;
  distinctColors: number;
  paintedWidth: number;
  paintedHeight: number;
  maxLayerOpaquePixels: number;
  maxCssWidth: number;
  maxCssHeight: number;
  signature: string;
  layers: CanvasLayerProbe[];
}

const EMPTY_PROBE: CanvasProbe = {
  canvasCount: 0,
  paintedLayers: 0,
  totalOpaquePixels: 0,
  distinctColors: 0,
  paintedWidth: 0,
  paintedHeight: 0,
  maxLayerOpaquePixels: 0,
  maxCssWidth: 0,
  maxCssHeight: 0,
  signature: "",
  layers: [],
};

/**
 * Reads the real 2D pixels Cytoscape draws into the layered canvases inside
 * `[data-testid="cytoscape-canvas"]`. This proves the graph was actually
 * rasterised (not just an empty element) without relying on brittle screenshot
 * baselines.
 */
async function probeCanvases(page: Page): Promise<CanvasProbe> {
  return page.evaluate(() => {
    const container = document.querySelector(
      '[data-testid="cytoscape-canvas"]',
    );
    const empty = {
      canvasCount: 0,
      paintedLayers: 0,
      totalOpaquePixels: 0,
      distinctColors: 0,
      paintedWidth: 0,
      paintedHeight: 0,
      maxLayerOpaquePixels: 0,
      maxCssWidth: 0,
      maxCssHeight: 0,
      signature: "",
      layers: [] as Array<{
        width: number;
        height: number;
        cssWidth: number;
        cssHeight: number;
        opaquePixels: number;
        hash: string;
      }>,
    };
    if (!container) {
      return empty;
    }
    const canvases = Array.from(container.querySelectorAll("canvas"));
    if (canvases.length === 0) {
      return empty;
    }

    const colors = new Set<number>();
    const hashParts: string[] = [];
    const layers: Array<{
      width: number;
      height: number;
      cssWidth: number;
      cssHeight: number;
      opaquePixels: number;
      hash: string;
    }> = [];

    let paintedLayers = 0;
    let totalOpaquePixels = 0;
    let maxLayerOpaquePixels = 0;
    let maxCssWidth = 0;
    let maxCssHeight = 0;
    let minX = Number.POSITIVE_INFINITY;
    let minY = Number.POSITIVE_INFINITY;
    let maxX = -1;
    let maxY = -1;

    for (const canvas of canvases) {
      const rect = canvas.getBoundingClientRect();
      const width = canvas.width;
      const height = canvas.height;
      maxCssWidth = Math.max(maxCssWidth, rect.width);
      maxCssHeight = Math.max(maxCssHeight, rect.height);

      let opaquePixels = 0;
      let hash = 2166136261 >>> 0;

      if (width > 0 && height > 0) {
        const ctx = canvas.getContext("2d");
        let data: Uint8ClampedArray | null = null;
        if (ctx) {
          try {
            data = ctx.getImageData(0, 0, width, height).data;
          } catch {
            data = null;
          }
        }
        if (data) {
          for (let y = 0; y < height; y += 1) {
            const row = y * width * 4;
            for (let x = 0; x < width; x += 1) {
              const i = row + x * 4;
              const r = data[i];
              const g = data[i + 1];
              const b = data[i + 2];
              const a = data[i + 3];

              hash ^= r;
              hash = Math.imul(hash, 16777619) >>> 0;
              hash ^= g;
              hash = Math.imul(hash, 16777619) >>> 0;
              hash ^= b;
              hash = Math.imul(hash, 16777619) >>> 0;
              hash ^= a;
              hash = Math.imul(hash, 16777619) >>> 0;

              if (a > 0) {
                opaquePixels += 1;
                if (colors.size < 4096) {
                  colors.add((r << 16) | (g << 8) | b);
                }
                if (x < minX) minX = x;
                if (x > maxX) maxX = x;
                if (y < minY) minY = y;
                if (y > maxY) maxY = y;
              }
            }
          }
        }
      }

      if (opaquePixels > 0) {
        paintedLayers += 1;
      }
      totalOpaquePixels += opaquePixels;
      maxLayerOpaquePixels = Math.max(maxLayerOpaquePixels, opaquePixels);
      hashParts.push(`${width}x${height}:${hash.toString(16)}`);
      layers.push({
        width,
        height,
        cssWidth: Math.round(rect.width),
        cssHeight: Math.round(rect.height),
        opaquePixels,
        hash: hash.toString(16),
      });
    }

    return {
      canvasCount: canvases.length,
      paintedLayers,
      totalOpaquePixels,
      distinctColors: colors.size,
      paintedWidth: maxX >= minX ? maxX - minX + 1 : 0,
      paintedHeight: maxY >= minY ? maxY - minY + 1 : 0,
      maxLayerOpaquePixels,
      maxCssWidth: Math.round(maxCssWidth),
      maxCssHeight: Math.round(maxCssHeight),
      signature: hashParts.join("|"),
      layers,
    };
  });
}

test.describe("CAG graph canvas rendering", () => {
  test("Cytoscape canvas is painted with varied pixels and repaints when a node is selected", async ({
    page,
  }) => {
    test.setTimeout(240_000);

    await registerViaUi(page, uniqueEmail("canvas"), "Canvas Tester");

    await page.goto("/app/scan/new");
    await expect(page.getByRole("heading", { name: "New scan" })).toBeVisible();
    await page.getByRole("tab", { name: "Upload files" }).click();
    await expect(
      page.getByText("Drag and drop source files here"),
    ).toBeVisible();

    expect(SAMPLE_FILES.length).toBeGreaterThanOrEqual(5);
    await page.locator('input[type="file"]').setInputFiles(SAMPLE_FILES);
    await page.getByRole("button", { name: "Start scan" }).click();
    await expect(page).toHaveURL(/\/app\/scans\/[0-9a-f-]{36}$/, {
      timeout: 30_000,
    });
    await waitForTerminalScan(page, 120_000);

    // Functions tab -> copy_name -> graph region with the live Cytoscape canvas.
    await openWorkspaceTab(page, "Functions");
    const functionTable = page.locator("table", {
      has: page.locator("caption", {
        hasText: "Functions analyzed in this scan",
      }),
    });
    await expect(functionTable).toBeVisible({ timeout: 30_000 });
    await functionTable.getByRole("button", { name: "copy_name" }).click();

    const graphRegion = page.getByRole("region", {
      name: "Function graph",
      exact: true,
    });
    await expect(graphRegion).toBeVisible({ timeout: 30_000 });
    await expect(graphRegion.getByLabel("Graph statistics")).toBeVisible({
      timeout: 30_000,
    });

    const canvasHost = graphRegion.locator('[data-testid="cytoscape-canvas"]');
    await expect(canvasHost).toBeVisible();
    await expect(canvasHost.locator("canvas").first()).toBeAttached({
      timeout: 30_000,
    });

    // Wait until Cytoscape has rasterised nodes/edges/labels: multiple canvas
    // layers, thousands of opaque pixels, several distinct colours and a
    // painted area that spans a meaningful part of the canvas.
    await expect
      .poll(
        async () => {
          const probe = await probeCanvases(page);
          return {
            hasCanvases: probe.canvasCount >= 1,
            painted: probe.paintedLayers >= 1,
            enoughPixels: probe.totalOpaquePixels >= 2000,
            enoughColors: probe.distinctColors >= 3,
            spread:
              probe.paintedWidth >= 80 &&
              probe.paintedHeight >= 80,
            sized: probe.maxCssWidth >= 200 && probe.maxCssHeight >= 200,
          };
        },
        {
          timeout: 30_000,
          message:
            "Cytoscape canvas should contain rasterised graph drawing with varied colours",
        },
      )
      .toEqual({
        hasCanvases: true,
        painted: true,
        enoughPixels: true,
        enoughColors: true,
        spread: true,
        sized: true,
      });

    const before = await probeCanvases(page);
    expect(before.signature).not.toBe("");
    expect(before.maxLayerOpaquePixels).toBeGreaterThanOrEqual(2000);
    expect(before.maxCssWidth).toBeGreaterThanOrEqual(200);
    expect(before.maxCssHeight).toBeGreaterThanOrEqual(200);
    for (const layer of before.layers) {
      expect(layer.width).toBeGreaterThan(0);
      expect(layer.height).toBeGreaterThan(0);
    }

    // Select the top attention node: the inspector opens and Cytoscape
    // re-centres/zooms and highlights the node, which must repaint the canvas.
    const topNodeButton = graphRegion
      .locator("ol button[aria-pressed]")
      .first();
    await expect(topNodeButton).toBeVisible({ timeout: 30_000 });
    await topNodeButton.click();
    await expect(topNodeButton).toHaveAttribute("aria-pressed", "true");
    await expect(
      graphRegion.getByText("Select a node or edge in the graph"),
    ).toHaveCount(0);
    await expect(graphRegion.locator("code").first()).toBeVisible();

    await expect
      .poll(async () => (await probeCanvases(page)).signature, {
        timeout: 15_000,
        message: "Canvas pixels should change after selecting a node",
      })
      .not.toBe(before.signature);

    // The canvas is still a valid, populated drawing after the selection.
    const after = await probeCanvases(page);
    expect(after.canvasCount).toBe(before.canvasCount);
    expect(after.totalOpaquePixels).toBeGreaterThanOrEqual(2000);
    expect(after.distinctColors).toBeGreaterThanOrEqual(3);
    expect(after.paintedWidth).toBeGreaterThanOrEqual(80);
    expect(after.paintedHeight).toBeGreaterThanOrEqual(80);
    expect(after.signature).not.toBe(before.signature);
  });
});

// Keep the empty probe referenced so TypeScript consumers can reuse the shape.
export type { CanvasProbe };
export { EMPTY_PROBE };
