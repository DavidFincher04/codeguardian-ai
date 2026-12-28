import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";

import { clampLineRange } from "@/features/findings/CodeViewer";
import type {
  Finding,
  ScanDetail,
  ScanFile,
  ScanFileList,
  ScanStatus,
} from "@/lib/api/types";
import {
  authenticatedHandler,
  jsonResponse,
  mockFetch,
  renderRoutes,
} from "@/test/testUtils";

const SCAN_ID = "11111111-1111-4111-8111-111111111111";
const FILE_PY = "a1000000-0000-4000-8000-000000000001";
const FILE_JS = "a1000000-0000-4000-8000-000000000002";

beforeAll(() => {
  if (typeof Range !== "undefined") {
    Range.prototype.getClientRects = () => [] as unknown as DOMRectList;
    Range.prototype.getBoundingClientRect = () =>
      ({
        x: 0,
        y: 0,
        top: 0,
        left: 0,
        bottom: 0,
        right: 0,
        width: 0,
        height: 0,
        toJSON: () => ({}),
      }) as DOMRect;
  }
});

const PYTHON_SOURCE = [
  "import os",
  "value = eval(input())",
  "print(value)",
].join("\n");

const JS_SOURCE = ["function run(input) {", "  return input;", "}"].join("\n");

function makeFinding(overrides: Partial<Finding> = {}): Finding {
  return {
    id: "finding-1",
    scan_id: SCAN_ID,
    file_id: FILE_PY,
    filename: "vulnerable.py",
    language: "python",
    source: "bandit",
    rule_id: "B307",
    title: "Use of eval",
    message: "Avoid using eval on untrusted input.",
    explanation: "eval executes arbitrary Python code.",
    remediation: "Use ast.literal_eval for literal data.",
    cwe: "CWE-79",
    severity: "high",
    confidence: "high",
    start_line: 2,
    end_line: 3,
    start_col: 9,
    end_col: 24,
    evidence: "value = eval(input())",
    metadata: { bandit_test_id: "B307" },
    ...overrides,
  };
}

function makeFindingTwo(overrides: Partial<Finding> = {}): Finding {
  return makeFinding({
    id: "finding-2",
    file_id: FILE_JS,
    filename: "app.js",
    language: "javascript",
    source: "semgrep",
    rule_id: "javascript.lang.security.audit.eval",
    title: "Dynamic code execution",
    message: "Avoid dynamic code execution.",
    explanation: "Dynamic code execution can run attacker input.",
    remediation: "Use a safe parser instead.",
    cwe: "CWE-22",
    severity: "medium",
    confidence: "medium",
    start_line: 2,
    end_line: 2,
    evidence: "return input;",
    metadata: {},
    ...overrides,
  });
}

function makeFiles(): ScanFile[] {
  return [
    {
      id: FILE_PY,
      filename: "vulnerable.py",
      language: "python",
      size_bytes: PYTHON_SOURCE.length,
      sha256: "a".repeat(64),
      content: PYTHON_SOURCE,
      diagnostics: [],
    },
    {
      id: FILE_JS,
      filename: "app.js",
      language: "javascript",
      size_bytes: JS_SOURCE.length,
      sha256: "b".repeat(64),
      content: JS_SOURCE,
      diagnostics: [],
    },
  ];
}

function makeScan(
  status: ScanStatus = "completed",
  overrides: Partial<ScanDetail> = {},
): ScanDetail {
  return {
    id: SCAN_ID,
    status,
    stage: status === "completed" ? "done" : status === "failed" ? "done" : "sast",
    progress: status === "completed" ? 100 : status === "failed" ? 100 : 45,
    source_kind: "files",
    created_at: "2026-12-27T10:00:00Z",
    started_at: "2026-12-27T10:00:01Z",
    completed_at: "2026-12-27T10:00:09Z",
    error_message: null,
    summary: {
      files_total: 2,
      files_scanned: 2,
      files_skipped: 0,
      findings_total: 2,
      findings_by_severity: {
        critical: 0,
        high: 1,
        medium: 1,
        low: 0,
        info: 0,
      },
      findings_by_source: { bandit: 1, semgrep: 1 },
      findings_by_language: { python: 1, javascript: 1 },
      top_cwes: [
        { cwe: "CWE-79", count: 1 },
        { cwe: "CWE-22", count: 1 },
      ],
      functions_total: 0,
      functions_scored: 0,
      functions_skipped: 0,
      functions_failed: 0,
      functions_by_band: { low: 0, medium: 0, high: 0 },
      findings_capped: false,
      graph_mode: "lite",
      diagnostics: [],
    },
    engine_version: "0.1.0",
    model_version: "cag-gnn-v1",
    files: [
      {
        id: FILE_PY,
        filename: "vulnerable.py",
        language: "python",
        size_bytes: PYTHON_SOURCE.length,
        sha256: "a".repeat(64),
      },
      {
        id: FILE_JS,
        filename: "app.js",
        language: "javascript",
        size_bytes: JS_SOURCE.length,
        sha256: "b".repeat(64),
      },
    ],
    ...overrides,
  };
}

function findingsUrl(path: string): URL {
  return new URL(path, "http://localhost");
}

describe("FindingsTab", () => {
  it("applies severity, source, language, CWE and file filters to the findings query and clears them", async () => {
    const user = userEvent.setup();
    const requested: string[] = [];
    const items = [makeFinding(), makeFindingTwo()];
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url.startsWith(`/api/v1/scans/${SCAN_ID}/findings`)) {
          requested.push(url);
          const parsed = findingsUrl(url);
          return jsonResponse({
            items,
            total: items.length,
            limit: Number(parsed.searchParams.get("limit") ?? 20),
            offset: Number(parsed.searchParams.get("offset") ?? 0),
          });
        }
        if (url === `/api/v1/scans/${SCAN_ID}/files`) {
          return jsonResponse({ items: makeFiles() } satisfies ScanFileList);
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes(`/app/scans/${SCAN_ID}?tab=findings`);

    expect(
      await screen.findByRole("button", { name: "Use of eval" }),
    ).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Severity"), "high");
    await waitFor(() => {
      const last = findingsUrl(requested[requested.length - 1]);
      expect(last.searchParams.get("severity")).toBe("high");
      expect(last.searchParams.get("offset")).toBe("0");
    });

    await user.selectOptions(screen.getByLabelText("Source"), "bandit");
    await user.selectOptions(screen.getByLabelText("Language"), "python");
    await user.selectOptions(screen.getByLabelText("CWE"), "CWE-79");
    await user.selectOptions(
      screen.getByLabelText("File"),
      FILE_PY,
    );

    await waitFor(() => {
      const last = findingsUrl(requested[requested.length - 1]);
      expect(last.searchParams.get("severity")).toBe("high");
      expect(last.searchParams.get("source")).toBe("bandit");
      expect(last.searchParams.get("language")).toBe("python");
      expect(last.searchParams.get("cwe")).toBe("CWE-79");
      expect(last.searchParams.get("file_id")).toBe(FILE_PY);
      expect(last.searchParams.get("limit")).toBe("20");
      expect(last.searchParams.get("offset")).toBe("0");
    });

    const clear = screen.getByRole("button", { name: "Clear filters" });
    await user.click(clear);

    await waitFor(() => {
      const last = findingsUrl(requested[requested.length - 1]);
      expect(last.searchParams.has("severity")).toBe(false);
      expect(last.searchParams.has("source")).toBe(false);
      expect(last.searchParams.has("language")).toBe(false);
      expect(last.searchParams.has("cwe")).toBe(false);
      expect(last.searchParams.has("file_id")).toBe(false);
    });
    await waitFor(() => {
      expect(
        screen.queryByRole("button", { name: "Clear filters" }),
      ).not.toBeInTheDocument();
    });
    expect(location()).toBe(`/app/scans/${SCAN_ID}?tab=findings`);
  });

  it("paginates with Previous page and Next page using limit and offset", async () => {
    const user = userEvent.setup();
    const requested: string[] = [];
    const all = Array.from({ length: 25 }, (_, index) =>
      makeFinding({
        id: `finding-${index + 1}`,
        title: `Finding number ${index + 1}`,
        rule_id: `R-${index + 1}`,
        start_line: (index % 20) + 1,
        end_line: (index % 20) + 1,
      }),
    );
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(
            makeScan("completed", {
              summary: { ...makeScan().summary, findings_total: 25 },
            }),
          );
        }
        if (url.startsWith(`/api/v1/scans/${SCAN_ID}/findings`)) {
          requested.push(url);
          const parsed = findingsUrl(url);
          const limit = Number(parsed.searchParams.get("limit") ?? 20);
          const offset = Number(parsed.searchParams.get("offset") ?? 0);
          return jsonResponse({
            items: all.slice(offset, offset + limit),
            total: all.length,
            limit,
            offset,
          });
        }
        if (url === `/api/v1/scans/${SCAN_ID}/files`) {
          return jsonResponse({ items: makeFiles() } satisfies ScanFileList);
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=findings`);

    expect(
      await screen.findByText("Showing 1\u201320 of 25 findings"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Previous page" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Next page" }),
    ).toBeEnabled();
    expect(screen.getByText("Finding number 1")).toBeInTheDocument();
    expect(screen.queryByText("Finding number 21")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Next page" }));

    expect(
      await screen.findByText("Showing 21\u201325 of 25 findings"),
    ).toBeInTheDocument();
    expect(screen.getByText("Finding number 21")).toBeInTheDocument();
    expect(screen.getByText("Finding number 25")).toBeInTheDocument();
    expect(screen.queryByText("Finding number 1")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Previous page" }),
    ).toBeEnabled();
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
    expect(
      findingsUrl(requested[requested.length - 1]).searchParams.get("offset"),
    ).toBe("20");

    await user.click(screen.getByRole("button", { name: "Previous page" }));
    expect(
      await screen.findByText("Showing 1\u201320 of 25 findings"),
    ).toBeInTheDocument();
    expect(
      findingsUrl(requested[requested.length - 1]).searchParams.get("offset"),
    ).toBe("0");
  });

  it("deep-links to a finding, renders escaped detail fields, highlights clamped lines and restores focus on Escape", async () => {
    const user = userEvent.setup();
    const malicious = makeFinding({
      message: '<script>alert("message")</script>',
      explanation: '<img src=x onerror="alert(1)"> explanation text',
      remediation: 'Use <b>ast.literal_eval</b> instead.',
      evidence: "value = '<script>x</script>'",
      metadata: {
        script: "<script>alert('metadata')</script>",
        nested: { command: "rm -rf <tag>" },
      },
    });
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url.startsWith(`/api/v1/scans/${SCAN_ID}/findings`)) {
          return jsonResponse({
            items: [malicious, makeFindingTwo()],
            total: 2,
            limit: 20,
            offset: 0,
          });
        }
        if (url === `/api/v1/scans/${SCAN_ID}/files`) {
          return jsonResponse({ items: makeFiles() } satisfies ScanFileList);
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes(
      `/app/scans/${SCAN_ID}?tab=findings&finding=finding-1`,
    );

    const heading = await screen.findByRole("heading", {
      level: 3,
      name: "Use of eval",
    });
    await waitFor(() => {
      expect(heading).toHaveFocus();
    });

    const detail = screen.getByRole("region", { name: "Use of eval" });
    expect(
      within(detail).getByText('<script>alert("message")</script>'),
    ).toBeInTheDocument();
    expect(
      within(detail).getByText(
        '<img src=x onerror="alert(1)"> explanation text',
      ),
    ).toBeInTheDocument();
    expect(detail.querySelector("script")).toBeNull();
    expect(detail.querySelector("img")).toBeNull();
    expect(
      within(detail).getByText(/<b>ast\.literal_eval<\/b>/),
    ).toBeInTheDocument();

    const metadata = within(detail).getByRole("heading", { name: "Metadata" })
      .parentElement as HTMLElement;
    expect(
      within(metadata).getByText("<script>alert('metadata')</script>"),
    ).toBeInTheDocument();
    expect(
      within(metadata).getByText((content) =>
        content.includes('"command": "rm -rf <tag>"'),
      ),
    ).toBeInTheDocument();

    const codeSection = screen.getByRole("region", {
      name: "Highlighted source code",
    });
    await waitFor(() => {
      expect(
        codeSection.querySelectorAll("[data-highlighted='true']").length,
      ).toBe(2);
    });
    expect(
      codeSection.querySelectorAll("[data-line-marker='true']").length,
    ).toBe(2);

    await user.keyboard("{Escape}");

    await waitFor(() => {
      expect(location()).toBe(`/app/scans/${SCAN_ID}?tab=findings`);
    });
    await waitFor(() => {
      expect(
        screen.queryByRole("region", { name: "Use of eval" }),
      ).not.toBeInTheDocument();
    });
  });

  it("restores focus to the finding row button after closing with the close button", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url.startsWith(`/api/v1/scans/${SCAN_ID}/findings`)) {
          return jsonResponse({
            items: [makeFinding(), makeFindingTwo()],
            total: 2,
            limit: 20,
            offset: 0,
          });
        }
        if (url === `/api/v1/scans/${SCAN_ID}/files`) {
          return jsonResponse({ items: makeFiles() } satisfies ScanFileList);
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes(`/app/scans/${SCAN_ID}?tab=findings`);
    const rowButton = await screen.findByRole("button", { name: "Use of eval" });

    await user.click(rowButton);
    await waitFor(() => {
      expect(location()).toContain("finding=finding-1");
    });
    expect(
      await screen.findByRole("heading", { level: 3, name: "Use of eval" }),
    ).toHaveFocus();

    await user.click(
      screen.getByRole("button", { name: "Close finding details" }),
    );

    await waitFor(() => {
      expect(location()).toBe(`/app/scans/${SCAN_ID}?tab=findings`);
    });
    await waitFor(() => {
      expect(rowButton).toHaveFocus();
    });
  });

  it("clamps out-of-range finding lines in the code viewer", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url.startsWith(`/api/v1/scans/${SCAN_ID}/findings`)) {
          return jsonResponse({
            items: [
              makeFindingTwo({ start_line: 99, end_line: 120 }),
            ],
            total: 1,
            limit: 20,
            offset: 0,
          });
        }
        if (url === `/api/v1/scans/${SCAN_ID}/files`) {
          return jsonResponse({ items: makeFiles() } satisfies ScanFileList);
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=findings`);
    await user.click(
      await screen.findByRole("button", { name: "Dynamic code execution" }),
    );

    const codeSection = await screen.findByRole("region", {
      name: "Highlighted source code",
    });
    await waitFor(() => {
      const lines = codeSection.querySelectorAll("[data-highlighted='true']");
      expect(lines.length).toBe(1);
      expect(lines[0].textContent).toBe("}");
    });
  });

  it("shows a missing-finding alert for an unknown deep link and closes it", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url.startsWith(`/api/v1/scans/${SCAN_ID}/findings`)) {
          return jsonResponse({
            items: [makeFinding()],
            total: 1,
            limit: 20,
            offset: 0,
          });
        }
        if (url === `/api/v1/scans/${SCAN_ID}/files`) {
          return jsonResponse({ items: makeFiles() } satisfies ScanFileList);
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes(
      `/app/scans/${SCAN_ID}?tab=findings&finding=does-not-exist`,
    );

    expect(
      await screen.findByText("Finding not available"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Finding detail" }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Close" }));

    await waitFor(() => {
      expect(location()).toBe(`/app/scans/${SCAN_ID}?tab=findings`);
    });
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

    renderRoutes(`/app/scans/${SCAN_ID}?tab=findings`);

    expect(
      await screen.findByRole("heading", {
        level: 3,
        name: "Findings are not ready yet",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText(/This scan is running\./)).toBeInTheDocument();
  });

  it("shows the failed state without querying findings", async () => {
    let findingsRequested = false;
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(
            makeScan("failed", { error_message: "Worker crashed." }),
          );
        }
        if (url.includes("/findings")) {
          findingsRequested = true;
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=findings`);

    expect(
      await screen.findByRole("heading", {
        level: 3,
        name: "No findings are available",
      }),
    ).toBeInTheDocument();
    expect(findingsRequested).toBe(false);
  });

  it("shows empty states for no findings and for filters with no matches", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url) => {
        if (url === `/api/v1/scans/${SCAN_ID}`) {
          return jsonResponse(makeScan());
        }
        if (url.startsWith(`/api/v1/scans/${SCAN_ID}/findings`)) {
          return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
        }
        if (url === `/api/v1/scans/${SCAN_ID}/files`) {
          return jsonResponse({ items: makeFiles() } satisfies ScanFileList);
        }
        return undefined;
      }),
    );

    renderRoutes(`/app/scans/${SCAN_ID}?tab=findings`);

    expect(
      await screen.findByRole("heading", {
        level: 3,
        name: "No findings reported",
      }),
    ).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Severity"), "critical");

    expect(
      await screen.findByRole("heading", {
        level: 3,
        name: "No findings match these filters",
      }),
    ).toBeInTheDocument();
  });
});

describe("clampLineRange", () => {
  it("clamps line ranges to the document and normalizes reversed or missing bounds", () => {
    const content = "one\ntwo\nthree";
    expect(clampLineRange(content, 2, 3)).toEqual({ start: 2, end: 3 });
    expect(clampLineRange(content, 99, 120)).toEqual({ start: 3, end: 3 });
    expect(clampLineRange(content, 0, -5)).toEqual({ start: 1, end: 1 });
    expect(clampLineRange(content, 3, 1)).toEqual({ start: 1, end: 3 });
    expect(clampLineRange(content, 2, null)).toEqual({ start: 2, end: 2 });
    expect(clampLineRange(content, null, 2)).toBeNull();
  });
});
