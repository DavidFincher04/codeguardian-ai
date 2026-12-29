import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { AnalyticsSummary, ScanListItem } from "@/lib/api/types";
import {
  authenticatedHandler,
  errorResponse,
  jsonResponse,
  mockFetch,
  renderRoutes,
} from "@/test/testUtils";

const SCAN_ID = "11111111-1111-4111-8111-111111111111";

function makeScan(overrides: Partial<ScanListItem> = {}): ScanListItem {
  return {
    id: SCAN_ID,
    status: "partial",
    stage: "done",
    progress: 100,
    source_kind: "files",
    created_at: "2026-12-27T10:00:00Z",
    started_at: "2026-12-27T10:00:01Z",
    completed_at: "2026-12-27T10:00:09Z",
    error_message: null,
    summary: {
      files_total: 5,
      files_scanned: 5,
      files_skipped: 0,
      findings_total: 9,
      findings_by_severity: {
        critical: 0,
        high: 3,
        medium: 5,
        low: 1,
        info: 0,
      },
      findings_by_source: { bandit: 5, semgrep: 4 },
      findings_by_language: { python: 5, javascript: 3, typescript: 1 },
      top_cwes: [
        { cwe: "CWE-79", count: 2 },
        { cwe: "CWE-95", count: 2 },
      ],
      functions_total: 5,
      functions_scored: 4,
      functions_skipped: 1,
      functions_failed: 0,
      functions_by_band: { low: 1, medium: 2, high: 1 },
      findings_capped: false,
      graph_mode: "full",
      diagnostics: [],
    },
    ...overrides,
  };
}

function makeAnalytics(
  overrides: Partial<AnalyticsSummary> = {},
): AnalyticsSummary {
  return {
    scans_total: 3,
    scans_completed: 1,
    scans_partial: 1,
    scans_failed: 0,
    scans_in_progress: 1,
    findings_total: 9,
    findings_by_severity: {
      critical: 0,
      high: 3,
      medium: 5,
      low: 1,
      info: 0,
    },
    findings_by_language: { python: 5, javascript: 3, typescript: 1 },
    top_cwes: [
      { cwe: "CWE-79", count: 2 },
      { cwe: "CWE-95", count: 2 },
    ],
    functions_scored: 4,
    functions_high_risk: 1,
    recent_scans: [],
    ...overrides,
  };
}

describe("DashboardPage", () => {
  it("renders stat cards, severity/language/top-CWE summaries and recent scans", async () => {
    const activeScan = makeScan({
      id: "22222222-2222-4222-8222-222222222222",
      status: "running",
      stage: "sast",
      progress: 42,
    });
    const scans = [activeScan, makeScan()];
    const analytics = makeAnalytics({ recent_scans: scans });
    mockFetch(
      authenticatedHandler((url) => {
        if (url.includes("/analytics/summary")) {
          return jsonResponse(analytics);
        }
        if (url.startsWith("/api/v1/scans?")) {
          return jsonResponse({
            items: scans,
            total: 2,
            limit: 20,
            offset: 0,
          });
        }
        return undefined;
      }),
    );

    renderRoutes("/app");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("High-risk functions")).toBeInTheDocument();

    const summary = screen.getByRole("region", { name: "Summary" });
    expect(within(summary).getByText("Total scans")).toBeInTheDocument();
    expect(within(summary).getByText("In progress")).toBeInTheDocument();
    expect(within(summary).getByText("High-risk functions")).toBeInTheDocument();
    expect(within(summary).getByText("4 functions scored")).toBeInTheDocument();

    expect(screen.getByText("CWE-79")).toBeInTheDocument();
    expect(screen.getByText("CWE-95")).toBeInTheDocument();
    expect(screen.getAllByText("CWE-79").length).toBeGreaterThanOrEqual(1);

    const recent = screen.getByRole("table", {
      name: "Recent scans, newest first",
    });
    expect(within(recent).getByText("Running")).toBeInTheDocument();
    expect(within(recent).getByText("Partial")).toBeInTheDocument();
    const progress = within(recent).getByRole("progressbar", {
      name: `Scan progress for ${activeScan.id}`,
    });
    expect(progress).toHaveAttribute("aria-valuenow", "42");
    expect(within(recent).getByText("Sast")).toBeInTheDocument();

    const link = within(recent).getByRole("link", {
      name: `Open workspace for scan ${SCAN_ID}`,
    });
    expect(link).toHaveAttribute("href", `/app/scans/${SCAN_ID}`);
  });

  it("shows the empty state when there are no scans", async () => {
    mockFetch(
      authenticatedHandler((url) => {
        if (url.includes("/analytics/summary")) {
          return jsonResponse(
            makeAnalytics({
              scans_total: 0,
              scans_completed: 0,
              scans_partial: 0,
              scans_failed: 0,
              scans_in_progress: 0,
              findings_total: 0,
              findings_by_severity: {
                critical: 0,
                high: 0,
                medium: 0,
                low: 0,
                info: 0,
              },
              findings_by_language: {},
              top_cwes: [],
              functions_scored: 0,
              functions_high_risk: 0,
            }),
          );
        }
        if (url.startsWith("/api/v1/scans?")) {
          return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
        }
        return undefined;
      }),
    );

    renderRoutes("/app");

    expect(
      await screen.findByRole("heading", { name: "No scans yet" }),
    ).toBeInTheDocument();
    expect(
      within(screen.getByRole("main"))
        .getByRole("link", { name: "New scan" })
        .getAttribute("href"),
    ).toBe("/app/scan/new");
  });

  it("shows accessible errors with retry when summary or scans fail", async () => {
    mockFetch(
      authenticatedHandler((url) => {
        if (url.includes("/analytics/summary")) {
          return errorResponse(500, "INTERNAL_ERROR", "Summary failed.");
        }
        if (url.startsWith("/api/v1/scans?")) {
          return errorResponse(500, "INTERNAL_ERROR", "Scans failed.");
        }
        return undefined;
      }),
    );

    renderRoutes("/app");

    expect(
      await screen.findByText("Could not load dashboard summary"),
    ).toBeInTheDocument();
    expect(
      await screen.findByText("Could not load recent scans"),
    ).toBeInTheDocument();
    expect(
      screen.getAllByRole("button", { name: "Try again" }).length,
    ).toBeGreaterThanOrEqual(1);
  });
});
