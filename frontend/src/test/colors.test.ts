import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import {
  colorCssVariables,
  confidenceColor,
  confidenceColors,
  edgeTypeColor,
  edgeTypeColors,
  nodeKindColor,
  nodeKindColors,
  riskBandColor,
  riskBandColors,
  scanStatusColor,
  scanStatusColors,
  severityColor,
  severityColors,
} from "@/lib/colors";
import type {
  Confidence,
  EdgeType,
  NodeKind,
  RiskBand,
  ScanStatus,
  Severity,
} from "@/lib/api/types";

const tokensCss = readFileSync(
  resolve(process.cwd(), "src/styles/tokens.css"),
  "utf8",
);

function expectDistinct(values: Record<string, string>) {
  const entries = Object.values(values);
  expect(new Set(entries).size).toBe(entries.length);
  for (const value of entries) {
    expect(value).toMatch(/^#[0-9a-f]{6}$/i);
  }
}

describe("semantic colour maps", () => {
  it("has a distinct colour for every severity", () => {
    const severities: Severity[] = [
      "critical",
      "high",
      "medium",
      "low",
      "info",
    ];
    expectDistinct(severityColors);
    for (const severity of severities) {
      expect(severityColor(severity)).toBe(severityColors[severity]);
    }
  });

  it("has a distinct colour for every risk band", () => {
    const bands: RiskBand[] = ["low", "medium", "high"];
    expectDistinct(riskBandColors);
    for (const band of bands) {
      expect(riskBandColor(band)).toBe(riskBandColors[band]);
    }
  });

  it("has a distinct colour for every confidence level", () => {
    const levels: Confidence[] = ["high", "medium", "low"];
    expectDistinct(confidenceColors);
    for (const level of levels) {
      expect(confidenceColor(level)).toBe(confidenceColors[level]);
    }
  });

  it("has a distinct colour for every scan status", () => {
    const statuses: ScanStatus[] = [
      "queued",
      "running",
      "completed",
      "partial",
      "failed",
    ];
    expectDistinct(scanStatusColors);
    for (const status of statuses) {
      expect(scanStatusColor(status)).toBe(scanStatusColors[status]);
    }
  });

  it("has a distinct colour for every edge type", () => {
    const types: EdgeType[] = ["ast", "cfg", "control", "data", "dom", "postdom"];
    expectDistinct(edgeTypeColors);
    for (const type of types) {
      expect(edgeTypeColor(type)).toBe(edgeTypeColors[type]);
    }
  });

  it("has a distinct colour for every node kind", () => {
    const kinds: NodeKind[] = [
      "entry",
      "exit",
      "declaration",
      "assignment",
      "call",
      "if",
      "loop",
      "switch",
      "return",
      "jump",
      "block-other",
      "expression-other",
    ];
    expectDistinct(nodeKindColors);
    for (const kind of kinds) {
      expect(nodeKindColor(kind)).toBe(nodeKindColors[kind]);
    }
  });

  it("maps every semantic colour to a CSS custom property defined in tokens.css", () => {
    const groups = [
      colorCssVariables.severity,
      colorCssVariables.riskBand,
      colorCssVariables.confidence,
      colorCssVariables.scanStatus,
      colorCssVariables.edgeType,
      colorCssVariables.nodeKind,
    ];
    for (const group of groups) {
      for (const [key, value] of Object.entries(group)) {
        expect(value, key).toMatch(/^var\(--color-[a-z-]+\)$/);
        const variableName = value.slice(4, -1);
        expect(tokensCss, `${key} -> ${variableName}`).toContain(
          `${variableName}:`,
        );
      }
    }
  });
});

describe("design tokens", () => {
  it("defines a monospace stack, focus styles and reduced-motion handling", () => {
    expect(tokensCss).toMatch(/--font-mono:/);
    expect(tokensCss).toMatch(/ui-monospace|SFMono-Regular|Consolas/);
    expect(tokensCss).toMatch(/--focus-ring|--color-focus/);
    expect(tokensCss).toContain("prefers-reduced-motion");
    expect(tokensCss).toMatch(/--color-code-bg/);
  });
});
