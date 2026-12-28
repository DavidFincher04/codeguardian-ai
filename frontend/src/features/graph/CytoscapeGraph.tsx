import cytoscape from "cytoscape";
import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui";
import type { CagGraph, NodeKind } from "@/lib/api";
import { edgeTypeColor, nodeKindColor } from "@/lib/colors";

import {
  DASHED_EDGE_TYPES,
  EDGE_TYPES,
  formatLineRange,
  nodeSizeForAttention,
  truncateNodeText,
} from "./constants";
import {
  graphHasAttention,
  listEdges,
  type AttentionEntry,
  type EdgeTypeVisibility,
  type GraphSelection,
} from "./graphModel";
import styles from "./graph.module.css";

type CyCore = cytoscape.Core;
type LayoutMode = "hierarchy" | "force";

export interface GraphFocusRequest {
  nodeId: string;
  nonce: number;
}

export interface CytoscapeGraphProps {
  graph: CagGraph;
  visibility: EdgeTypeVisibility;
  attentionFocus: boolean;
  topNodes: readonly AttentionEntry[];
  selection: GraphSelection | null;
  focusRequest?: GraphFocusRequest | null;
  onSelect: (selection: GraphSelection | null) => void;
}

/** Canvas shapes per node kind; kept in sync with the legend swatches. */
const NODE_SHAPES = {
  entry: "ellipse",
  exit: "octagon",
  declaration: "barrel",
  assignment: "round-rectangle",
  call: "hexagon",
  if: "diamond",
  loop: "round-octagon",
  switch: "round-hexagon",
  return: "tag",
  jump: "round-tag",
  "block-other": "rectangle",
  "expression-other": "round-diamond",
} as const satisfies Record<NodeKind, string>;

/**
 * Stylesheet is static and data-driven; visibility filters, attention focus
 * and selection are applied to the live instance as classes/style overrides.
 */
const GRAPH_STYLESHEET: cytoscape.StylesheetJson = [
  {
    selector: "node",
    style: {
      "background-color": "data(color)",
      "background-opacity": 1,
      "border-color": "#ffffff",
      "border-width": 2,
      width: "data(size)",
      height: "data(size)",
      label: "data(label)",
      "font-size": 9,
      "font-weight": 600,
      color: "#0f172a",
      "text-valign": "bottom",
      "text-halign": "center",
      "text-margin-y": 4,
      "text-wrap": "wrap",
      "text-max-width": "96px",
      "text-background-color": "#ffffff",
      "text-background-opacity": 0.8,
      "text-background-padding": "2px",
      "overlay-opacity": 0,
    },
  },
  ...(Object.keys(NODE_SHAPES) as NodeKind[]).map((kind) => ({
    selector: `node[kind="${kind}"]`,
    style: { shape: NODE_SHAPES[kind] },
  })),
  {
    selector: 'node[kind="entry"]',
    style: {
      "border-color": "#0f766e",
      "border-width": 4,
      "border-style": "double",
      "font-weight": 700,
    },
  },
  {
    selector: 'node[kind="exit"]',
    style: {
      "border-color": "#475569",
      "border-width": 3,
      "border-style": "dashed",
      "font-weight": 700,
    },
  },
  {
    selector: "edge",
    style: {
      "curve-style": "bezier",
      "line-color": "data(color)",
      "target-arrow-color": "data(color)",
      "target-arrow-shape": "triangle",
      "arrow-scale": 0.9,
      width: 1.5,
      label: "data(edgeLabel)",
      "font-size": 8,
      color: "#334155",
      "text-rotation": "autorotate",
      "text-wrap": "wrap",
      "text-max-width": "80px",
      "text-background-color": "#ffffff",
      "text-background-opacity": 0.85,
      "text-background-padding": "1px",
      "overlay-opacity": 0,
    },
  },
  {
    selector: "edge.cg-edge-dashed",
    style: { "line-style": "dashed" },
  },
  {
    selector: "node.cg-attention-top",
    style: {
      "border-color": "#0f172a",
      "border-width": 3,
      "text-background-opacity": 0.95,
    },
  },
  {
    selector: "node.cg-attention-dim",
    style: { opacity: 0.18 },
  },
  {
    selector: "edge.cg-attention-top",
    style: { width: 2.5 },
  },
  {
    selector: "edge.cg-attention-dim",
    style: { opacity: 0.12 },
  },
  {
    selector: "node.cg-selected",
    style: {
      "border-color": "#0f172a",
      "border-width": 4,
      "overlay-color": "#0f172a",
      "overlay-opacity": 0.08,
    },
  },
  {
    selector: "edge.cg-selected-edge",
    style: {
      width: 3,
      "overlay-color": "#0f172a",
      "overlay-opacity": 0.15,
    },
  },
];

function entryNodeId(graph: CagGraph): string | null {
  const entry = graph.nodes.find(
    (node) => node.kind === "entry" || node.id === "ENTRY",
  );
  return entry?.id ?? null;
}

/** Deterministic seeded position used before the force layout runs. */
function seededPosition(
  seed: string,
  index: number,
  total: number,
): { x: number; y: number } {
  let hash = 2166136261;
  for (let i = 0; i < seed.length; i += 1) {
    hash ^= seed.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const noise = ((hash >>> 0) % 1000) / 1000;
  const angle = (index / Math.max(1, total)) * Math.PI * 2 + noise * 0.5;
  const radius = 60 + ((hash >>> 8) % 120);
  return { x: Math.cos(angle) * radius, y: Math.sin(angle) * radius };
}

function applyLayout(cy: CyCore, graph: CagGraph, mode: LayoutMode): void {
  if (graph.nodes.length === 0) {
    return;
  }
  if (mode === "force") {
    const total = graph.nodes.length;
    graph.nodes.forEach((node, index) => {
      const ele = cy.$id(node.id);
      if (ele.length > 0 && typeof ele.position === "function") {
        ele.position(seededPosition(node.id, index, total));
      }
    });
    cy.layout({
      name: "cose",
      animate: false,
      randomize: false,
      fit: true,
      padding: 30,
      nodeRepulsion: 6500,
      idealEdgeLength: 110,
      numIter: 500,
    }).run();
    return;
  }
  const rootId = entryNodeId(graph);
  cy.layout({
    name: "breadthfirst",
    directed: true,
    ...(rootId ? { roots: [rootId] } : {}),
    animate: false,
    fit: true,
    padding: 30,
    spacingFactor: 1.15,
  }).run();
}

function edgeCanvasLabel(type: string, label: string | null | undefined): string {
  if (!label) {
    return "";
  }
  if (type === "cfg" || type === "data") {
    return truncateNodeText(label, 18);
  }
  return "";
}

/**
 * Cytoscape.js canvas for one CAG graph. The instance is created once per
 * mounted graph; filters, focus and selection update styles/classes on the
 * live instance without rebuilding it.
 */
export function CytoscapeGraph({
  graph,
  visibility,
  attentionFocus,
  topNodes,
  selection,
  focusRequest = null,
  onSelect,
}: CytoscapeGraphProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<CyCore | null>(null);
  const onSelectRef = useRef(onSelect);
  const [layoutMode, setLayoutMode] = useState<LayoutMode>("hierarchy");
  const layoutModeRef = useRef<LayoutMode>(layoutMode);
  layoutModeRef.current = layoutMode;
  onSelectRef.current = onSelect;

  const hasNodes = graph.nodes.length > 0;
  const hasAttention = useMemo(() => graphHasAttention(graph), [graph]);
  const topNodeIds = useMemo(
    () => new Set(topNodes.map((entry) => entry.nodeId)),
    [topNodes],
  );

  const elements = useMemo(() => {
    const nodeElements = graph.nodes.map((node) => {
      const lineRange = formatLineRange(node.start_line, node.end_line);
      const shortText = truncateNodeText(node.text, 24);
      const label =
        lineRange === "no line info" ? shortText : `${shortText}\n${lineRange}`;
      return {
        group: "nodes" as const,
        data: {
          id: node.id,
          kind: node.kind,
          text: node.text,
          label,
          color: nodeKindColor(node.kind),
          size: nodeSizeForAttention(node.attention, hasAttention),
        },
      };
    });
    const edgeElements = listEdges(graph).map((edge) => ({
      group: "edges" as const,
      data: {
        id: edge.key,
        source: edge.source,
        target: edge.target,
        type: edge.type,
        label: edge.label ?? "",
        edgeLabel: edgeCanvasLabel(edge.type, edge.label),
        color: edgeTypeColor(edge.type),
      },
      classes: DASHED_EDGE_TYPES.has(edge.type) ? "cg-edge-dashed" : undefined,
    }));
    return [...nodeElements, ...edgeElements];
  }, [graph, hasAttention]);

  // Create/destroy the Cytoscape instance once per mounted graph.
  useEffect(() => {
    const container = containerRef.current;
    if (!container || graph.nodes.length === 0) {
      return;
    }
    const cy = cytoscape({
      container,
      elements,
      style: GRAPH_STYLESHEET,
      layout: { name: "preset" },
      minZoom: 0.15,
      maxZoom: 3,
      wheelSensitivity: 0.2,
      boxSelectionEnabled: false,
    });
    cyRef.current = cy;
    applyLayout(cy, graph, layoutModeRef.current);

    cy.on("tap", "node", (event) => {
      onSelectRef.current({ kind: "node", id: event.target.id() });
    });
    cy.on("tap", "edge", (event) => {
      onSelectRef.current({ kind: "edge", key: event.target.id() });
    });
    cy.on("tap", (event) => {
      if ((event.target as unknown) === cy) {
        onSelectRef.current(null);
      }
    });

    let destroyed = false;
    const handleResize = () => {
      if (!destroyed) {
        cy.resize();
      }
    };
    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(handleResize);
      observer.observe(container);
    }
    if (typeof window !== "undefined") {
      window.addEventListener("resize", handleResize);
    }

    return () => {
      destroyed = true;
      observer?.disconnect();
      if (typeof window !== "undefined") {
        window.removeEventListener("resize", handleResize);
      }
      cyRef.current = null;
      cy.destroy();
    };
  }, [graph, elements]);

  // Re-run the chosen layout when the user switches Hierarchy / Force.
  const mountedLayoutRef = useRef(false);
  useEffect(() => {
    if (!mountedLayoutRef.current) {
      mountedLayoutRef.current = true;
      return;
    }
    const cy = cyRef.current;
    if (cy) {
      applyLayout(cy, graph, layoutMode);
    }
    // Only react to a layout-mode change; graph changes re-initialise above.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layoutMode]);

  // Edge-type filters: toggle Cytoscape's display style on matching edges.
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) {
      return;
    }
    cy.batch(() => {
      for (const type of EDGE_TYPES) {
        cy.edges(`[type="${type}"]`).style(
          "display",
          visibility[type] ? "element" : "none",
        );
      }
    });
  }, [visibility, graph]);

  // Attention focus: dim non-top nodes/edges, highlight the top-N nodes.
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) {
      return;
    }
    cy.batch(() => {
      cy.elements().removeClass("cg-attention-top cg-attention-dim");
      if (!attentionFocus) {
        return;
      }
      cy.nodes().forEach((node) => {
        if (topNodeIds.has(node.id())) {
          node.addClass("cg-attention-top");
        } else {
          node.addClass("cg-attention-dim");
        }
      });
      cy.edges().forEach((edge) => {
        const source = String(edge.data("source") ?? "");
        const target = String(edge.data("target") ?? "");
        if (topNodeIds.has(source) && topNodeIds.has(target)) {
          edge.addClass("cg-attention-top");
        } else {
          edge.addClass("cg-attention-dim");
        }
      });
    });
  }, [attentionFocus, topNodeIds, graph]);

  // Selected node/edge highlight.
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) {
      return;
    }
    cy.nodes().removeClass("cg-selected");
    cy.edges().removeClass("cg-selected-edge");
    if (!selection) {
      return;
    }
    if (selection.kind === "node") {
      cy.$id(selection.id).addClass("cg-selected");
    } else {
      cy.$id(selection.key).addClass("cg-selected-edge");
    }
  }, [selection, graph]);

  // Center the selected node when it is chosen from the side list/table.
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || !focusRequest) {
      return;
    }
    const ele = cy.$id(focusRequest.nodeId);
    if (!ele || ele.length === 0) {
      return;
    }
    cy.center(ele);
    const currentZoom = cy.zoom();
    cy.zoom(Math.max(currentZoom, 1.1));
  }, [focusRequest, graph]);

  function handleFit() {
    cyRef.current?.fit(undefined, 28);
  }

  function handleZoomIn() {
    const cy = cyRef.current;
    if (!cy) {
      return;
    }
    cy.zoom(Math.min(cy.zoom() * 1.2, 3));
  }

  function handleZoomOut() {
    const cy = cyRef.current;
    if (!cy) {
      return;
    }
    cy.zoom(Math.max(cy.zoom() / 1.2, 0.15));
  }

  function handleReset() {
    const cy = cyRef.current;
    if (!cy) {
      return;
    }
    applyLayout(cy, graph, layoutModeRef.current);
    cy.fit(undefined, 28);
  }

  if (!hasNodes) {
    return (
      <div className={styles["cg-graph-canvas"]}>
        <div className={styles["cg-graph-empty-canvas"]} role="status">
          This graph has no nodes to display.
        </div>
      </div>
    );
  }

  const visibleEdgeCount = listEdges(graph).filter(
    (edge) => visibility[edge.type],
  ).length;
  const focusLabel =
    attentionFocus && topNodes.length > 0
      ? ` Attention focus is on; ${topNodes.length} top nodes are highlighted.`
      : "";
  const summary = `Graph canvas: ${graph.nodes.length} nodes and ${visibleEdgeCount} visible edges.${focusLabel} Use Fit, Zoom in, Zoom out and Reset above, or switch to Table view for a keyboard-accessible listing.`;

  return (
    <div className={styles["cg-graph-main"]}>
      <div
        className={styles["cg-graph-toolbar-row"]}
        role="group"
        aria-label="Graph view controls"
      >
        <Button variant="secondary" size="sm" onClick={handleFit}>
          Fit
        </Button>
        <span className={styles["cg-graph-zoom"]}>
          <Button variant="secondary" size="sm" onClick={handleZoomIn}>
            Zoom in
          </Button>
          <Button variant="secondary" size="sm" onClick={handleZoomOut}>
            Zoom out
          </Button>
        </span>
        <Button variant="secondary" size="sm" onClick={handleReset}>
          Reset
        </Button>
        <label className={styles["cg-graph-layout-select"]}>
          Layout
          <select
            value={layoutMode}
            onChange={(event) =>
              setLayoutMode(event.target.value as LayoutMode)
            }
          >
            <option value="hierarchy">Hierarchy</option>
            <option value="force">Force</option>
          </select>
        </label>
      </div>
      <div
        className={styles["cg-graph-canvas"]}
        role="group"
        aria-label={summary}
      >
        <p className={styles["cg-graph-canvas__summary"]}>{summary}</p>
        <div
          ref={containerRef}
          className={styles["cg-graph-cy"]}
          data-testid="cytoscape-canvas"
          aria-hidden="true"
        />
      </div>
    </div>
  );
}
