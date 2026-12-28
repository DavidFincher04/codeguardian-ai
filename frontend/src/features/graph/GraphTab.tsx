import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { Alert, Badge, Button, EmptyState, ErrorState, Spinner } from "@/components/ui";
import {
  ApiError,
  api,
  queryKeys,
  type CagGraph,
  type Diagnostic,
  type EdgeType,
  type FunctionStatus,
  type FunctionSummary,
} from "@/lib/api";
import { edgeTypeColor } from "@/lib/colors";
import { cx } from "@/lib/cx";

import { CytoscapeGraph, type GraphFocusRequest } from "./CytoscapeGraph";
import { GraphControls } from "./GraphControls";
import { GraphInspector } from "./GraphInspector";
import { GraphLegend } from "./GraphLegend";
import { GraphTableView } from "./GraphTableView";
import { GraphTopNodes } from "./GraphTopNodes";
import {
  DASHED_EDGE_TYPES,
  EDGE_TYPES,
  EDGE_TYPE_LABELS,
  formatAttention,
  formatLineRange,
} from "./constants";
import {
  allEdgeTypesVisible,
  attentionTopNodes,
  canUseAttentionFocus,
  computeEdgeTypeCounts,
  countRenderedEdges,
  graphHasAttention,
  listEdges,
  type EdgeTypeVisibility,
  type GraphSelection,
} from "./graphModel";
import styles from "./graph.module.css";

export interface GraphTabProps {
  scanId: string;
  /**
   * Optional controlled function id (e.g. from the workspace or the
   * `?function=` query parameter). When omitted the tab defaults to the first
   * scored function returned by the API.
   */
  functionId?: string;
  /** Called when the user picks a different function (used by the page to sync `?function=`). */
  onFunctionChange?: (functionId: string) => void;
}

const STATUS_ORDER: Record<FunctionStatus, number> = {
  scored: 0,
  skipped: 1,
  failed: 2,
};

const STATUS_LABELS: Record<FunctionStatus, string> = {
  scored: "Scored",
  skipped: "Skipped",
  failed: "Failed",
};

function isNotFoundError(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.status === 404 || error.code === "NOT_FOUND")
  );
}

function sortFunctions(functions: readonly FunctionSummary[]): FunctionSummary[] {
  return [...functions].sort(
    (a, b) => (STATUS_ORDER[a.status] ?? 3) - (STATUS_ORDER[b.status] ?? 3),
  );
}

function functionOptionLabel(fn: FunctionSummary): string {
  const base = `${fn.function_name} \u2014 ${fn.filename}:${fn.start_line}\u2013${fn.end_line} [${STATUS_LABELS[fn.status]}]`;
  const reason = fn.diagnostics[0];
  if ((fn.status === "skipped" || fn.status === "failed") && reason) {
    return `${base} \u2014 ${reason.code}: ${reason.message}`;
  }
  return base;
}

function DiagnosticList({ diagnostics }: { diagnostics: readonly Diagnostic[] }) {
  return (
    <ul className={styles["cg-graph-diagnostics"]}>
      {diagnostics.map((diagnostic, index) => (
        <li key={`${diagnostic.code}-${index}`}>
          <strong>{diagnostic.code}</strong> ({diagnostic.severity}):{" "}
          {diagnostic.message}
        </li>
      ))}
    </ul>
  );
}

function GraphNotFound({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className={styles["cg-graph-not-found"]}>
      <EmptyState
        headingLevel={2}
        title={title}
        description={description}
        action={<Link to="/app">Back to dashboard</Link>}
      />
    </div>
  );
}

export function GraphTab({ scanId, functionId, onFunctionChange }: GraphTabProps) {
  const functionsQuery = useQuery({
    queryKey: queryKeys.functions.list(scanId),
    queryFn: () => api.results.functions(scanId),
    enabled: Boolean(scanId),
  });

  const functions = useMemo(
    () => sortFunctions(functionsQuery.data?.items ?? []),
    [functionsQuery.data],
  );

  const [selectedId, setSelectedId] = useState<string | null>(
    functionId && functionId.length > 0 ? functionId : null,
  );

  // Follow the controlled prop (browser back/forward, URL edits, workspace).
  useEffect(() => {
    setSelectedId(functionId && functionId.length > 0 ? functionId : null);
  }, [functionId]);

  // Default to the first scored function (or the first function) once loaded.
  useEffect(() => {
    if (functionId && functionId.length > 0) {
      return;
    }
    if (functions.length === 0) {
      return;
    }
    if (selectedId && functions.some((fn) => fn.id === selectedId)) {
      return;
    }
    const firstScored = functions.find((fn) => fn.status === "scored");
    setSelectedId((firstScored ?? functions[0]).id);
  }, [functions, functionId, selectedId]);

  const graphQuery = useQuery({
    queryKey: queryKeys.graph.detail(scanId, selectedId ?? "__none__"),
    queryFn: () => {
      if (!selectedId) {
        throw new Error("No function selected");
      }
      return api.results.graph(scanId, selectedId);
    },
    enabled: Boolean(scanId && selectedId),
  });

  const graphData = graphQuery.data;
  const graph: CagGraph | null = graphData?.graph ?? null;
  const selectedFunction =
    graphData?.function ??
    functions.find((fn) => fn.id === selectedId) ??
    null;
  const status = selectedFunction?.status ?? "";

  const [visibility, setVisibility] = useState<EdgeTypeVisibility>(() =>
    allEdgeTypesVisible(),
  );
  const [attentionFocus, setAttentionFocus] = useState(false);
  const [selection, setSelection] = useState<GraphSelection | null>(null);
  const [focusRequest, setFocusRequest] = useState<GraphFocusRequest | null>(
    null,
  );
  const [view, setView] = useState<"graph" | "table">("graph");
  const focusNonceRef = useRef(0);

  // Reset view-local state whenever a different graph arrives.
  useEffect(() => {
    setSelection(null);
    setFocusRequest(null);
    setAttentionFocus(false);
    setVisibility(allEdgeTypesVisible());
  }, [graph]);

  const isLite = graph?.mode === "lite";

  const effectiveVisibility = useMemo<EdgeTypeVisibility>(() => {
    if (isLite) {
      return { ...visibility, data: false };
    }
    return visibility;
  }, [isLite, visibility]);

  const edges = useMemo(() => (graph ? listEdges(graph) : []), [graph]);
  const computedCounts = useMemo(
    () => computeEdgeTypeCounts(graph?.edges ?? []),
    [graph],
  );
  const visibleEdgeCount = useMemo(
    () => countRenderedEdges(edges, effectiveVisibility),
    [edges, effectiveVisibility],
  );

  const attentionAvailable = graph
    ? canUseAttentionFocus(graph, status)
    : false;
  const topNodes = useMemo(
    () =>
      graph && attentionAvailable
        ? attentionTopNodes(graph, selectedFunction?.top_nodes ?? [])
        : [],
    [graph, attentionAvailable, selectedFunction],
  );
  const effectiveAttentionFocus = attentionAvailable && attentionFocus;

  function handleFunctionChange(nextId: string) {
    setSelectedId(nextId);
    onFunctionChange?.(nextId);
  }

  function handleToggleEdgeType(type: EdgeType) {
    if (type === "data" && isLite) {
      return;
    }
    setVisibility((prev) => ({ ...prev, [type]: !prev[type] }));
  }

  function handleSelectTopNode(nodeId: string) {
    setSelection({ kind: "node", id: nodeId });
    focusNonceRef.current += 1;
    setFocusRequest({ nodeId, nonce: focusNonceRef.current });
  }

  let attentionHint = "Attention focus is unavailable for this graph.";
  if (selectedFunction && selectedFunction.status !== "scored") {
    attentionHint =
      "Attention focus is only available for scored functions with attention weights.";
  } else if (isLite) {
    attentionHint =
      "Attention focus is unavailable in lite mode; lite graphs omit scoring and data-flow edges.";
  } else if (graph && !graphHasAttention(graph)) {
    attentionHint =
      "Attention focus is unavailable because this graph has no attention weights.";
  } else if (effectiveAttentionFocus) {
    attentionHint = `Attention focus on: top ${topNodes.length} nodes highlighted, other nodes and edges dimmed.`;
  } else if (graph) {
    attentionHint = `Attention focus highlights the top ${topNodes.length} attention-weighted nodes and dims the rest.`;
  }

  const statusTone =
    selectedFunction?.status === "scored"
      ? "success"
      : selectedFunction?.status === "failed"
        ? "danger"
        : "warning";

  const scoredFunctions = functions.filter((fn) => fn.status === "scored");
  const otherFunctions = functions.filter((fn) => fn.status !== "scored");
  const selectedIsUnknown =
    Boolean(selectedId) && !functions.some((fn) => fn.id === selectedId);

  const renderFunctionOption = (fn: FunctionSummary) => (
    <option key={fn.id} value={fn.id} title={functionOptionLabel(fn)}>
      {functionOptionLabel(fn)}
    </option>
  );

  return (
    <section className={styles["cg-graph-tab"]} aria-label="Function graph">
      {functionsQuery.isLoading && (
        <div className={styles["cg-graph-panel"]}>
          <Spinner label={"Loading functions\u2026"} />
        </div>
      )}

      {functionsQuery.isError &&
        (isNotFoundError(functionsQuery.error) ? (
          <GraphNotFound
            title="Scan not found"
            description="We could not find this scan, or you do not have access to it."
          />
        ) : (
          <ErrorState
            title="Could not load functions"
            error={functionsQuery.error}
            onRetry={() => {
              void functionsQuery.refetch();
            }}
          />
        ))}

      {functionsQuery.isSuccess && functions.length === 0 && (
        <div className={styles["cg-graph-not-found"]}>
          <EmptyState
            headingLevel={2}
            title="No functions to graph"
            description="This scan has no functions that can be displayed in the Graph Explorer yet. The scan may still be running, or it may not contain any supported functions."
            action={<Link to="/app">Back to dashboard</Link>}
          />
        </div>
      )}

      {functionsQuery.isSuccess && functions.length > 0 && (
        <>
          <div className={styles["cg-graph-toolbar"]}>
            <div className={styles["cg-graph-toolbar__field"]}>
              <label
                className={styles["cg-graph-toolbar__label"]}
                htmlFor="cg-graph-function-select"
              >
                Function
              </label>
              <select
                id="cg-graph-function-select"
                className={styles["cg-graph-toolbar__select"]}
                value={selectedId ?? ""}
                onChange={(event) => handleFunctionChange(event.target.value)}
                aria-label="Function"
              >
                {(!selectedId || selectedIsUnknown) && (
                  <option value={selectedId ?? ""}>
                    {selectedIsUnknown
                      ? `Unknown function (${selectedId})`
                      : "Select a function\u2026"}
                  </option>
                )}
                {scoredFunctions.length > 0 && (
                  <optgroup label="Scored">
                    {scoredFunctions.map(renderFunctionOption)}
                  </optgroup>
                )}
                {otherFunctions.length > 0 && (
                  <optgroup label="Unscored, skipped or failed">
                    {otherFunctions.map(renderFunctionOption)}
                  </optgroup>
                )}
              </select>
            </div>

            {selectedFunction && (
              <Badge tone={statusTone} dot>
                {STATUS_LABELS[selectedFunction.status]}
              </Badge>
            )}
            {graph && (
              <Badge tone={isLite ? "warning" : "success"} dot>
                {isLite ? "Lite mode" : "Full mode"}
              </Badge>
            )}

            <div className={styles["cg-graph-toolbar__spacer"]} />

            <div
              className={styles["cg-graph-toolbar__actions"]}
              role="group"
              aria-label="View mode"
            >
              <Button
                variant={view === "graph" ? "primary" : "secondary"}
                size="sm"
                aria-pressed={view === "graph"}
                onClick={() => setView("graph")}
              >
                Graph
              </Button>
              <Button
                variant={view === "table" ? "primary" : "secondary"}
                size="sm"
                aria-pressed={view === "table"}
                onClick={() => setView("table")}
              >
                Table
              </Button>
            </div>
          </div>

          {selectedFunction &&
            (selectedFunction.status === "skipped" ||
              selectedFunction.status === "failed" ||
              selectedFunction.diagnostics.length > 0) && (
              <div className={styles["cg-graph-banner"]}>
                {selectedFunction.status === "skipped" && (
                  <Alert variant="warning" title="Function skipped">
                    <p>
                      This function was skipped during CAG construction and was
                      not scored.
                    </p>
                    {selectedFunction.diagnostics.length > 0 ? (
                      <DiagnosticList
                        diagnostics={selectedFunction.diagnostics}
                      />
                    ) : (
                      <p>No diagnostic reason was recorded.</p>
                    )}
                  </Alert>
                )}
                {selectedFunction.status === "failed" && (
                  <Alert variant="error" title="Function failed">
                    <p>
                      Analysis failed for this function, so a scored graph may
                      not be available.
                    </p>
                    {selectedFunction.diagnostics.length > 0 ? (
                      <DiagnosticList
                        diagnostics={selectedFunction.diagnostics}
                      />
                    ) : (
                      <p>No diagnostic reason was recorded.</p>
                    )}
                  </Alert>
                )}
                {selectedFunction.status === "scored" &&
                  selectedFunction.diagnostics.length > 0 && (
                    <Alert variant="warning" title="Function diagnostics">
                      <DiagnosticList
                        diagnostics={selectedFunction.diagnostics}
                      />
                    </Alert>
                  )}
              </div>
            )}

          {graph && graph.warnings.length > 0 && (
            <Alert variant="warning" title="Graph warnings">
              <ul className={styles["cg-graph-diagnostics"]}>
                {graph.warnings.map((warning, index) => (
                  <li key={`${warning.code}-${index}`}>
                    <strong>{warning.code}</strong>: {warning.message}
                  </li>
                ))}
              </ul>
            </Alert>
          )}

          {(!selectedId || graphQuery.isLoading) && (
            <div className={styles["cg-graph-panel"]}>
              <Spinner label={"Loading graph\u2026"} />
            </div>
          )}

          {selectedId &&
            graphQuery.isError &&
            (isNotFoundError(graphQuery.error) ? (
              <GraphNotFound
                title="Graph not found"
                description={`We could not find graph data for function ${selectedId} in scan ${scanId}. The function may not exist, or you may not have access to it.`}
              />
            ) : (
              <ErrorState
                title="Could not load graph"
                error={graphQuery.error}
                onRetry={() => {
                  void graphQuery.refetch();
                }}
              />
            ))}

          {graphQuery.isSuccess && graphQuery.data.graph === null && (
            <EmptyState
              headingLevel={2}
              title="No graph available for this function"
              description={
                selectedFunction &&
                (selectedFunction.status === "skipped" ||
                  selectedFunction.status === "failed")
                  ? "This function was skipped or failed during CAG construction, so no graph was produced. See the diagnostics above for the reason."
                  : "The server returned no CAG graph for this function."
              }
            />
          )}

          {graph && (
            <>
              <div className={styles["cg-graph-banner"]}>
                <div
                  className={styles["cg-graph-stats"]}
                  role="group"
                  aria-label="Graph statistics"
                >
                  <div className={styles["cg-graph-stat"]}>
                    <span className={styles["cg-graph-stat__label"]}>
                      Nodes (stats)
                    </span>
                    <span className={styles["cg-graph-stat__value"]}>
                      {graph.stats.node_count}
                    </span>
                  </div>
                  <div className={styles["cg-graph-stat"]}>
                    <span className={styles["cg-graph-stat__label"]}>
                      Total edges (stats)
                    </span>
                    <span className={styles["cg-graph-stat__value"]}>
                      {graph.stats.total_edges}
                    </span>
                  </div>
                  <div className={styles["cg-graph-stat"]}>
                    <span className={styles["cg-graph-stat__label"]}>
                      Rendered nodes
                    </span>
                    <span className={styles["cg-graph-stat__value"]}>
                      {graph.nodes.length}
                    </span>
                  </div>
                  <div className={styles["cg-graph-stat"]}>
                    <span className={styles["cg-graph-stat__label"]}>
                      Rendered edges
                    </span>
                    <span className={styles["cg-graph-stat__value"]}>
                      {visibleEdgeCount}
                    </span>
                  </div>
                </div>

                <ul
                  className={styles["cg-graph-edge-counts"]}
                  aria-label="Edge counts by type"
                >
                  {EDGE_TYPES.map((type) => {
                    const count =
                      graph.stats.edge_counts[type] ?? computedCounts[type];
                    return (
                      <li
                        key={type}
                        className={styles["cg-graph-edge-count-chip"]}
                      >
                        <span
                          className={cx(
                            styles["cg-graph-edge-count-swatch"],
                            DASHED_EDGE_TYPES.has(type) &&
                              styles["cg-graph-edge-count-swatch--dashed"],
                          )}
                          style={{ borderTopColor: edgeTypeColor(type) }}
                          aria-hidden="true"
                        />
                        <span>
                          {EDGE_TYPE_LABELS[type]}: {count}
                        </span>
                      </li>
                    );
                  })}
                </ul>

                {isLite && (
                  <p className={styles["cg-graph-controls__hint"]}>
                    Lite mode: data-flow (data) edges are omitted and attention
                    scoring is not available.
                  </p>
                )}
              </div>

              <GraphControls
                graph={graph}
                visibility={effectiveVisibility}
                onToggleEdgeType={handleToggleEdgeType}
                isLite={Boolean(isLite)}
                attentionAvailable={attentionAvailable}
                attentionFocus={effectiveAttentionFocus}
                attentionHint={attentionHint}
                onToggleAttentionFocus={() => {
                  if (attentionAvailable) {
                    setAttentionFocus((prev) => !prev);
                  }
                }}
              />

              <div className={styles["cg-graph-layout"]}>
                <div className={styles["cg-graph-main"]}>
                  {view === "graph" ? (
                    <CytoscapeGraph
                      graph={graph}
                      visibility={effectiveVisibility}
                      attentionFocus={effectiveAttentionFocus}
                      topNodes={topNodes}
                      selection={selection}
                      focusRequest={focusRequest}
                      onSelect={setSelection}
                    />
                  ) : (
                    <GraphTableView
                      graph={graph}
                      visibility={effectiveVisibility}
                      attentionFocus={effectiveAttentionFocus}
                      topNodes={topNodes}
                      selection={selection}
                      onSelect={setSelection}
                    />
                  )}
                </div>

                <aside
                  className={styles["cg-graph-sidebar"]}
                  aria-label="Graph details"
                >
                  <GraphInspector graph={graph} selection={selection} />
                  {attentionAvailable && topNodes.length > 0 && (
                    <GraphTopNodes
                      graph={graph}
                      topNodes={topNodes}
                      selectedNodeId={
                        selection?.kind === "node" ? selection.id : null
                      }
                      onSelectNode={handleSelectTopNode}
                    />
                  )}
                  <GraphLegend />
                </aside>
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}

/** Exported for tests that verify formatted edge counts. */
export { formatAttention, formatLineRange };
