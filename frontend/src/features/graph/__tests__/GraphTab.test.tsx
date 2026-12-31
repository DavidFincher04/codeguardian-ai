import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("cytoscape", async () => {
  const mod = await import("./cytoscapeMock");
  return { default: mod.cytoscapeMock };
});

import { errorResponse, jsonResponse, mockFetch } from "@/test/testUtils";
import type { FunctionSummary } from "@/lib/api";
import { edgeTypeColor, nodeKindColor } from "@/lib/colors";

import { GraphTab, type GraphTabProps } from "../GraphTab";
import styles from "../graph.module.css";
import {
  cytoscapeMockState,
  lastCytoscapeInstance,
  resetCytoscapeMock,
  type MockCytoscapeInstance,
} from "./cytoscapeMock";
import {
  FUNCTION_IDS,
  SCAN_ID,
  classifyFunction,
  cleanupFunction,
  failedFunction,
  functionList,
  functionsPath,
  graphApiHandler,
  graphApiOverride,
  graphPath,
  makeEmptyGraph,
  makeGraph,
  makeLiteGraph,
  makeNoAttentionGraph,
  sampleFunctions,
  sampleGraph,
  type GraphApiOptions,
} from "./graphTestUtils";

function setupFetch(options: GraphApiOptions = {}) {
  const requests: string[] = [];
  const override = graphApiOverride(options);
  mockFetch((url, init) => {
    requests.push(url);
    const response = override(url, init);
    if (response !== undefined) {
      return response;
    }
    return errorResponse(404, "NOT_FOUND", "Not found.");
  });
  return requests;
}

function renderGraphTab(props: Partial<GraphTabProps> = {}) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  const { scanId = SCAN_ID, ...rest } = props;
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <GraphTab scanId={scanId} {...rest} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

async function waitForCanvasSummary(pattern: RegExp) {
  return screen.findByText(pattern);
}

function statValue(stats: HTMLElement, label: string): string | null {
  return within(stats).getByText(label).parentElement?.textContent ?? null;
}

function edgeCountTexts(): string[] {
  const counts = screen.getByRole("list", { name: "Edge counts by type" });
  return within(counts)
    .getAllByRole("listitem")
    .map((item) => item.textContent ?? "");
}

function latestDisplay(cy: MockCytoscapeInstance, id: string): string | undefined {
  return cy.styleCalls
    .filter((call) => call.id === id && call.name === "display")
    .at(-1)?.value;
}

function definitionValue(scope: HTMLElement, term: string): string | null {
  const dt = within(scope).getByText(term, { selector: "dt" });
  return dt.nextElementSibling?.textContent ?? null;
}

function getTables(): { nodesTable: HTMLTableElement; edgesTable: HTMLTableElement } {
  const tables = screen.getAllByRole("table");
  expect(tables).toHaveLength(2);
  return {
    nodesTable: tables[0] as HTMLTableElement,
    edgesTable: tables[1] as HTMLTableElement,
  };
}

class FakeResizeObserver {
  static instances: FakeResizeObserver[] = [];
  readonly observed: Element[] = [];
  disconnected = false;
  private readonly callback: ResizeObserverCallback;

  constructor(callback: ResizeObserverCallback) {
    this.callback = callback;
    FakeResizeObserver.instances.push(this);
  }

  observe(element: Element): void {
    this.observed.push(element);
  }

  unobserve(): void {}

  disconnect(): void {
    this.disconnected = true;
  }

  trigger(): void {
    this.callback([], this as unknown as ResizeObserver);
  }
}

beforeEach(() => {
  resetCytoscapeMock();
  FakeResizeObserver.instances = [];
});

describe("GraphTab picker and summary", () => {
  it("loads functions, defaults to the first scored function and renders stats", async () => {
    const requests = setupFetch();
    renderGraphTab();

    const select = (await screen.findByRole("combobox", {
      name: "Function",
    })) as HTMLSelectElement;
    await waitFor(() => expect(select.value).toBe(FUNCTION_IDS.copyName));

    const groups = Array.from(select.querySelectorAll("optgroup"));
    expect(groups.map((group) => group.getAttribute("label"))).toEqual([
      "Scored",
      "Unscored, skipped or failed",
    ]);
    const scoredOptions = Array.from(groups[0].querySelectorAll("option"));
    expect(scoredOptions.map((option) => option.textContent)).toEqual([
      "copy_name \u2014 buffer.c:8\u201310 [Scored]",
      "format_path \u2014 buffer.c:16\u201318 [Scored]",
      "count_down \u2014 safe.c:27\u201334 [Scored]",
      "classify_buffer \u2014 buffer.c:30\u201357 [Scored]",
    ]);
    expect(scoredOptions.map((option) => option.value)).toEqual([
      FUNCTION_IDS.copyName,
      FUNCTION_IDS.formatPath,
      FUNCTION_IDS.countDown,
      FUNCTION_IDS.classifyBuffer,
    ]);
    const otherOptions = Array.from(groups[1].querySelectorAll("option"));
    expect(otherOptions).toHaveLength(1);
    expect(otherOptions[0].value).toBe(FUNCTION_IDS.cleanupExample);
    expect(otherOptions[0].textContent).toBe(
      "cleanup_example \u2014 buffer.c:59\u201366 [Skipped] \u2014 UNSUPPORTED_CONSTRUCT: Function skipped: unsupported construct goto is not supported by CAG v1.",
    );

    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(requests).toEqual([
      functionsPath,
      graphPath(FUNCTION_IDS.copyName),
    ]);

    expect(screen.getByText("Scored")).toBeInTheDocument();
    expect(screen.getByText("Full mode")).toBeInTheDocument();
    expect(screen.queryByText("Lite mode")).not.toBeInTheDocument();

    const stats = screen.getByRole("group", { name: "Graph statistics" });
    expect(statValue(stats, "Nodes (stats)")).toBe("Nodes (stats)13");
    expect(statValue(stats, "Total edges (stats)")).toBe(
      "Total edges (stats)24",
    );
    expect(statValue(stats, "Rendered nodes")).toBe("Rendered nodes13");
    expect(statValue(stats, "Rendered edges")).toBe("Rendered edges24");
    expect(edgeCountTexts()).toEqual([
      "AST: 4",
      "CFG: 10",
      "Control: 3",
      "Data: 3",
      "Dominator: 2",
      "Post-dominator: 2",
    ]);

    const legend = screen.getByRole("region", { name: "Node kinds" });
    expect(within(legend).getAllByRole("listitem")).toHaveLength(12);
    expect(legend).toHaveTextContent("Entry (synthetic)");
    expect(legend).toHaveTextContent("Exit (synthetic)");
    expect(legend).toHaveTextContent("Block / label");
    expect(legend).toHaveTextContent("Expression");

    expect(cytoscapeMockState.createOptions).toHaveLength(1);
    const cy = lastCytoscapeInstance();
    const options = cytoscapeMockState.createOptions[0];
    expect(options.layout).toEqual({ name: "preset" });
    const elements = options.elements as Array<{
      group: string;
      classes?: string;
      data: Record<string, unknown>;
    }>;
    expect(elements.filter((element) => element.group === "nodes")).toHaveLength(
      13,
    );
    expect(elements.filter((element) => element.group === "edges")).toHaveLength(
      24,
    );

    // Non-CFG edges are dashed; CFG edges are solid.
    expect(cy.classesOf("edge-0-ast").has("cg-edge-dashed")).toBe(true);
    expect(cy.classesOf("edge-14-control").has("cg-edge-dashed")).toBe(true);
    expect(cy.classesOf("edge-17-data").has("cg-edge-dashed")).toBe(true);
    expect(cy.classesOf("edge-20-dom").has("cg-edge-dashed")).toBe(true);
    expect(cy.classesOf("edge-23-postdom").has("cg-edge-dashed")).toBe(true);
    expect(cy.classesOf("edge-4-cfg").has("cg-edge-dashed")).toBe(false);

    // CFG/data labels are rendered on the canvas; AST edges carry no label.
    expect(cy.record("edge-8-cfg")?.data.edgeLabel).toBe("case ';'");
    expect(cy.record("edge-17-data")?.data.edgeLabel).toBe("score");
    expect(cy.record("edge-0-ast")?.data.edgeLabel).toBe("");

    // Nodes are sized by attention and coloured by kind.
    const topNode = cy.record("n_call_weight");
    const entryNode = cy.record("n_entry");
    expect(Number(topNode?.data.size)).toBeGreaterThan(
      Number(entryNode?.data.size),
    );
    expect(topNode?.data.kind).toBe("call");
    expect(topNode?.data.color).toBe(nodeKindColor("call"));
    expect(entryNode?.data.color).toBe(nodeKindColor("entry"));
    expect(cy.record("edge-8-cfg")?.data.color).toBe(edgeTypeColor("cfg"));
    expect(cy.record("edge-17-data")?.data.color).toBe(edgeTypeColor("data"));

    // Entry/EXIT synthetic nodes get distinct shapes and borders in the stylesheet.
    const stylesheet = options.style as Array<{
      selector: string;
      style: Record<string, unknown>;
    }>;
    const rulesFor = (selector: string) =>
      stylesheet.filter((rule) => rule.selector === selector).map((rule) => rule.style);
    expect(rulesFor('node[kind="entry"]')).toContainEqual(
      expect.objectContaining({ shape: "ellipse" }),
    );
    expect(rulesFor('node[kind="entry"]')).toContainEqual(
      expect.objectContaining({
        "border-style": "double",
        "border-width": 4,
      }),
    );
    expect(rulesFor('node[kind="exit"]')).toContainEqual(
      expect.objectContaining({ shape: "octagon" }),
    );
    expect(rulesFor('node[kind="exit"]')).toContainEqual(
      expect.objectContaining({ "border-style": "dashed" }),
    );
    expect(rulesFor("edge.cg-edge-dashed")).toContainEqual(
      expect.objectContaining({ "line-style": "dashed" }),
    );

    // Hierarchy layout is rooted at the synthetic ENTRY node.
    expect(cy.layoutRuns[0]).toMatchObject({
      name: "breadthfirst",
      directed: true,
      roots: ["n_entry"],
      animate: false,
    });
  });

  it("honours a controlled functionId and refetches only for the new selection", async () => {
    const user = userEvent.setup();
    const onFunctionChange = vi.fn();
    const requests = setupFetch();
    renderGraphTab({
      functionId: FUNCTION_IDS.classifyBuffer,
      onFunctionChange,
    });

    const select = (await screen.findByRole("combobox", {
      name: "Function",
    })) as HTMLSelectElement;
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(select.value).toBe(FUNCTION_IDS.classifyBuffer);
    expect(requests).toEqual([
      functionsPath,
      graphPath(FUNCTION_IDS.classifyBuffer),
    ]);

    const firstInstance = lastCytoscapeInstance();
    await user.selectOptions(select, FUNCTION_IDS.copyName);

    expect(onFunctionChange).toHaveBeenCalledWith(FUNCTION_IDS.copyName);
    expect(select.value).toBe(FUNCTION_IDS.copyName);
    await waitFor(() =>
      expect(requests).toEqual([
        functionsPath,
        graphPath(FUNCTION_IDS.classifyBuffer),
        graphPath(FUNCTION_IDS.copyName),
      ]),
    );
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(firstInstance.destroyCount).toBe(1);
    expect(cytoscapeMockState.createOptions).toHaveLength(2);
  });
});

describe("GraphTab filters and table fallback", () => {
  it("toggles edge types in place without rebuilding and keeps selection", async () => {
    const user = userEvent.setup();
    setupFetch();
    renderGraphTab();
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);

    const cy = lastCytoscapeInstance();
    act(() => {
      cy.emitTap("node", "n_switch");
    });
    const inspector = screen.getByRole("region", { name: "Inspector" });
    expect(within(inspector).getByText("switch (c)")).toBeInTheDocument();
    expect(cy.classesOf("n_switch").has("cg-selected")).toBe(true);
    expect(cy.batchCount).toBeGreaterThanOrEqual(1);

    const filters = screen.getByRole("group", { name: "Edge type filters" });
    const checkboxes = within(filters).getAllByRole("checkbox");
    expect(
      checkboxes.map((checkbox) => checkbox.getAttribute("aria-label")),
    ).toEqual([
      "AST edges (4)",
      "CFG edges (10)",
      "Control edges (3)",
      "Data edges (3)",
      "Dominator edges (2)",
      "Post-dominator edges (2)",
    ]);
    for (const checkbox of checkboxes) {
      expect(checkbox).toBeChecked();
    }

    const cfgToggle = within(filters).getByRole("checkbox", {
      name: "CFG edges (10)",
    });
    const batchBefore = cy.batchCount;
    await user.click(cfgToggle);

    expect(cfgToggle).not.toBeChecked();
    const stats = screen.getByRole("group", { name: "Graph statistics" });
    expect(statValue(stats, "Rendered edges")).toBe("Rendered edges14");
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 14 visible edges\./);
    expect(latestDisplay(cy, "edge-4-cfg")).toBe("none");
    expect(latestDisplay(cy, "edge-0-ast")).toBe("element");
    expect(cy.batchCount).toBeGreaterThan(batchBefore);
    // Toggling updates the live instance instead of creating a new one.
    expect(cytoscapeMockState.createOptions).toHaveLength(1);
    expect(cy.destroyCount).toBe(0);

    // Selection survives filter changes.
    expect(within(inspector).getByText("switch (c)")).toBeInTheDocument();
    expect(cy.classesOf("n_switch").has("cg-selected")).toBe(true);

    await user.click(cfgToggle);
    expect(cfgToggle).toBeChecked();
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(latestDisplay(cy, "edge-4-cfg")).toBe("element");
    expect(cytoscapeMockState.createOptions).toHaveLength(1);
  });

  it("shows all six edge types in controls, stats and the table fallback", async () => {
    const user = userEvent.setup();
    setupFetch();
    renderGraphTab();
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);

    const cy = lastCytoscapeInstance();
    await user.click(screen.getByRole("button", { name: "Table" }));

    expect(screen.getByRole("button", { name: "Table" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(cy.destroyCount).toBe(1);
    expect(screen.queryByTestId("cytoscape-canvas")).not.toBeInTheDocument();

    const { nodesTable, edgesTable } = getTables();
    expect(nodesTable.querySelector("caption")?.textContent).toBe(
      "Graph nodes (13 of 13)",
    );
    expect(
      within(nodesTable)
        .getAllByRole("columnheader")
        .map((header) => header.textContent),
    ).toEqual(["ID", "Kind", "Lines", "Text", "Synthetic", "Attention"]);
    expect(nodesTable.querySelectorAll("tbody tr")).toHaveLength(13);

    expect(edgesTable.querySelector("caption")?.textContent).toBe(
      "Graph edges (24 of 24 total, 24 visible)",
    );
    expect(
      within(edgesTable)
        .getAllByRole("columnheader")
        .map((header) => header.textContent),
    ).toEqual(["Edge", "Source", "Target", "Type", "Label"]);
    expect(edgesTable.querySelectorAll("tbody tr")).toHaveLength(24);

    for (const label of [
      "AST",
      "CFG",
      "Control",
      "Data",
      "Dominator",
      "Post-dominator",
    ]) {
      expect(within(edgesTable).getAllByText(label).length).toBeGreaterThan(0);
    }

    // The controls remain available for all six edge types in table view.
    const filters = screen.getByRole("group", { name: "Edge type filters" });
    expect(within(filters).getAllByRole("checkbox")).toHaveLength(6);
  });

  it("filters, selects and respects edge toggles in the table", async () => {
    const user = userEvent.setup();
    setupFetch();
    renderGraphTab();
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    await user.click(screen.getByRole("button", { name: "Table" }));

    const inspector = screen.getByRole("region", { name: "Inspector" });
    let { nodesTable, edgesTable } = getTables();

    await user.click(
      within(nodesTable).getByRole("button", { name: "n_switch" }),
    );
    expect(
      within(nodesTable).getByRole("button", {
        name: "n_switch",
        pressed: true,
      }),
    ).toBeInTheDocument();
    expect(within(inspector).getByText("switch (c)")).toBeInTheDocument();

    await user.click(
      within(edgesTable).getByRole("button", {
        name: "Inspect edge n_switch to n_assign_score (cfg)",
      }),
    );
    expect(
      within(edgesTable).getByRole("button", {
        name: "Inspect edge n_switch to n_assign_score (cfg)",
        pressed: true,
      }),
    ).toBeInTheDocument();
    expect(definitionValue(inspector, "Type")).toBe("CFG (cfg)");
    expect(definitionValue(inspector, "Label")).toBe("case ';'");

    const filter = screen.getByLabelText("Filter table");
    await user.type(filter, "n_switch");
    ({ nodesTable, edgesTable } = getTables());
    expect(nodesTable.querySelector("caption")?.textContent).toBe(
      "Graph nodes (1 of 13)",
    );
    expect(edgesTable.querySelector("caption")?.textContent).toBe(
      "Graph edges (6 of 24 total, 24 visible)",
    );
    // Selection survives filtering (the selected edge is still listed).
    expect(
      within(edgesTable).getByRole("button", {
        name: "Inspect edge n_switch to n_assign_score (cfg)",
        pressed: true,
      }),
    ).toBeInTheDocument();

    await user.clear(filter);
    await user.type(filter, "zzzz-no-match");
    ({ nodesTable, edgesTable } = getTables());
    expect(nodesTable.querySelector("caption")?.textContent).toBe(
      "Graph nodes (0 of 13)",
    );
    expect(edgesTable.querySelector("caption")?.textContent).toBe(
      "Graph edges (0 of 24 total, 24 visible)",
    );
    expect(
      within(nodesTable).getByText("No nodes match the filter."),
    ).toBeInTheDocument();
    expect(
      within(edgesTable).getByText(
        "No edges are visible with the current filters.",
      ),
    ).toBeInTheDocument();

    await user.clear(filter);
    const filters = screen.getByRole("group", { name: "Edge type filters" });
    await user.click(
      within(filters).getByRole("checkbox", { name: "CFG edges (10)" }),
    );
    ({ nodesTable, edgesTable } = getTables());
    expect(edgesTable.querySelector("caption")?.textContent).toBe(
      "Graph edges (14 of 24 total, 14 visible)",
    );
    expect(
      within(edgesTable).queryByRole("button", {
        name: "Inspect edge n_switch to n_assign_score (cfg)",
      }),
    ).not.toBeInTheDocument();
    expect(within(edgesTable).queryByText("CFG")).not.toBeInTheDocument();
  });

  it("renders an empty-canvas placeholder when the graph has no nodes", async () => {
    setupFetch({ graph: () => makeEmptyGraph() });
    renderGraphTab({ functionId: FUNCTION_IDS.classifyBuffer });

    const emptyMessage = await screen.findByText(
      "This graph has no nodes to display.",
    );
    expect(emptyMessage.closest('[role="status"]')).not.toBeNull();
    expect(cytoscapeMockState.createOptions).toHaveLength(0);
    expect(
      screen.queryByRole("group", { name: /^Graph canvas:/ }),
    ).not.toBeInTheDocument();

    const stats = screen.getByRole("group", { name: "Graph statistics" });
    expect(statValue(stats, "Nodes (stats)")).toBe("Nodes (stats)0");
    expect(statValue(stats, "Total edges (stats)")).toBe(
      "Total edges (stats)0",
    );
    expect(statValue(stats, "Rendered nodes")).toBe("Rendered nodes0");
    expect(statValue(stats, "Rendered edges")).toBe("Rendered edges0");
    expect(edgeCountTexts()).toEqual([
      "AST: 0",
      "CFG: 0",
      "Control: 0",
      "Data: 0",
      "Dominator: 0",
      "Post-dominator: 0",
    ]);
  });
});

describe("GraphTab lite mode and attention focus", () => {
  it("disables data edges and attention focus in lite mode without fabricating edges", async () => {
    const user = userEvent.setup();
    const requests = setupFetch({ graph: () => makeLiteGraph() });
    renderGraphTab({ functionId: FUNCTION_IDS.classifyBuffer });

    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 21 visible edges\./);
    expect(screen.getByText("Lite mode")).toBeInTheDocument();
    expect(screen.queryByText("Full mode")).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Lite mode: data-flow (data) edges are omitted and attention scoring is not available.",
      ),
    ).toBeInTheDocument();
    expect(requests).toEqual([
      functionsPath,
      graphPath(FUNCTION_IDS.classifyBuffer),
    ]);

    const filters = screen.getByRole("group", { name: "Edge type filters" });
    const dataToggle = within(filters).getByRole("checkbox", {
      name: "Data edges \u2014 not in lite mode",
    });
    expect(dataToggle).toBeDisabled();
    expect(dataToggle).not.toBeChecked();
    expect(dataToggle.closest("label")).toHaveTextContent("not in lite mode");
    expect(within(filters).getByRole("checkbox", { name: "CFG edges (10)" })).toBeChecked();

    const focusButton = screen.getByRole("button", {
      name: "Attention focus",
    });
    expect(focusButton).toBeDisabled();
    expect(focusButton).toHaveAttribute("aria-pressed", "false");
    expect(
      screen.getByText(
        "Attention focus is unavailable in lite mode; lite graphs omit scoring and data-flow edges.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Top attention nodes" }),
    ).not.toBeInTheDocument();

    const cy = lastCytoscapeInstance();
    const edges = cy.records.filter((record) => record.group === "edges");
    expect(edges).toHaveLength(21);
    expect(edges.some((edge) => edge.data.type === "data")).toBe(false);
    expect(latestDisplay(cy, "edge-4-cfg")).toBe("element");

    const stats = screen.getByRole("group", { name: "Graph statistics" });
    expect(statValue(stats, "Rendered edges")).toBe("Rendered edges21");
    expect(edgeCountTexts()).toContain("Data: 0");

    await user.click(screen.getByRole("button", { name: "Table" }));
    const { nodesTable, edgesTable } = getTables();
    expect(edgesTable.querySelector("caption")?.textContent).toBe(
      "Graph edges (21 of 21 total, 21 visible)",
    );
    expect(within(edgesTable).queryByText("Data")).not.toBeInTheDocument();
    expect(within(nodesTable).getAllByText("not scored")).toHaveLength(13);
  });

  it("disables attention focus with a note when there are no attention weights", async () => {
    setupFetch({ graph: () => makeNoAttentionGraph() });
    renderGraphTab({ functionId: FUNCTION_IDS.classifyBuffer });

    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    const focusButton = screen.getByRole("button", {
      name: "Attention focus",
    });
    expect(focusButton).toBeDisabled();
    expect(
      screen.getByText(
        "Attention focus is unavailable because this graph has no attention weights.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Top attention nodes" }),
    ).not.toBeInTheDocument();

    const cy = lastCytoscapeInstance();
    const nodes = cy.records.filter((record) => record.group === "nodes");
    expect(nodes).toHaveLength(13);
    for (const node of nodes) {
      expect(node.data.size).toBe(28);
    }
  });

  it("disables attention focus for unscored functions that still have a graph", async () => {
    setupFetch({
      functions: sampleFunctions.items,
      graph: () => sampleGraph,
    });
    renderGraphTab({ functionId: FUNCTION_IDS.cleanupExample });

    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(screen.getByText("Function skipped")).toBeInTheDocument();
    const focusButton = screen.getByRole("button", {
      name: "Attention focus",
    });
    expect(focusButton).toBeDisabled();
    expect(
      screen.getByText(
        "Attention focus is only available for scored functions with attention weights.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Top attention nodes" }),
    ).not.toBeInTheDocument();
  });

  it("highlights the top attention nodes, dims the rest and syncs canvas/table selection", async () => {
    const user = userEvent.setup();
    setupFetch();
    renderGraphTab({ functionId: FUNCTION_IDS.classifyBuffer });
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);

    const topSection = await screen.findByRole("region", {
      name: "Top attention nodes",
    });
    const topButtons = within(topSection).getAllByRole("button");
    expect(topButtons).toHaveLength(4);
    expect(topButtons[0].textContent).toContain("#1");
    expect(topButtons[0].textContent).toContain("0.132");
    expect(topButtons[0].textContent).toContain("weight(c)");
    expect(topButtons[0].textContent).toContain("n_call_weight");
    expect(topButtons[1].textContent).toContain("#2");
    expect(topButtons[1].textContent).toContain("0.119");
    expect(topButtons[1].textContent).toContain("switch (c)");
    expect(topButtons[2].textContent).toContain("#3");
    expect(topButtons[2].textContent).toContain("0.108");
    expect(topButtons[3].textContent).toContain("#4");
    expect(topButtons[3].textContent).toContain("0.096");

    const focusButton = screen.getByRole("button", {
      name: "Attention focus",
    });
    expect(focusButton).toHaveAttribute("aria-pressed", "false");
    expect(
      screen.getByText(
        "Attention focus highlights the top 4 attention-weighted nodes and dims the rest.",
      ),
    ).toBeInTheDocument();

    const cy = lastCytoscapeInstance();
    await user.click(focusButton);

    expect(focusButton).toHaveAttribute("aria-pressed", "true");
    expect(
      screen.getByText(
        "Attention focus on: top 4 nodes highlighted, other nodes and edges dimmed.",
      ),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(
        /Attention focus is on; 4 top nodes are highlighted\./,
      ),
    ).toBeInTheDocument();

    for (const id of [
      "n_call_weight",
      "n_switch",
      "n_if_high",
      "n_assign_score",
    ]) {
      expect(cy.classesOf(id).has("cg-attention-top")).toBe(true);
      expect(cy.classesOf(id).has("cg-attention-dim")).toBe(false);
    }
    expect(cy.classesOf("n_entry").has("cg-attention-dim")).toBe(true);
    expect(cy.classesOf("n_loop_while").has("cg-attention-dim")).toBe(true);
    // Both endpoints are top nodes -> highlighted; otherwise dimmed.
    expect(cy.classesOf("edge-8-cfg").has("cg-attention-top")).toBe(true);
    expect(cy.classesOf("edge-18-data").has("cg-attention-top")).toBe(true);
    expect(cy.classesOf("edge-4-cfg").has("cg-attention-dim")).toBe(true);
    expect(cy.classesOf("edge-17-data").has("cg-attention-dim")).toBe(true);

    // Top-list click selects, centers and inspects the node.
    await user.click(topButtons[1]);
    const inspector = screen.getByRole("region", { name: "Inspector" });
    expect(within(inspector).getByText("switch (c)")).toBeInTheDocument();
    expect(definitionValue(inspector, "Kind")).toBe("Switch");
    expect(definitionValue(inspector, "ID")).toBe("n_switch");
    expect(definitionValue(inspector, "Lines")).toBe("L35");
    expect(definitionValue(inspector, "Synthetic")).toBe("No");
    expect(definitionValue(inspector, "Attention")).toBe("0.119");
    expect(topButtons[1]).toHaveAttribute("aria-pressed", "true");
    expect(cy.classesOf("n_switch").has("cg-selected")).toBe(true);
    expect(cy.centerCalls).toContain("n_switch");
    expect(cy.zoomValue).toBeGreaterThanOrEqual(1.1);

    // Turning focus off clears every dim/highlight class.
    await user.click(focusButton);
    expect(focusButton).toHaveAttribute("aria-pressed", "false");
    expect(cy.classesOf("n_call_weight").has("cg-attention-top")).toBe(false);
    expect(cy.classesOf("n_entry").has("cg-attention-dim")).toBe(false);
    expect(cy.classesOf("edge-8-cfg").has("cg-attention-top")).toBe(false);
    expect(cy.classesOf("edge-4-cfg").has("cg-attention-dim")).toBe(false);

    // Turn focus back on and switch to the table fallback.
    await user.click(focusButton);
    await user.click(screen.getByRole("button", { name: "Table" }));
    const { edgesTable } = getTables();
    const highlightClass = styles["cg-graph-table__row--highlight"];
    const dimClass = styles["cg-graph-table__row--dim"];
    expect(highlightClass).toBeTruthy();
    expect(dimClass).toBeTruthy();

    const topRow = document.querySelector('tr[data-node-id="n_switch"]');
    const dimRow = document.querySelector('tr[data-node-id="n_entry"]');
    expect(topRow?.className).toContain(highlightClass);
    expect(dimRow?.className).toContain(dimClass);
    const focusEdgeRow = edgesTable.querySelector('tr[data-edge-key="edge-8-cfg"]');
    const dimEdgeRow = edgesTable.querySelector(
      'tr[data-edge-key="edge-4-cfg"]',
    );
    expect(focusEdgeRow?.className).toContain(highlightClass);
    expect(dimEdgeRow?.className).toContain(dimClass);
    expect(
      screen.getByRole("button", { name: "Attention focus" }),
    ).toHaveAttribute("aria-pressed", "true");

    // Returning to graph view remounts the canvas with focus and selection applied.
    await user.click(screen.getByRole("button", { name: "Graph" }));
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(cytoscapeMockState.createOptions).toHaveLength(2);
    const remounted = lastCytoscapeInstance();
    expect(remounted.classesOf("n_call_weight").has("cg-attention-top")).toBe(
      true,
    );
    expect(remounted.classesOf("n_entry").has("cg-attention-dim")).toBe(true);
    expect(remounted.classesOf("n_switch").has("cg-selected")).toBe(true);
  });

  it("falls back to the highest attention weights when top_nodes is empty", async () => {
    const functionWithoutTopNodes: FunctionSummary = {
      ...classifyFunction,
      top_nodes: [],
    };
    setupFetch({
      functions: [...sampleFunctions.items, failedFunction].map((item) =>
        item.id === classifyFunction.id ? functionWithoutTopNodes : item,
      ),
    });
    renderGraphTab({ functionId: FUNCTION_IDS.classifyBuffer });

    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    const topSection = await screen.findByRole("region", {
      name: "Top attention nodes",
    });
    const topButtons = within(topSection).getAllByRole("button");
    expect(topButtons).toHaveLength(10);
    expect(topButtons[0].textContent).toContain("0.132");
    expect(topButtons[0].textContent).toContain("n_call_weight");
    expect(topButtons[9].textContent).toContain("0.051");
    expect(topButtons[9].textContent).toContain("n_decl_score");
    expect(topSection).not.toHaveTextContent("n_entry");

    expect(
      screen.getByText(
        "Attention focus highlights the top 10 attention-weighted nodes and dims the rest.",
      ),
    ).toBeInTheDocument();
  });
});

describe("GraphTab selection, inspector and attention formatting", () => {
  it("selects nodes and edges on the canvas and clears on background tap", async () => {
    setupFetch();
    renderGraphTab({ functionId: FUNCTION_IDS.classifyBuffer });
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);

    const cy = lastCytoscapeInstance();
    const inspector = screen.getByRole("region", { name: "Inspector" });
    expect(
      within(inspector).getByText(/Select a node or edge in the graph/),
    ).toBeInTheDocument();

    act(() => {
      cy.emitTap("node", "n_call_weight");
    });
    expect(within(inspector).getByText("weight(c)")).toBeInTheDocument();
    expect(definitionValue(inspector, "Kind")).toBe("Call");
    expect(definitionValue(inspector, "ID")).toBe("n_call_weight");
    expect(definitionValue(inspector, "Lines")).toBe("L37");
    expect(definitionValue(inspector, "Synthetic")).toBe("No");
    expect(definitionValue(inspector, "Attention")).toBe("0.132");
    const tokens = within(inspector).getByRole("list", { name: "Node tokens" });
    expect(
      within(tokens)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["weight", "(", "c", ")"]);
    expect(cy.classesOf("n_call_weight").has("cg-selected")).toBe(true);

    act(() => {
      cy.emitTap("node", "n_entry");
    });
    expect(within(inspector).getByText("ENTRY classify_buffer")).toBeInTheDocument();
    expect(definitionValue(inspector, "Kind")).toBe("Entry (synthetic)");
    expect(definitionValue(inspector, "Synthetic")).toBe("Yes");
    expect(cy.classesOf("n_call_weight").has("cg-selected")).toBe(false);
    expect(cy.classesOf("n_entry").has("cg-selected")).toBe(true);

    act(() => {
      cy.emitTap("edge", "edge-8-cfg");
    });
    expect(cy.classesOf("n_entry").has("cg-selected")).toBe(false);
    expect(cy.classesOf("edge-8-cfg").has("cg-selected-edge")).toBe(true);
    expect(definitionValue(inspector, "Type")).toBe("CFG (cfg)");
    expect(definitionValue(inspector, "Label")).toBe("case ';'");
    expect(definitionValue(inspector, "Source")).toContain("n_switch");
    expect(definitionValue(inspector, "Source")).toContain("switch (c)");
    expect(definitionValue(inspector, "Target")).toContain("n_assign_score");
    expect(within(inspector).getByText(/\(n_switch\) \u2192/)).toBeInTheDocument();

    act(() => {
      cy.emitTap("edge", "edge-0-ast");
    });
    expect(cy.classesOf("edge-8-cfg").has("cg-selected-edge")).toBe(false);
    expect(cy.classesOf("edge-0-ast").has("cg-selected-edge")).toBe(true);
    expect(definitionValue(inspector, "Type")).toBe("AST (ast)");
    expect(definitionValue(inspector, "Label")).toBe("condition");

    // Edges without a label show an em dash.
    act(() => {
      cy.emitTap("edge", "edge-4-cfg");
    });
    expect(definitionValue(inspector, "Type")).toBe("CFG (cfg)");
    expect(definitionValue(inspector, "Label")).toBe("\u2014");

    // Background tap clears selection and resets the inspector.
    act(() => {
      cy.emitTap("background");
    });
    expect(cy.classesOf("edge-4-cfg").has("cg-selected-edge")).toBe(false);
    expect(
      within(inspector).getByText(/Select a node or edge in the graph/),
    ).toBeInTheDocument();
  });

  it("shows 'not scored' and 'no tokens' in the inspector and table", async () => {
    const user = userEvent.setup();
    const noAttention = makeNoAttentionGraph();
    const graph = makeGraph({
      nodes: noAttention.nodes.map((node) =>
        node.id === "n_switch" ? { ...node, tokens: [] } : node,
      ),
    });
    setupFetch({ graph: () => graph });
    renderGraphTab({ functionId: FUNCTION_IDS.classifyBuffer });
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);

    const inspector = screen.getByRole("region", { name: "Inspector" });
    act(() => {
      lastCytoscapeInstance().emitTap("node", "n_switch");
    });
    expect(definitionValue(inspector, "Attention")).toBe("not scored");
    expect(within(inspector).getByText("No tokens")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Table" }));
    const { nodesTable } = getTables();
    expect(within(nodesTable).getAllByText("not scored")).toHaveLength(13);
  });
});

describe("GraphTab metadata, diagnostics and errors", () => {
  it("shows an empty state when graph is null for a scored function", async () => {
    setupFetch({ graph: () => null });
    renderGraphTab({ functionId: FUNCTION_IDS.classifyBuffer });

    expect(
      await screen.findByRole("heading", {
        level: 2,
        name: "No graph available for this function",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("The server returned no CAG graph for this function."),
    ).toBeInTheDocument();
    expect(screen.queryByText("Full mode")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("group", { name: /^Graph canvas:/ }),
    ).not.toBeInTheDocument();
    // The picker stays visible.
    const select = screen.getByRole("combobox", { name: "Function" });
    expect(select).toHaveValue(FUNCTION_IDS.classifyBuffer);
  });

  it("shows skipped and failed banners with diagnostics when no graph exists", async () => {
    setupFetch({ graph: () => null });
    const { unmount } = renderGraphTab({
      functionId: FUNCTION_IDS.cleanupExample,
    });

    expect(
      await screen.findByRole("heading", {
        level: 2,
        name: "No graph available for this function",
      }),
    ).toBeInTheDocument();
    const skippedAlert = screen.getByRole("alert");
    expect(within(skippedAlert).getByText("Function skipped")).toBeInTheDocument();
    expect(
      within(skippedAlert).getByText("UNSUPPORTED_CONSTRUCT"),
    ).toBeInTheDocument();
    expect(skippedAlert).toHaveTextContent(
      "Function skipped: unsupported construct goto is not supported by CAG v1.",
    );
    expect(
      screen.getByText(
        "This function was skipped or failed during CAG construction, so no graph was produced. See the diagnostics above for the reason.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Skipped")).toBeInTheDocument();
    unmount();

    resetCytoscapeMock();
    setupFetch({
      functions: [...sampleFunctions.items, failedFunction],
      graph: () => null,
    });
    renderGraphTab({ functionId: FUNCTION_IDS.failedExample });

    expect(
      await screen.findByRole("heading", {
        level: 2,
        name: "No graph available for this function",
      }),
    ).toBeInTheDocument();
    const failedAlert = screen.getByRole("alert");
    expect(within(failedAlert).getByText("Function failed")).toBeInTheDocument();
    expect(failedAlert).toHaveTextContent(
      "Graph construction failed for this function.",
    );
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });

  it("selects the first skipped/failed function when no function is scored", async () => {
    const requests = setupFetch({
      functions: [cleanupFunction, failedFunction],
      graph: () => null,
    });
    renderGraphTab();

    const heading = await screen.findByRole("heading", {
      level: 2,
      name: "No graph available for this function",
    });
    expect(heading).toBeInTheDocument();
    const select = screen.getByRole("combobox", {
      name: "Function",
    }) as HTMLSelectElement;
    expect(select.value).toBe(FUNCTION_IDS.cleanupExample);
    expect(select.querySelector('optgroup[label="Scored"]')).toBeNull();
    const otherGroup = select.querySelector(
      'optgroup[label="Unscored, skipped or failed"]',
    );
    expect(otherGroup?.querySelectorAll("option")).toHaveLength(2);
    const alert = screen.getByRole("alert");
    expect(within(alert).getByText("Function skipped")).toBeInTheDocument();
    expect(requests).toEqual([
      functionsPath,
      graphPath(FUNCTION_IDS.cleanupExample),
    ]);
  });

  it("shows scored diagnostics and graph warnings", async () => {
    const withDiagnostics: FunctionSummary = {
      ...classifyFunction,
      diagnostics: [
        {
          code: "PARTIAL_GRAPH",
          severity: "warning",
          stage: "cag",
          message: "Some edges were dropped.",
        },
      ],
    };
    setupFetch({
      functions: sampleFunctions.items.map((item) =>
        item.id === withDiagnostics.id ? withDiagnostics : item,
      ),
      graph: () =>
        makeGraph({
          warnings: [
            { code: "NODE_LIMIT", message: "Graph truncated to 13 nodes." },
          ],
        }),
    });
    renderGraphTab({ functionId: FUNCTION_IDS.classifyBuffer });
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);

    const alerts = screen.getAllByRole("alert");
    expect(alerts).toHaveLength(2);
    const diagnosticAlert = alerts.find((alert) =>
      alert.textContent?.includes("Function diagnostics"),
    );
    const warningAlert = alerts.find((alert) =>
      alert.textContent?.includes("Graph warnings"),
    );
    expect(diagnosticAlert).toBeDefined();
    expect(diagnosticAlert).toHaveTextContent("PARTIAL_GRAPH");
    expect(diagnosticAlert).toHaveTextContent("Some edges were dropped.");
    expect(warningAlert).toBeDefined();
    expect(warningAlert).toHaveTextContent("NODE_LIMIT");
    expect(warningAlert).toHaveTextContent("Graph truncated to 13 nodes.");
  });

  it("renders the empty function list with a link back to the dashboard", async () => {
    const requests = setupFetch({ functions: [] });
    renderGraphTab();

    expect(
      await screen.findByRole("heading", { level: 2, name: "No functions to graph" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to dashboard" })).toHaveAttribute(
      "href",
      "/app",
    );
    expect(requests).toEqual([functionsPath]);
    expect(
      screen.queryByRole("combobox", { name: "Function" }),
    ).not.toBeInTheDocument();
  });

  it("surfaces function errors with retry", async () => {
    const user = userEvent.setup();
    let calls = 0;
    const requests = setupFetch({
      functionsResponse: () => {
        calls += 1;
        if (calls === 1) {
          return errorResponse(500, "INTERNAL_ERROR", "Functions unavailable.");
        }
        return jsonResponse(functionList(sampleFunctions.items));
      },
    });
    renderGraphTab();

    expect(
      await screen.findByRole("heading", { level: 2, name: "Could not load functions" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Functions unavailable.")).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Function" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(calls).toBe(2);
    expect(requests).toEqual([
      functionsPath,
      functionsPath,
      graphPath(FUNCTION_IDS.copyName),
    ]);
  });

  it("keeps the picker visible on graph errors and retries", async () => {
    const user = userEvent.setup();
    let graphCalls = 0;
    const requests = setupFetch({
      graphResponse: () => {
        graphCalls += 1;
        if (graphCalls === 1) {
          return errorResponse(500, "INTERNAL_ERROR", "Graph unavailable.");
        }
        return undefined;
      },
    });
    renderGraphTab();

    expect(
      await screen.findByRole("heading", { level: 2, name: "Could not load graph" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Graph unavailable.")).toBeInTheDocument();
    const select = screen.getByRole("combobox", { name: "Function" });
    expect(select).toHaveValue(FUNCTION_IDS.copyName);
    expect(cytoscapeMockState.createOptions).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(graphCalls).toBe(2);
    expect(requests).toEqual([
      functionsPath,
      graphPath(FUNCTION_IDS.copyName),
      graphPath(FUNCTION_IDS.copyName),
    ]);
  });

  it("renders not-found states with a link back to the dashboard", async () => {
    setupFetch({
      functionsResponse: () =>
        errorResponse(404, "NOT_FOUND", "Scan not found."),
    });
    const { unmount } = renderGraphTab();

    expect(
      await screen.findByRole("heading", { level: 2, name: "Scan not found" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to dashboard" })).toHaveAttribute(
      "href",
      "/app",
    );
    unmount();

    resetCytoscapeMock();
    setupFetch();
    renderGraphTab({ functionId: "missing-function-id" });

    expect(
      await screen.findByRole("heading", { level: 2, name: "Graph not found" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to dashboard" })).toHaveAttribute(
      "href",
      "/app",
    );
    const select = screen.getByRole("combobox", { name: "Function" });
    expect(select).toHaveValue("missing-function-id");
    expect(select).toHaveTextContent("Unknown function (missing-function-id)");
  });
});

describe("GraphTab canvas controls and lifecycle", () => {
  it("supports fit, zoom, reset, layout switching, resize and destroy", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("ResizeObserver", FakeResizeObserver);
    setupFetch();
    const { unmount } = renderGraphTab({
      functionId: FUNCTION_IDS.classifyBuffer,
    });
    await waitForCanvasSummary(/^Graph canvas: 13 nodes and 24 visible edges\./);

    const cy = lastCytoscapeInstance();
    expect(cy.layoutRuns).toHaveLength(1);
    expect(cy.layoutRuns[0]).toMatchObject({
      name: "breadthfirst",
      roots: ["n_entry"],
    });

    const controls = screen.getByRole("group", {
      name: "Graph view controls",
    });
    await user.click(within(controls).getByRole("button", { name: "Zoom in" }));
    expect(cy.zoomValue).toBeCloseTo(1.2);
    await user.click(within(controls).getByRole("button", { name: "Zoom in" }));
    expect(cy.zoomValue).toBeCloseTo(1.44);
    await user.click(within(controls).getByRole("button", { name: "Zoom out" }));
    expect(cy.zoomValue).toBeCloseTo(1.2);

    await user.click(within(controls).getByRole("button", { name: "Fit" }));
    expect(cy.fitCount).toBe(1);

    await user.click(within(controls).getByRole("button", { name: "Reset" }));
    expect(cy.fitCount).toBe(2);
    expect(cy.layoutRuns).toHaveLength(2);
    expect(cy.layoutRuns[1]).toMatchObject({
      name: "breadthfirst",
      roots: ["n_entry"],
    });

    const layoutSelect = within(controls).getByLabelText("Layout");
    await user.selectOptions(layoutSelect, "force");
    expect(cy.layoutRuns).toHaveLength(3);
    expect(cy.layoutRuns[2]).toMatchObject({
      name: "cose",
      animate: false,
      randomize: false,
      fit: true,
    });
    const nodeRecords = cy.records.filter((record) => record.group === "nodes");
    expect(nodeRecords).toHaveLength(13);
    for (const node of nodeRecords) {
      expect(node.position).not.toBeNull();
    }

    // Force layout positions are deterministic for the same graph and mode.
    const firstPositions = nodeRecords.map((node) => ({ ...node.position }));
    await user.selectOptions(layoutSelect, "hierarchy");
    expect(cy.layoutRuns.at(-1)).toMatchObject({ name: "breadthfirst" });
    await user.selectOptions(layoutSelect, "force");
    expect(
      nodeRecords.map((node) => ({ ...node.position })),
    ).toEqual(firstPositions);

    // ResizeObserver and window resize both resize the live instance.
    expect(FakeResizeObserver.instances).toHaveLength(1);
    const resizeCountBefore = cy.resizeCount;
    act(() => {
      FakeResizeObserver.instances[0].trigger();
    });
    expect(cy.resizeCount).toBe(resizeCountBefore + 1);
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });
    expect(cy.resizeCount).toBe(resizeCountBefore + 2);

    unmount();
    expect(cy.destroyCount).toBe(1);
    expect(FakeResizeObserver.instances[0].disconnected).toBe(true);
  });
});

// Keep the helper referenced so unused-import checks stay green if a test is
// trimmed in the future.
void graphApiHandler;
