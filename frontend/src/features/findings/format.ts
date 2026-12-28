/** Formatting helpers for the Findings feature (owner W9). */

import type { FindingSource, Language, Severity } from "@/lib/api/types";

export const SEVERITY_ORDER: readonly Severity[] = [
  "critical",
  "high",
  "medium",
  "low",
  "info",
];

export const SEVERITY_LABELS: Readonly<Record<Severity, string>> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
  info: "Info",
};

export const SOURCE_ORDER: readonly FindingSource[] = ["bandit", "semgrep"];

export const SOURCE_LABELS: Readonly<Record<FindingSource, string>> = {
  bandit: "Bandit",
  semgrep: "Semgrep",
};

export const LANGUAGE_ORDER: readonly Language[] = [
  "python",
  "javascript",
  "typescript",
  "c",
  "cpp",
];

export const LANGUAGE_LABELS: Readonly<Record<Language, string>> = {
  python: "Python",
  javascript: "JavaScript",
  typescript: "TypeScript",
  c: "C",
  cpp: "C++",
};

/** "Line 16", "Lines 16-18" or a neutral fallback when no line is recorded. */
export function formatLineRange(
  startLine: number | null,
  endLine: number | null,
): string {
  if (startLine === null) {
    return "Line not specified";
  }
  if (endLine === null || endLine === startLine) {
    return `Line ${startLine}`;
  }
  return `Lines ${startLine}\u2013${endLine}`;
}

/** `file:line` location used in finding rows. */
export function formatFileLocation(
  filename: string,
  startLine: number | null,
): string {
  return startLine === null ? filename : `${filename}:${startLine}`;
}

/** Render any metadata value as text (never HTML). */
export function formatMetadataValue(value: unknown): string {
  if (typeof value === "string") {
    return value;
  }
  if (
    value === null ||
    typeof value === "number" ||
    typeof value === "boolean"
  ) {
    return String(value);
  }
  if (value === undefined) {
    return "";
  }
  try {
    return JSON.stringify(value, null, 2) ?? String(value);
  } catch {
    return String(value);
  }
}
