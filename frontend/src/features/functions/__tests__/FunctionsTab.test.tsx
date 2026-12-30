import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type {
  FunctionSummary,
  ScanDetail,
  ScanStatus,
} from "@/lib/api/types";
import {
  authenticatedHandler,
  errorResponse,
  jsonResponse,
  mockFetch,
  renderRoutes,
} from "@/test/testUtils";

vi.mock("@/features/graph/GraphTab", () => ({
  GraphTab: ({
    scanId,
    functionId,
  }: {
    scanId: string;
    functionId?: string;
  }) => (
    <section aria-label="Graph tab test double">
      <h2>Function graph</h2>
      <p>Graph for {scanId} and {functionId ?? "none"}</p>
    </section>
  ),
}));

const SCAN_ID = "11111111-1111-4111-8111-111111111111";
const FN_SCORED = "b2000000-0000-4000-8000-000000000001";
const FN_SKIPPED = "b2000000-0000-4000-8000-000000000002";
const FN_FAILED = "b2000000-0000-4000-8000-000000000003";
const FN_CLEAN = "b2000000-0000-4000-8000-000000000004";

function makeScored(overrides: Partial<FunctionSummary> = {}): FunctionSummary {
  return {
    id: FN_SCORED,
    scan_id: SCAN_ID,
    file_id: "a1000000-0000-4000-8000-000000000001",
    filename: "vulnerable.py",
    function_name: "copy_name",
    start_line: 10,
    end_line: 24,
    status: "scored",
    risk_probability: 0.524,
    risk_band: "medium",
    model_version: "cag-gnn-v1",
    top_nodes: [
      {
        node_id: "n-1",
        attention: 0.91234,
        kind: "call",
        text: "buf = input()",
        start_line: 12,
        end_line: 12,
      },
      {
        node_id: "n-2",
        attention: 0.4,
        kind: "return",
        text: "return buf",
        start_line: 20,
        end_line: 20,
      },
    ],
    diagnostics: [],
    ...overrides,
  };
}

function makeSkipped(): FunctionSummary {
  return makeScored({
    id: FN_SKIPPED,
    filename: "snippet.py",
    function_name: "cleanup_example",
    start_line: 60,
    end_line: 72,
    status: "skipped",
    risk_probability: null,
    risk_band: null,
    model_version: null,
    top_nodes: [],
    diagnostics: [
      {
        code: "UNSUPPORTED_CONSTRUCT",
        severity: "warning",
        stage: "cag",
        message: "Function skipped: unsupported construct goto is not supported.",
        filename: "snippet.py",
        function_name: "cleanup_example",
      },
    ],
  });
}

function makeFailed(): FunctionSummary {
  return makeScored({
    id: FN_FAILED,
    filename: "app.js",
    function_name: "broken_fn",
    start_line: 3,
    end_line: 9,
    status: "failed",
    risk_probability: null,
    risk_band: null,
    model_version: null,
    top_nodes: [],
    diagnostics: [
      {
        code: "MODEL_INFERENCE_FAILED",
        severity: "error",
        stage: "cag",
        message: "Model inference failed for this function.",
        filename: "app.js",
        function_name: "broken_fn",
      },
    ],
  });
}

function makeClean(): FunctionSummary {
  return makeScored({
    id: FN_CLEAN,
    filename: "safe.c",
    function_name: "safe_copy",
    start_line: 1,
    end_line: 5,
    status: "scored",
    risk_probability: 0.081,
    risk_band: "low",
    top_nodes: [
      {
        node_id: "n-clean",
        attention: 0.15,
        kind: "if",
        text: "if (len > 0)",
        start_line: 2,
        end_line: 2,
      },
    ],
    diagnostics: [],
  });
}

function makeScan(
  status: ScanStatus = "completed",
  overrides: Partial<ScanDetail> = {},
): ScanDetail {
  return {
    id: SCAN_ID,
    status,
    stage: status === "completed" ? "done" : status === "failed" ? "done" : "cag",
    progress: status === "completed" || status === "failed" ? 100 : 60,
    source_kind: "files",
    created_at: "2026-12-27T10:00:00Z",
    started_at: "2026-12-27T10:00:01Z",
    completed_at: "2026-12-27T10:00:09Z",
    error_message: null,
    summary: {
      files_total: 3,
      files_scanned: 3,
      files_skipped: 0,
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
      functions_total: 4,
      functions_scored: 2,
      functions_skipped: 1,
      functions_failed: 1,
      functions_by_band: { low: 1, medium: 1, high: 0 },
      findings_capped: false,
      graph_mode: "lite",
      diagnostics: [],
    },
    engine_version: "0.1.0",
    model_version: "cag-gnn-v1",
    files: [],
    ...overrides,
  };
}

describe("FunctionsTab", () => {
  it("renders scored, skipped and failed functions with null scores and top-node summaries", async () => {
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url === `/api/v1/scans/${SCAN_ID}/functions`) {
          return jsonResponse(
            {
              items: [makeScored(), makeSkipped(), makeFailed(), makeClean()],
              total: 4,
            },
            { status: 200 },
          );
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=functions`);

    const table = await screen.findByRole("table", {
      name: "Functions analyzed in this scan",
    });

    const scoredRow = within(table)
      .getByRole("button", { name: "copy_name" })
      .closest("tr") as HTMLTableRowElement;
    expect(within(scoredRow).getByText("vulnerable.py")).toBeInTheDocument();
    expect(within(scoredRow).getByText("10\u201324")).toBeInTheDocument();
    expect(within(scoredRow).getByText("Scored")).toBeInTheDocument();
    expect(within(scoredRow).getByText("0.524")).toBeInTheDocument();
    expect(within(scoredRow).getByText("52.4%")).toBeInTheDocument();
    expect(within(scoredRow).getByText("Medium risk")).toBeInTheDocument();
    expect(
      within(scoredRow).getByText("Call (line 12) \u00b7 attention 0.912"),
    ).toBeInTheDocument();

    const skippedRow = within(table)
      .getByRole("button", { name: "cleanup_example" })
      .closest("tr") as HTMLTableRowElement;
    expect(within(skippedRow).getByText("Skipped")).toBeInTheDocument();
    expect(within(skippedRow).getByText("Not scored")).toBeInTheDocument();
    expect(
      within(skippedRow).getByText("Insufficient evidence"),
    ).toBeInTheDocument();
    expect(within(skippedRow).getByText("No top nodes")).toBeInTheDocument();
    expect(
      within(skippedRow).getByText("1 diagnostic"),
    ).toBeInTheDocument();

    const failedRow = within(table)
      .getByRole("button", { name: "broken_fn" })
      .closest("tr") as HTMLTableRowElement;
    expect(within(failedRow).getByText("Failed")).toBeInTheDocument();
    expect(within(failedRow).getByText("Not scored")).toBeInTheDocument();
    expect(
      within(failedRow).getByText("Insufficient evidence"),
    ).toBeInTheDocument();

    const cleanRow = within(table)
      .getByRole("button", { name: "safe_copy" })
      .closest("tr") as HTMLTableRowElement;
    expect(within(cleanRow).getByText("0.081")).toBeInTheDocument();
    expect(within(cleanRow).getByText("Low risk")).toBeInTheDocument();
    expect(
      within(cleanRow).getByText("If (line 2) \u00b7 attention 0.150"),
    ).toBeInTheDocument();
  });

  it("opens a focused detail with diagnostics, top nodes and the function graph host, then closes on Escape", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url === `/api/v1/scans/${SCAN_ID}/functions`) {
          return jsonResponse({
            items: [makeScored(), makeClean()],
            total: 2,
          });
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=functions`);

    const rowButton = await screen.findByRole("button", { name: "copy_name" });
    await user.click(rowButton);

    const heading = await screen.findByRole("heading", {
      level: 3,
      name: "copy_name",
    });
    await waitFor(() => {
      expect(heading).toHaveFocus();
    });
    expect(rowButton).toHaveAttribute("aria-expanded", "true");

    const detail = screen.getByRole("region", { name: "copy_name" });
    expect(within(detail).getByText("vulnerable.py")).toBeInTheDocument();
    expect(within(detail).getByText("0.524")).toBeInTheDocument();
    expect(within(detail).getByText("(52.4%)")).toBeInTheDocument();
    expect(
      within(detail).getAllByText("Medium risk").length,
    ).toBeGreaterThan(0);
    expect(within(detail).getByText("cag-gnn-v1")).toBeInTheDocument();

    expect(
      within(detail).getByRole("heading", { name: "Diagnostics" }),
    ).toBeInTheDocument();
    expect(
      within(detail).getByText(
        "No diagnostics were recorded for this function.",
      ),
    ).toBeInTheDocument();

    expect(
      within(detail).getByRole("heading", { name: "Top attention nodes" }),
    ).toBeInTheDocument();
    expect(within(detail).getByText("buf = input()")).toBeInTheDocument();
    expect(within(detail).getByText("attention 0.912")).toBeInTheDocument();
    expect(within(detail).getByText("return buf")).toBeInTheDocument();

    const graph = within(detail).getByRole("region", {
      name: "Function graph for copy_name",
    });
    expect(
      within(graph).getByRole("heading", { name: "Function graph" }),
    ).toBeInTheDocument();
    expect(
      within(graph).getByText(`Graph for ${SCAN_ID} and ${FN_SCORED}`),
    ).toBeInTheDocument();

    await user.keyboard("{Escape}");

    await waitFor(() => {
      expect(
        screen.queryByRole("region", { name: "copy_name" }),
      ).not.toBeInTheDocument();
    });
    await waitFor(() => {
      expect(rowButton).toHaveFocus();
    });
    expect(rowButton).toHaveAttribute("aria-expanded", "false");
  });

  it("shows skipped and failed scoring alerts with diagnostics in the detail panel", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url === `/api/v1/scans/${SCAN_ID}/functions`) {
          return jsonResponse({
            items: [makeSkipped(), makeFailed()],
            total: 2,
          });
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=functions`);

    await user.click(
      await screen.findByRole("button", { name: "cleanup_example" }),
    );

    const skippedDetail = await screen.findByRole("region", {
      name: "cleanup_example",
    });
    expect(
      within(skippedDetail).getByText(
        "This function was skipped by risk scoring",
      ),
    ).toBeInTheDocument();
    expect(
      within(skippedDetail).getByText(
        "Function skipped: unsupported construct goto is not supported.",
      ),
    ).toBeInTheDocument();
    expect(
      within(skippedDetail).getByText("UNSUPPORTED_CONSTRUCT"),
    ).toBeInTheDocument();
    expect(within(skippedDetail).getByText("Warning")).toBeInTheDocument();
    expect(
      within(skippedDetail).getAllByText("Not scored").length,
    ).toBeGreaterThan(0);
    expect(
      within(skippedDetail).getAllByText("Insufficient evidence").length,
    ).toBeGreaterThan(0);
    expect(
      within(skippedDetail).getByText(
        "No attention nodes are available for this function.",
      ),
    ).toBeInTheDocument();
    const graph = within(skippedDetail).getByRole("region", {
      name: "Function graph for cleanup_example",
    });
    expect(
      within(graph).getByText(`Graph for ${SCAN_ID} and ${FN_SKIPPED}`),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Close function details" }));
    await waitFor(() => {
      expect(
        screen.queryByRole("region", { name: "cleanup_example" }),
      ).not.toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "broken_fn" }));

    const failedDetail = await screen.findByRole("region", {
      name: "broken_fn",
    });
    expect(
      within(failedDetail).getByText(
        "Risk scoring failed for this function",
      ),
    ).toBeInTheDocument();
    expect(
      within(failedDetail).getByText(
        "Model inference failed for this function.",
      ),
    ).toBeInTheDocument();
    expect(within(failedDetail).getByText("MODEL_INFERENCE_FAILED")).toBeInTheDocument();
    expect(within(failedDetail).getByText("Error")).toBeInTheDocument();
  });

  it("shows the active state while the scan is still running", async () => {
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan("running"));
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=functions`);

    expect(
      await screen.findByRole("heading", {
        level: 3,
        name: "Functions are not ready yet",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText(/This scan is running\./)).toBeInTheDocument();
  });

  it("shows the failed state without querying functions", async () => {
    let functionsRequested = false;
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(
            makeScan("failed", { error_message: "Worker crashed." }),
          );
        }
        if (url.endsWith("/functions")) {
          functionsRequested = true;
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=functions`);

    expect(
      await screen.findByRole("heading", {
        level: 3,
        name: "No functions are available",
      }),
    ).toBeInTheDocument();
    expect(functionsRequested).toBe(false);
  });

  it("shows an empty state when no functions were analyzed", async () => {
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url === `/api/v1/scans/${SCAN_ID}/functions`) {
          return jsonResponse({ items: [], total: 0 });
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=functions`);

    expect(
      await screen.findByRole("heading", {
        level: 3,
        name: "No functions analyzed",
      }),
    ).toBeInTheDocument();
  });

  it("shows an error state with retry when functions fail to load", async () => {
    const user = userEvent.setup();
    let calls = 0;
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url === `/api/v1/scans/${SCAN_ID}/functions`) {
          calls += 1;
          if (calls === 1) {
            return errorResponse(
              500,
              "INTERNAL_ERROR",
              "Could not load functions right now.",
            );
          }
          return jsonResponse({ items: [makeScored()], total: 1 });
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=functions`);

    expect(
      await screen.findByText("Could not load functions"),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Try again" }));

    expect(
      await screen.findByRole("button", { name: "copy_name" }),
    ).toBeInTheDocument();
    expect(calls).toBe(2);
  });
});
