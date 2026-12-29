/**
 * Shared fixtures and API mocks for Graph Explorer tests (owner W10).
 *
 * Uses the repository's frozen JSON fixtures so tests exercise the real
 * `sample-graph.json` / `sample-functions.json` shapes.
 */

import sampleFunctionsJson from "../../../../../fixtures/sample-functions.json";
import sampleGraphJson from "../../../../../fixtures/sample-graph.json";
import {
  errorResponse,
  jsonResponse,
  type FetchHandler,
} from "@/test/testUtils";
import type {
  CagGraph,
  FunctionGraph,
  FunctionList,
  FunctionSummary,
  GraphStats,
} from "@/lib/api";

export const SCAN_ID = "11111111-1111-4111-8111-111111111111";

export const FUNCTION_IDS = {
  copyName: "c1000000-0000-4000-8000-000000000001",
  formatPath: "c1000000-0000-4000-8000-000000000002",
  countDown: "c1000000-0000-4000-8000-000000000004",
  classifyBuffer: "c1000000-0000-4000-8000-000000000003",
  cleanupExample: "c1000000-0000-4000-8000-000000000005",
  failedExample: "c1000000-0000-4000-8000-000000000006",
} as const;

export const sampleFunctions = sampleFunctionsJson as unknown as FunctionList;
export const sampleGraphResponse =
  sampleGraphJson as unknown as FunctionGraph;

if (!sampleGraphResponse.graph) {
  throw new Error("sample-graph.json fixture must include a graph");
}

export const sampleGraph: CagGraph = sampleGraphResponse.graph;

export function functionById(id: string): FunctionSummary {
  const found = sampleFunctions.items.find((item) => item.id === id);
  if (!found) {
    throw new Error(`No sample function with id ${id}`);
  }
  return found;
}

export const copyNameFunction = functionById(FUNCTION_IDS.copyName);
export const formatPathFunction = functionById(FUNCTION_IDS.formatPath);
export const countDownFunction = functionById(FUNCTION_IDS.countDown);
export const classifyFunction = functionById(FUNCTION_IDS.classifyBuffer);
export const cleanupFunction = functionById(FUNCTION_IDS.cleanupExample);

export const failedFunction: FunctionSummary = {
  ...cleanupFunction,
  id: FUNCTION_IDS.failedExample,
  function_name: "broken_example",
  start_line: 70,
  end_line: 74,
  status: "failed",
  diagnostics: [
    {
      code: "CAG_BUILD_FAILED",
      severity: "error",
      stage: "cag",
      message: "Graph construction failed for this function.",
    },
  ],
};

export function functionList(
  functions: readonly FunctionSummary[],
): FunctionList {
  return { items: [...functions], total: functions.length };
}

export function functionGraph(
  fn: FunctionSummary,
  graph: CagGraph | null = sampleGraph,
): FunctionGraph {
  return { function: fn, graph };
}

export function makeGraph(overrides: Partial<CagGraph> = {}): CagGraph {
  return { ...sampleGraph, ...overrides };
}

/** A lite-mode graph: no data edges and no attention weights. */
export function makeLiteGraph(): CagGraph {
  const edges = sampleGraph.edges.filter((edge) => edge.type !== "data");
  const nodes = sampleGraph.nodes.map((node) => ({
    ...node,
    attention: null,
  }));
  const edgeCounts = {
    ...sampleGraph.stats.edge_counts,
    data: 0,
  };
  const stats: GraphStats = {
    node_count: nodes.length,
    total_edges: edges.length,
    edge_counts: edgeCounts,
  };
  return {
    ...sampleGraph,
    mode: "lite",
    nodes,
    edges,
    stats,
  };
}

/** A full-mode graph whose nodes all have null attention weights. */
export function makeNoAttentionGraph(): CagGraph {
  return {
    ...sampleGraph,
    nodes: sampleGraph.nodes.map((node) => ({
      ...node,
      attention: null,
    })),
  };
}

/** Empty graph used for the 0-node canvas test. */
export function makeEmptyGraph(): CagGraph {
  return {
    ...sampleGraph,
    nodes: [],
    edges: [],
    stats: {
      node_count: 0,
      total_edges: 0,
      edge_counts: {
        ast: 0,
        cfg: 0,
        control: 0,
        data: 0,
        dom: 0,
        postdom: 0,
      },
    },
    warnings: [],
  };
}

export const functionsPath = `/api/v1/scans/${SCAN_ID}/functions`;

export function graphPath(functionId: string): string {
  return `${functionsPath}/${encodeURIComponent(functionId)}/graph`;
}

export interface GraphApiOptions {
  /** Function summaries served by `GET /scans/:id/functions`. */
  functions?: readonly FunctionSummary[];
  /** Override the whole functions response (e.g. to fail once and retry). */
  functionsResponse?: () => Response | Promise<Response>;
  /** Graph returned for a known function; defaults to `sampleGraph`. */
  graph?: (fn: FunctionSummary) => CagGraph | null;
  /** Override a specific graph response; return undefined to fall through. */
  graphResponse?: (
    functionId: string,
  ) => Response | Promise<Response> | undefined;
  onFunctionsRequest?: () => void;
  onGraphRequest?: (functionId: string) => void;
}

/**
 * Builds a fetch handler for the functions and graph endpoints. Returns
 * `undefined` for unrelated URLs so it composes with `authenticatedHandler`.
 */
export function graphApiOverride(options: GraphApiOptions = {}): (
  url: string,
  init: RequestInit,
) => Response | Promise<Response> | undefined {
  const functions = options.functions ?? sampleFunctions.items;
  return (url: string) => {
    const path = url.split("?")[0];
    if (path === functionsPath) {
      options.onFunctionsRequest?.();
      if (options.functionsResponse) {
        return options.functionsResponse();
      }
      return jsonResponse(functionList(functions));
    }
    const prefix = `${functionsPath}/`;
    if (path.startsWith(prefix) && path.endsWith("/graph")) {
      const encoded = path.slice(prefix.length, -"/graph".length);
      if (!encoded || encoded.includes("/")) {
        return undefined;
      }
      const functionId = decodeURIComponent(encoded);
      options.onGraphRequest?.(functionId);
      const override = options.graphResponse?.(functionId);
      if (override !== undefined) {
        return override;
      }
      const fn = functions.find((item) => item.id === functionId);
      if (!fn) {
        return errorResponse(
          404,
          "NOT_FOUND",
          `Function ${functionId} was not found.`,
        );
      }
      const graph = options.graph ? options.graph(fn) : sampleGraph;
      return jsonResponse(functionGraph(fn, graph));
    }
    return undefined;
  };
}

/** Standalone fetch handler that 404s any unrelated URL. */
export function graphApiHandler(options: GraphApiOptions = {}): FetchHandler {
  const override = graphApiOverride(options);
  return (url, init) =>
    override(url, init) ??
    errorResponse(404, "NOT_FOUND", "Not found.");
}
