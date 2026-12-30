import { QueryClient } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { queryKeys } from "@/lib/api";
import type {
  AnalyticsSummary,
  Diagnostic,
  ScanDetail,
  ScanFileList,
  ScanSummary,
} from "@/lib/api/types";
import {
  authenticatedHandler,
  emptyResponse,
  errorResponse,
  jsonResponse,
  mockFetch,
  renderRoutes,
} from "@/test/testUtils";

vi.mock("@/features/report/ReportTab", () => ({
  ReportTab: ({ scanId }: { scanId: string }) => (
    <section aria-label="Report tab test double">
      <h2>Scan report</h2>
      <p>Report for {scanId}</p>
    </section>
  ),
}));

const SCAN_ID = "11111111-1111-4111-8111-111111111111";

function makeSummary(overrides: Partial<ScanSummary> = {}): ScanSummary {
  return {
    files_total: 2,
    files_scanned: 2,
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
    ...overrides,
  };
}

function makeScanDetail(overrides: Partial<ScanDetail> = {}): ScanDetail {
  return {
    id: SCAN_ID,
    status: "completed",
    stage: "done",
    progress: 100,
    source_kind: "files",
    created_at: "2026-12-27T10:00:00Z",
    started_at: "2026-12-27T10:00:01Z",
    completed_at: "2026-12-27T10:00:09Z",
    error_message: null,
    summary: makeSummary(),
    engine_version: "0.1.0",
    model_version: "cag-gnn-v1",
    files: [
      {
        id: "a1000000-0000-4000-8000-000000000001",
        filename: "vulnerable.py",
        language: "python",
        size_bytes: 1117,
        sha256:
          "39c4c9ab19a7855ff7d894230882dc0fae9d3df3479097bee17f4aecf62810bd",
      },
      {
        id: "a1000000-0000-4000-8000-000000000002",
        filename: "app.js",
        language: "javascript",
        size_bytes: 803,
        sha256:
          "205b2d891ab4a3869f6e35f2a781d75d03127431290583eeddab8b9ee9c129c8",
      },
    ],
    ...overrides,
  };
}

function makeAnalytics(): AnalyticsSummary {
  return {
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
    recent_scans: [],
  };
}

function makeDiagnostic(overrides: Partial<Diagnostic> = {}): Diagnostic {
  return {
    code: "UNSUPPORTED_CONSTRUCT",
    severity: "warning",
    stage: "cag",
    message: "Function skipped: unsupported construct goto is not supported.",
    filename: "vulnerable.py",
    function_name: "cleanup_example",
    ...overrides,
  };
}

function emptyFindingsPage() {
  return { items: [], total: 0, limit: 20, offset: 0 };
}

function emptyFiles(): ScanFileList {
  return { items: [] };
}

async function flushTimers(ms = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

afterEach(() => {
  vi.useRealTimers();
});

describe("ScanWorkspacePage", () => {
  it("polls active scans every 2 seconds, stops at a terminal status and invalidates result queries", async () => {
    vi.useFakeTimers();
    const invalidateSpy = vi.spyOn(
      QueryClient.prototype,
      "invalidateQueries",
    );
    const responses = [
      makeScanDetail({
        status: "queued",
        stage: "queued",
        progress: 5,
        started_at: null,
        completed_at: null,
      }),
      makeScanDetail({
        status: "running",
        stage: "sast",
        progress: 45,
        completed_at: null,
      }),
      makeScanDetail({ status: "completed", stage: "done", progress: 100 }),
    ];
    let scanCalls = 0;
    mockFetch(
      authenticatedHandler((url, init) => {
        if (
          url === `/api/v1/scans/${SCAN_ID}` &&
          (init.method ?? "GET") === "GET"
        ) {
          const response = responses[Math.min(scanCalls, responses.length - 1)];
          scanCalls += 1;
          return jsonResponse(response);
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}`);
    await flushTimers(0);
    await flushTimers(0);
    await flushTimers(0);

    expect(scanCalls).toBe(1);
    expect(
      screen.getByRole("heading", { name: "Scan in progress" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("progressbar", { name: "Scan progress" }),
    ).toHaveAttribute("aria-valuenow", "5");
    expect(screen.getAllByText("Queued").length).toBeGreaterThan(0);

    await flushTimers(1999);
    expect(scanCalls).toBe(1);

    await flushTimers(1);
    await act(async () => {
      for (let i = 0; i < 10; i += 1) {
        await Promise.resolve();
      }
    });
    await flushTimers(1);
    await flushTimers(1);
    await flushTimers(1);
    expect(scanCalls).toBe(2);
    expect(
      screen.getByRole("progressbar", { name: "Scan progress" }),
    ).toHaveAttribute("aria-valuenow", "45");
    expect(screen.getByText("Stage: Sast")).toBeInTheDocument();

    await flushTimers(2000);
    await flushTimers(1);
    await flushTimers(1);
    await flushTimers(1);
    expect(scanCalls).toBe(3);
    expect(
      screen.queryByRole("heading", { name: "Scan in progress" }),
    ).toBeNull();
    expect(
      screen.getByRole("tablist", { name: "Scan workspace sections" }),
    ).toBeInTheDocument();

    const invalidatedKeys = invalidateSpy.mock.calls.map(
      ([filters]) => filters?.queryKey,
    );
    expect(invalidatedKeys).toContainEqual(queryKeys.findings.all(SCAN_ID));
    expect(invalidatedKeys).toContainEqual(queryKeys.functions.list(SCAN_ID));
    expect(invalidatedKeys).toContainEqual(queryKeys.report.json(SCAN_ID));
    expect(invalidatedKeys).toContainEqual(queryKeys.analytics.summary());

    await flushTimers(10000);
    expect(scanCalls).toBe(3);
  });

  it("shows the failed scan alert with the error message", async () => {
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(
            makeScanDetail({
              status: "failed",
              stage: "failed",
              progress: 60,
              completed_at: "2026-12-27T10:00:05Z",
              error_message: "Worker crashed while running Semgrep.",
              summary: makeSummary({ diagnostics: [makeDiagnostic()] }),
            }),
          );
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}`);

    expect(await screen.findByText("Scan failed")).toBeInTheDocument();
    expect(
      screen.getByText("Worker crashed while running Semgrep."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Scan in progress" }),
    ).toBeNull();
    expect(screen.queryByText("Scan completed with limitations")).toBeNull();
  });

  it("shows the partial-scan diagnostics banner and overview limitation copy", async () => {
    const diagnostic = makeDiagnostic();
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(
            makeScanDetail({
              status: "partial",
              summary: makeSummary({ diagnostics: [diagnostic] }),
            }),
          );
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}`);

    expect(
      await screen.findByText("Scan completed with limitations"),
    ).toBeInTheDocument();
    expect(
      screen.getAllByText(diagnostic.message).length,
    ).toBeGreaterThanOrEqual(1);

    expect(
      screen.getByRole("heading", { name: "Scan summary" }),
    ).toBeInTheDocument();
    expect(screen.getByText("2 / 2")).toBeInTheDocument();
    expect(screen.getByText("4 / 5")).toBeInTheDocument();
    expect(screen.getByText("Full")).toBeInTheDocument();
    expect(screen.getByText("No files skipped")).toBeInTheDocument();

    expect(
      screen.getByRole("heading", { name: "Findings by severity" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Findings by source" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Findings by language" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Functions by risk band" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Demo signal:/)).toBeInTheDocument();
    expect(screen.getByText("High (demo)")).toBeInTheDocument();
    expect(screen.getByText("Insufficient evidence")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Top CWEs" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Diagnostics (1)" }),
    ).toBeInTheDocument();

    const filesTable = screen.getByRole("table", {
      name: "Files included in this scan",
    });
    expect(within(filesTable).getByText("vulnerable.py")).toBeInTheDocument();
    expect(within(filesTable).getByText("app.js")).toBeInTheDocument();
    expect(within(filesTable).getByText("1.1 KB")).toBeInTheDocument();

    expect(
      screen.getByText(
        /CAG risk is a function-level security-defect signal, not a specific CWE or proof of exploitability\./,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Submitted code is analyzed as text only and is never executed or compiled\./),
    ).toBeInTheDocument();
  });

  it("shows the lite graph mode in the overview", async () => {
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(
            makeScanDetail({
              summary: makeSummary({ graph_mode: "lite" }),
            }),
          );
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}`);

    expect(await screen.findByText("Lite")).toBeInTheDocument();
    expect(
      screen.getByText("Lite graph omits data edges"),
    ).toBeInTheDocument();
  });

  it("honours ?tab= deep links and clears the finding param when changing tabs", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScanDetail());
        }
        if (url.startsWith(`/api/v1/scans/${SCAN_ID}/findings`)) {
          return jsonResponse(emptyFindingsPage());
        }
        if (url === `/api/v1/scans/${SCAN_ID}/functions`) {
          return jsonResponse({ items: [], total: 0 });
        }
        if (url === `/api/v1/scans/${SCAN_ID}/files`) {
          return jsonResponse(emptyFiles());
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes(
      `/app/scans/${SCAN_ID}?tab=findings&finding=missing`,
    );

    const reportTab = await screen.findByRole("tab", { name: "Report" });
    expect(reportTab).toHaveAttribute("aria-selected", "false");
    const findingsTab = screen.getByRole("tab", { name: "Findings" });
    expect(findingsTab).toHaveAttribute("aria-selected", "true");

    await user.click(screen.getByRole("tab", { name: "Functions" }));
    await waitFor(() => {
      expect(location()).toBe(`/app/scans/${SCAN_ID}?tab=functions`);
    });
    expect(
      await screen.findByText("No functions analyzed"),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Report" }));
    await waitFor(() => {
      expect(location()).toBe(`/app/scans/${SCAN_ID}?tab=report`);
    });
    expect(await screen.findByText("Scan report")).toBeInTheDocument();
    expect(
      screen.getByText(`Report for ${SCAN_ID}`),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Overview" }));
    await waitFor(() => {
      expect(location()).toBe(`/app/scans/${SCAN_ID}?tab=overview`);
    });
    expect(
      screen.getByRole("heading", { name: "Scan summary" }),
    ).toBeInTheDocument();
  });

  it("renders the not-found state for a missing scan", async () => {
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return errorResponse(404, "NOT_FOUND", "Scan not found.");
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}`);

    expect(await screen.findByText("Scan not found")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 1, name: "Scan workspace" }),
    ).toBeInTheDocument();
    const backLink = screen.getByRole("link", { name: "Back to dashboard" });
    expect(backLink).toHaveAttribute("href", "/app");
  });

  it("shows a retryable error state when the scan request fails", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          attempts += 1;
          if (attempts === 1) {
            return errorResponse(500, "INTERNAL_ERROR", "Something went wrong.");
          }
          return jsonResponse(makeScanDetail());
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}`);

    expect(
      await screen.findByText("Could not load scan"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("heading", { name: "Scan summary" }),
    ).toBeInTheDocument();
    expect(attempts).toBe(2);
  });

  it("opens a confirmation dialog, cancels with Escape and restores focus", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScanDetail());
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}`);
    const deleteButton = await screen.findByRole("button", {
      name: "Delete scan",
    });
    await user.click(deleteButton);

    const dialog = screen.getByRole("dialog", { name: "Delete this scan?" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(
      within(dialog).getByRole("button", { name: "Cancel" }),
    ).toHaveFocus();

    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(
      screen.queryByRole("dialog", { name: "Delete this scan?" }),
    ).toBeNull();
    await waitFor(() => {
      expect(deleteButton).toHaveFocus();
    });
  });

  it("deletes a scan after confirmation, invalidates caches and navigates to the dashboard", async () => {
    const user = userEvent.setup();
    const invalidateSpy = vi.spyOn(
      QueryClient.prototype,
      "invalidateQueries",
    );
    const removeSpy = vi.spyOn(QueryClient.prototype, "removeQueries");
    const fetchMock = mockFetch(
      authenticatedHandler((url, init) => {
        if (
          url === `/api/v1/scans/${SCAN_ID}` &&
          init.method === "DELETE"
        ) {
          return emptyResponse(204);
        }
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScanDetail());
        }
        if (url.startsWith("/api/v1/analytics/summary")) {
          return jsonResponse(makeAnalytics());
        }
        if (url.startsWith("/api/v1/scans?")) {
          return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes(`/app/scans/${SCAN_ID}`);
    await user.click(
      await screen.findByRole("button", { name: "Delete scan" }),
    );

    const dialog = screen.getByRole("dialog", { name: "Delete this scan?" });
    await user.click(
      within(dialog).getByRole("button", { name: "Delete permanently" }),
    );

    await waitFor(() => {
      expect(location()).toBe("/app");
    });
    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();

    const deleteCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input) === `/api/v1/scans/${SCAN_ID}` &&
        init?.method === "DELETE",
    );
    expect(deleteCall).toBeTruthy();

    expect(removeSpy.mock.calls.map(([filters]) => filters?.queryKey)).toContainEqual(
      queryKeys.scan.detail(SCAN_ID),
    );
    const invalidatedKeys = invalidateSpy.mock.calls.map(
      ([filters]) => filters?.queryKey,
    );
    expect(invalidatedKeys).toContainEqual(queryKeys.scans.all());
    expect(invalidatedKeys).toContainEqual(queryKeys.analytics.summary());
    expect(invalidatedKeys).toContainEqual(queryKeys.findings.all(SCAN_ID));
    expect(invalidatedKeys).toContainEqual(queryKeys.functions.list(SCAN_ID));
    expect(invalidatedKeys).toContainEqual(queryKeys.report.json(SCAN_ID));
  });

  it("keeps the dialog open and shows an error when deletion fails", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url, init) => {
        if (
          url === `/api/v1/scans/${SCAN_ID}` &&
          init.method === "DELETE"
        ) {
          return errorResponse(500, "INTERNAL_ERROR", "Delete failed.");
        }
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScanDetail());
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes(`/app/scans/${SCAN_ID}`);
    await user.click(
      await screen.findByRole("button", { name: "Delete scan" }),
    );
    const dialog = screen.getByRole("dialog", { name: "Delete this scan?" });
    await user.click(
      within(dialog).getByRole("button", { name: "Delete permanently" }),
    );

    expect(
      await within(dialog).findByText("Could not delete scan"),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(
        "The scan could not be deleted. Please try again.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("dialog", { name: "Delete this scan?" }),
    ).toBeInTheDocument();
    expect(location()).toBe(`/app/scans/${SCAN_ID}`);
  });
});
