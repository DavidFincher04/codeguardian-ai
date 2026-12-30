import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ScanDetail, ScanReport } from "@/lib/api/types";
import {
  errorResponse,
  jsonResponse,
  mockFetch,
} from "@/test/testUtils";

import sampleReportJson from "../../../../../fixtures/sample-report.json";
import sampleScanDetailJson from "../../../../../fixtures/sample-scan-detail.json";

import { ReportTab } from "../ReportTab";

const SCAN_ID = "11111111-1111-4111-8111-111111111111";
const SCAN_URL = `/api/v1/scans/${SCAN_ID}`;
const REPORT_JSON_URL = `/api/v1/scans/${SCAN_ID}/report?format=json`;
const REPORT_HTML_URL = `/api/v1/scans/${SCAN_ID}/report?format=html`;

const sampleReport = sampleReportJson as unknown as ScanReport;
const sampleScanDetail = sampleScanDetailJson as unknown as ScanDetail;

function renderTab(scanId: string = SCAN_ID) {
  return render(
    <MemoryRouter
      initialEntries={["/app/scans/" + scanId]}
      future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
    >
      <ReportTab scanId={scanId} />
    </MemoryRouter>,
  );
}

function runningScan(overrides: Partial<ScanDetail> = {}): ScanDetail {
  return {
    ...sampleScanDetail,
    status: "running",
    stage: "cag",
    progress: 42,
    completed_at: null,
    error_message: null,
    ...overrides,
  };
}

function emptyReport(): ScanReport {
  const report = structuredClone(sampleReport);
  report.findings = [];
  report.functions = [];
  report.summary.files_total = 1;
  report.summary.files_scanned = 1;
  report.summary.files_skipped = 0;
  report.summary.findings_total = 0;
  report.summary.findings_by_severity = {
    critical: 0,
    high: 0,
    medium: 0,
    low: 0,
    info: 0,
  };
  report.summary.findings_by_source = { bandit: 0, semgrep: 0 };
  report.summary.findings_by_language = {};
  report.summary.top_cwes = [];
  report.summary.functions_total = 0;
  report.summary.functions_scored = 0;
  report.summary.functions_skipped = 0;
  report.summary.functions_failed = 0;
  report.summary.functions_by_band = { low: 0, medium: 0, high: 0 };
  report.summary.diagnostics = [];
  return report;
}

async function settle(): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
}

describe("ReportTab", () => {
  describe("terminal scan report actions and content", () => {
    it("renders metadata, summary, actions, URLs and the PDF note", async () => {
      mockFetch((url) => {
        if (url === SCAN_URL) return jsonResponse(sampleScanDetail);
        if (url === REPORT_JSON_URL) return jsonResponse(sampleReport);
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();

      expect(
        await screen.findByRole("heading", { name: "Report actions" }),
      ).toBeInTheDocument();

      // Metadata and summary.
      expect(screen.getByText("Scan metadata")).toBeInTheDocument();
      expect(screen.getByText("Summary")).toBeInTheDocument();
      expect(screen.getAllByText(SCAN_ID).length).toBeGreaterThan(0);
      expect(screen.getAllByText("0.1.0").length).toBeGreaterThan(0);
      expect(screen.getAllByText("cag-gnn-v1").length).toBeGreaterThan(0);
      expect(screen.getAllByText("Full graph").length).toBeGreaterThan(0);
      expect(screen.getAllByText("Uploaded files").length).toBeGreaterThan(0);
      expect(screen.getByText("2026-12-27 10:00:00 UTC")).toBeInTheDocument();
      expect(screen.getByText("Findings by severity")).toBeInTheDocument();
      expect(screen.getByText("Findings by source")).toBeInTheDocument();
      expect(screen.getByText("Findings by language")).toBeInTheDocument();
      expect(screen.getByText("Functions by risk band")).toBeInTheDocument();
      expect(
        screen.getByText(/Demo signal:/),
      ).toBeInTheDocument();
      expect(screen.getByText("High (demo)")).toBeInTheDocument();
      expect(screen.getByText("Insufficient evidence")).toBeInTheDocument();

      // Actions.
      const downloadButton = screen.getByRole("button", {
        name: "Download JSON report",
      });
      expect(downloadButton).toBeEnabled();

      const htmlLink = screen.getByRole("link", {
        name: "Open printable HTML",
      });
      expect(htmlLink).toHaveAttribute("href", REPORT_HTML_URL);
      expect(htmlLink).toHaveAttribute("target", "_blank");
      expect(htmlLink).toHaveAttribute("rel", "noopener noreferrer");

      expect(
        screen.getByRole("button", { name: "Print or save as PDF" }),
      ).toBeInTheDocument();
      expect(
        screen.getByText(
          "Use your browser's Print → Save as PDF; no server-side PDF is generated.",
        ),
      ).toBeInTheDocument();

      // Report preview loaded from the JSON report endpoint.
      expect(
        await screen.findByRole("heading", { name: "Report preview" }),
      ).toBeInTheDocument();
      expect(
        await screen.findByText("Dynamic code execution via eval"),
      ).toBeInTheDocument();
      expect(screen.getByText("copy_name")).toBeInTheDocument();
      expect(screen.getByText(/Report version 1\.0/)).toBeInTheDocument();
    });

    it("downloads JSON as a blob with the server filename", async () => {
      const fetchMock = mockFetch((url, init) => {
        if (url === SCAN_URL) return jsonResponse(sampleScanDetail);
        if (url === REPORT_JSON_URL) {
          const headers = init.headers;
          if (headers instanceof Headers) {
            // Preview request via api.reports.reportJson.
            return jsonResponse(sampleReport);
          }
          return new Response(JSON.stringify(sampleReport), {
            status: 200,
            headers: {
              "Content-Type": "application/json",
              "Content-Disposition":
                'attachment; filename="codeguardian-report-1111.json"',
            },
          });
        }
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      const originalCreate = URL.createObjectURL;
      const originalRevoke = URL.revokeObjectURL;
      Object.defineProperty(URL, "createObjectURL", {
        configurable: true,
        writable: true,
        value: vi.fn(() => "blob:mock-report"),
      });
      Object.defineProperty(URL, "revokeObjectURL", {
        configurable: true,
        writable: true,
        value: vi.fn(),
      });

      let clickedAnchor: HTMLAnchorElement | null = null;
      vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(
        function (this: HTMLAnchorElement) {
          clickedAnchor = this;
        },
      );

      try {
        renderTab();
        const downloadButton = await screen.findByRole("button", {
          name: "Download JSON report",
        });

        fireEvent.click(downloadButton);

        await waitFor(() => expect(clickedAnchor).not.toBeNull());
        const anchor = clickedAnchor as unknown as HTMLAnchorElement;
        expect(anchor.download).toBe("codeguardian-report-1111.json");
        expect(anchor.href).toBe("blob:mock-report");
        expect(fetchMock).toHaveBeenCalledWith(
          REPORT_JSON_URL,
          expect.objectContaining({
            method: "GET",
            credentials: "include",
          }),
        );
      } finally {
        Object.defineProperty(URL, "createObjectURL", {
          configurable: true,
          writable: true,
          value: originalCreate,
        });
        Object.defineProperty(URL, "revokeObjectURL", {
          configurable: true,
          writable: true,
          value: originalRevoke,
        });
      }
    });

    it("shows a friendly Alert when the download request fails", async () => {
      mockFetch((url, init) => {
        if (url === SCAN_URL) return jsonResponse(sampleScanDetail);
        if (url === REPORT_JSON_URL) {
          if (init.headers instanceof Headers) {
            return jsonResponse(sampleReport);
          }
          return errorResponse(403, "FORBIDDEN", "No access to report.");
        }
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();
      const downloadButton = await screen.findByRole("button", {
        name: "Download JSON report",
      });
      fireEvent.click(downloadButton);

      expect(await screen.findByText("Download failed")).toBeInTheDocument();
      expect(
        await screen.findByText(
          "You do not have permission to download this report.",
        ),
      ).toBeInTheDocument();
    });

    it("renders untrusted report strings as text, never as HTML", async () => {
      const report = structuredClone(sampleReport);
      const payloadTitle = '<script>window.__xss = 1</script>';
      const payloadMessage = '<img src=x onerror="alert(1)">';
      const payloadEvidence = '<script>alert("evidence")</script>';
      report.findings[0].title = payloadTitle;
      report.findings[0].message = payloadMessage;
      report.findings[0].evidence = payloadEvidence;
      report.methodology.statement = '<script>alert("statement")</script>';

      mockFetch((url) => {
        if (url === SCAN_URL) return jsonResponse(sampleScanDetail);
        if (url === REPORT_JSON_URL) return jsonResponse(report);
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      const { container } = renderTab();

      expect(await screen.findByText(payloadTitle)).toBeInTheDocument();
      expect(screen.getByText(payloadMessage)).toBeInTheDocument();
      expect(screen.getByText(payloadEvidence)).toBeInTheDocument();
      expect(
        screen.getByText('<script>alert("statement")</script>'),
      ).toBeInTheDocument();

      expect(container.querySelectorAll("script")).toHaveLength(0);
      expect(container.querySelectorAll("img")).toHaveLength(0);
      expect(container.querySelector("[onerror]")).toBeNull();
      expect(container.innerHTML).not.toContain("<script>");
    });

    it("handles zero findings and zero functions gracefully", async () => {
      const scan = {
        ...sampleScanDetail,
        status: "completed",
        summary: {
          ...sampleScanDetail.summary,
          findings_total: 0,
          findings_by_severity: {
            critical: 0,
            high: 0,
            medium: 0,
            low: 0,
            info: 0,
          },
          findings_by_source: { bandit: 0, semgrep: 0 },
          findings_by_language: {},
          top_cwes: [],
          functions_total: 0,
          functions_scored: 0,
          functions_skipped: 0,
          functions_failed: 0,
          functions_by_band: { low: 0, medium: 0, high: 0 },
          diagnostics: [],
        },
      } as ScanDetail;

      mockFetch((url) => {
        if (url === SCAN_URL) return jsonResponse(scan);
        if (url === REPORT_JSON_URL) return jsonResponse(emptyReport());
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();

      expect(
        await screen.findByRole("heading", { name: "No findings" }),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("heading", { name: "No functions analysed" }),
      ).toBeInTheDocument();
      expect(screen.getByText("No findings recorded.")).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: "Download JSON report" }),
      ).toBeInTheDocument();
    });

    it("reports a failed scan honestly while still showing recorded results", async () => {
      const failedScan: ScanDetail = {
        ...sampleScanDetail,
        status: "failed",
        stage: "failed",
        progress: 30,
        completed_at: "2026-12-27T10:00:05Z",
        error_message: "Analyzer crashed unexpectedly.",
      };

      mockFetch((url) => {
        if (url === SCAN_URL) return jsonResponse(failedScan);
        if (url === REPORT_JSON_URL) return jsonResponse(emptyReport());
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();

      expect(
        await screen.findByText("This scan failed"),
      ).toBeInTheDocument();
      expect(
        screen.getByText("Analyzer crashed unexpectedly."),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("heading", { name: "No findings" }),
      ).toBeInTheDocument();
    });
  });

  describe("error states", () => {
    it("shows a not-found state with a dashboard link on 404", async () => {
      mockFetch((url) => {
        if (url === SCAN_URL) {
          return errorResponse(404, "NOT_FOUND", "Scan not found.");
        }
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();

      expect(
        await screen.findByText("Scan not found"),
      ).toBeInTheDocument();
      const dashboard = screen.getByRole("link", {
        name: "Back to dashboard",
      });
      expect(dashboard).toHaveAttribute("href", "/app");
      expect(
        screen.getByRole("button", { name: "Try again" }),
      ).toBeInTheDocument();
    });

    it("shows a sign-in state on 401", async () => {
      mockFetch((url) => {
        if (url === SCAN_URL) {
          return errorResponse(401, "UNAUTHENTICATED", "Not signed in.");
        }
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();

      expect(
        await screen.findByText("Sign in required"),
      ).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
        "href",
        "/login",
      );
      expect(
        screen.getByRole("link", { name: "Back to dashboard" }),
      ).toHaveAttribute("href", "/app");
    });

    it("shows a network error and recovers when retried", async () => {
      let scanCalls = 0;
      mockFetch((url) => {
        if (url === SCAN_URL) {
          scanCalls += 1;
          if (scanCalls === 1) {
            return Promise.reject(new TypeError("Failed to fetch"));
          }
          return jsonResponse(sampleScanDetail);
        }
        if (url === REPORT_JSON_URL) return jsonResponse(sampleReport);
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();

      expect(
        await screen.findByText("Unable to load scan"),
      ).toBeInTheDocument();
      expect(
        screen.getByText(
          "Unable to reach the server. Check your connection and try again.",
        ),
      ).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: "Try again" }));

      expect(
        await screen.findByRole("heading", { name: "Report actions" }),
      ).toBeInTheDocument();
      expect(scanCalls).toBe(2);
    });
  });

  describe("in-progress polling", () => {
    afterEach(() => {
      vi.useRealTimers();
    });

    it("shows in-progress state without calling report endpoints, then polls every 2s and stops at terminal", async () => {
      vi.useFakeTimers();

      let scanCalls = 0;
      let reportCalls = 0;
      mockFetch((url) => {
        if (url === SCAN_URL) {
          scanCalls += 1;
          if (scanCalls === 1) {
            return jsonResponse(runningScan());
          }
          return jsonResponse({
            ...sampleScanDetail,
            status: "completed",
            stage: "done",
            progress: 100,
          } as ScanDetail);
        }
        if (url === REPORT_JSON_URL) {
          reportCalls += 1;
          return jsonResponse(sampleReport);
        }
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();
      await settle();

      expect(
        screen.getByText("Report is available when the scan finishes"),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("progressbar", { name: "Scan progress" }),
      ).toHaveAttribute("aria-valuenow", "42");
      expect(scanCalls).toBe(1);
      expect(reportCalls).toBe(0);

      // No report request before the scan becomes terminal.
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1000);
      });
      expect(scanCalls).toBe(1);
      expect(reportCalls).toBe(0);

      // Poll fires at 2 seconds; scan is now terminal and report loads.
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1000);
      });
      await settle();

      expect(
        screen.getByRole("heading", { name: "Report actions" }),
      ).toBeInTheDocument();
      expect(scanCalls).toBe(2);
      expect(reportCalls).toBe(1);

      // Polling stops after the terminal state.
      await act(async () => {
        await vi.advanceTimersByTimeAsync(8000);
      });
      await settle();

      expect(scanCalls).toBe(2);
      expect(reportCalls).toBe(1);
    });

    it("treats 409 SCAN_NOT_READY on the scan as in-progress, not fatal", async () => {
      vi.useFakeTimers();

      let scanCalls = 0;
      let reportCalls = 0;
      mockFetch((url) => {
        if (url === SCAN_URL) {
          scanCalls += 1;
          if (scanCalls === 1) {
            return errorResponse(
              409,
              "SCAN_NOT_READY",
              "Scan is not ready yet.",
            );
          }
          return jsonResponse({
            ...sampleScanDetail,
            status: "completed",
            stage: "done",
          } as ScanDetail);
        }
        if (url === REPORT_JSON_URL) {
          reportCalls += 1;
          return jsonResponse(sampleReport);
        }
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();
      await settle();

      expect(
        screen.getByText("Report is available when the scan finishes"),
      ).toBeInTheDocument();
      expect(screen.queryByText("Unable to load scan")).toBeNull();
      expect(reportCalls).toBe(0);

      await act(async () => {
        await vi.advanceTimersByTimeAsync(2000);
      });
      await settle();

      expect(
        screen.getByRole("heading", { name: "Report actions" }),
      ).toBeInTheDocument();
      expect(scanCalls).toBe(2);
      expect(reportCalls).toBe(1);
    });

    it("handles 409 SCAN_NOT_READY from the report endpoint and retries until ready", async () => {
      vi.useFakeTimers();

      let reportCalls = 0;
      let scanCalls = 0;
      mockFetch((url) => {
        if (url === SCAN_URL) {
          scanCalls += 1;
          return jsonResponse({
            ...sampleScanDetail,
            status: "completed",
            stage: "done",
          } as ScanDetail);
        }
        if (url === REPORT_JSON_URL) {
          reportCalls += 1;
          if (reportCalls === 1) {
            return errorResponse(
              409,
              "SCAN_NOT_READY",
              "Report is not ready yet.",
            );
          }
          return jsonResponse(sampleReport);
        }
        return errorResponse(404, "NOT_FOUND", "Not found.");
      });

      renderTab();
      await settle();
      await settle();

      expect(
        screen.getByText("Report is not ready yet"),
      ).toBeInTheDocument();
      expect(reportCalls).toBe(1);
      expect(scanCalls).toBe(1);

      await act(async () => {
        await vi.advanceTimersByTimeAsync(2000);
      });
      await settle();
      await settle();

      expect(reportCalls).toBe(2);
      expect(screen.queryByText("Report is not ready yet")).toBeNull();
      expect(
        screen.getByRole("heading", { name: "Report actions" }),
      ).toBeInTheDocument();
    });

    it("stops polling when unmounted", async () => {
      vi.useFakeTimers();

      let scanCalls = 0;
      let reportCalls = 0;
      mockFetch((url) => {
        if (url === SCAN_URL) {
          scanCalls += 1;
          return jsonResponse(runningScan());
        }
        reportCalls += 1;
        return errorResponse(500, "INTERNAL_ERROR", "Should not be called.");
      });

      const { unmount } = renderTab();
      await settle();
      expect(scanCalls).toBe(1);
      expect(reportCalls).toBe(0);

      unmount();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(10000);
      });

      expect(scanCalls).toBe(1);
      expect(reportCalls).toBe(0);
    });
  });
});
