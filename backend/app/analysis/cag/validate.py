"""Validation and structural invariants for finished CAG graphs.

The builder calls :func:`validate_graph` before returning a graph; tests reuse
it together with their own independent invariant checker.
"""

from __future__ import annotations

from typing import Any

from app.schemas.results import CagGraph

from .constants import (
    CAG_BUILDER_VERSION,
    CAG_SCHEMA_VERSION,
    EDGE_TYPES,
    MAX_EDGES,
    MAX_NODES,
    MAX_TOKENS,
)
from .errors import ConstructionFailed

_TOP_KEYS = {
    "schema_version",
    "mode",
    "builder_version",
    "nodes",
    "edges",
    "stats",
    "warnings",
}
_NODE_KEYS = {
    "id",
    "kind",
    "text",
    "tokens",
    "start_line",
    "end_line",
    "start_col",
    "end_col",
    "is_synthetic",
}
_EDGE_KEYS = {"source", "target", "type", "label"}
_STATS_KEYS = {"node_count", "total_edges", "edge_counts"}
_WARNING_KEYS = {"code", "message"}

_AST_LABELS = {"condition", "body", "case", "then", "else", "init", "update"}
_CFG_LABELS = {"true", "false", "epsilon"}
_LOOP_KINDS = {"loop"}


def _fail(message: str) -> None:
    raise ConstructionFailed(f"graph invariant violated: {message}")


def _check_plain(value: Any, path: str) -> None:
    if value is None or isinstance(value, (str, int, float, bool)):
        if isinstance(value, bool):
            return
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _check_plain(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                _fail(f"non-string key at {path}")
            _check_plain(item, f"{path}.{key}")
        return
    _fail(f"non-primitive value at {path}")


def _check_tree(
    edges: list[tuple[str, str]],
    *,
    root: str,
    n_nodes: int,
    name: str,
) -> None:
    if len(edges) != n_nodes - 1:
        _fail(f"{name} tree has {len(edges)} edges, expected {n_nodes - 1}")
    children: dict[str, list[str]] = {}
    parent_counts: dict[str, int] = {}
    for src, dst in edges:
        if dst == root:
            _fail(f"{name} tree has an edge into root")
        parent_counts[dst] = parent_counts.get(dst, 0) + 1
        children.setdefault(src, []).append(dst)
    for dst, count in parent_counts.items():
        if count != 1:
            _fail(f"{name} tree node has {count} parents")
    seen: set[str] = {root}
    stack = [root]
    while stack:
        cur = stack.pop()
        for child in children.get(cur, []):
            if child in seen:
                _fail(f"{name} tree contains a cycle or shared node")
            seen.add(child)
            stack.append(child)
    if len(seen) != n_nodes:
        _fail(f"{name} tree does not span all {n_nodes} nodes")


def validate_graph(graph: Any) -> CagGraph:
    """Validate ``graph`` against the frozen schema and CAG invariants.

    Raises :class:`ConstructionFailed` with a safe (source-free) message on
    any failure. Returns the validated frozen ``CagGraph`` model.
    """
    if not isinstance(graph, dict):
        _fail("graph is not a dict")
    _check_plain(graph, "graph")
    if set(graph.keys()) != _TOP_KEYS:
        _fail("unexpected top-level keys")
    if graph.get("schema_version") != CAG_SCHEMA_VERSION:
        _fail("unexpected schema_version")
    if graph.get("builder_version") != CAG_BUILDER_VERSION:
        _fail("unexpected builder_version")
    mode = graph.get("mode")
    if mode not in ("full", "lite"):
        _fail("unexpected mode")

    nodes = graph.get("nodes")
    edges = graph.get("edges")
    stats = graph.get("stats")
    warnings = graph.get("warnings")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        _fail("nodes/edges must be lists")
    if not isinstance(stats, dict) or not isinstance(warnings, list):
        _fail("stats/warnings malformed")
    if not isinstance(stats.get("edge_counts"), dict):
        _fail("stats.edge_counts malformed")

    if len(nodes) > MAX_NODES:
        _fail(f"node count exceeds limit {MAX_NODES}")
    if len(edges) > MAX_EDGES:
        _fail(f"edge count exceeds limit {MAX_EDGES}")

    node_ids: list[str] = []
    kinds: dict[str, str] = {}
    synthetic_count = 0
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            _fail("node is not a dict")
        if set(node.keys()) != _NODE_KEYS:
            if "attention" in node:
                _fail("node contains forbidden 'attention' key")
            _fail("node has unexpected keys")
        expected_id = f"n{index}"
        if node.get("id") != expected_id:
            _fail("node ids are not sequential n0..nN")
        node_ids.append(expected_id)
        text = node.get("text")
        tokens = node.get("tokens")
        if not isinstance(text, str) or not text.strip():
            _fail("node text must be a non-empty string")
        if not isinstance(tokens, list) or not all(
            isinstance(t, str) for t in tokens
        ):
            _fail("node tokens must be a list of strings")
        if len(tokens) > MAX_TOKENS:
            _fail("node has too many tokens")
        if not isinstance(node.get("is_synthetic"), bool):
            _fail("is_synthetic must be a bool")
        kind = node.get("kind")
        kinds[expected_id] = kind
        if node["is_synthetic"]:
            synthetic_count += 1
            if kind not in ("entry", "exit"):
                _fail("synthetic node must be entry/exit")
        for line_key in ("start_line", "end_line"):
            line_val = node.get(line_key)
            if not isinstance(line_val, int) or isinstance(line_val, bool):
                _fail(f"{line_key} must be an integer")
            if line_val < 1:
                _fail(f"{line_key} must be 1-based")
        if node["start_line"] > node["end_line"]:
            _fail("start_line after end_line")
        for col_key in ("start_col", "end_col"):
            col_val = node.get(col_key)
            if col_val is not None and (
                not isinstance(col_val, int) or isinstance(col_val, bool) or col_val < 1
            ):
                _fail(f"{col_key} must be None or a 1-based integer")

    if not node_ids:
        _fail("graph has no nodes")
    if kinds.get("n0") != "entry" or not nodes[0]["is_synthetic"]:
        _fail("n0 must be synthetic ENTRY")
    if kinds.get(node_ids[-1]) != "exit" or not nodes[-1]["is_synthetic"]:
        _fail("last node must be synthetic EXIT")
    if synthetic_count != 2:
        _fail("only ENTRY and EXIT may be synthetic")
    if nodes[0]["start_line"] != nodes[-1]["start_line"] and nodes[0][
        "start_line"
    ] > nodes[-1]["start_line"]:
        _fail("ENTRY line after EXIT line")

    node_id_set = set(node_ids)
    seen_edges: set[tuple[Any, Any, Any, Any]] = set()
    counts = {etype: 0 for etype in EDGE_TYPES}
    dom_edges: list[tuple[str, str]] = []
    postdom_edges: list[tuple[str, str]] = []

    for edge in edges:
        if not isinstance(edge, dict):
            _fail("edge is not a dict")
        if set(edge.keys()) != _EDGE_KEYS:
            _fail("edge has unexpected keys")
        src = edge.get("source")
        dst = edge.get("target")
        etype = edge.get("type")
        label = edge.get("label")
        if src not in node_id_set or dst not in node_id_set:
            _fail("edge references missing node")
        if etype not in counts:
            _fail("unknown edge type")
        if label is not None and not isinstance(label, str):
            _fail("edge label must be a string or null")
        key = (src, dst, etype, label)
        if key in seen_edges:
            _fail("duplicate edge")
        seen_edges.add(key)
        if src == dst:
            allowed_self = (
                etype == "cfg"
                and label == "true"
                and kinds.get(src) in _LOOP_KINDS
            )
            if not allowed_self:
                _fail("self-loop is not allowed")
        if etype == "ast":
            if label not in _AST_LABELS:
                _fail("invalid ast label")
        elif etype == "cfg":
            if label not in _CFG_LABELS:
                _fail("invalid cfg label")
        elif etype == "data":
            if not label:
                _fail("data edge needs a variable label")
            if src == dst:
                _fail("self data edge is not allowed")
        else:
            if label is not None:
                _fail(f"{etype} edge label must be null")
        if etype == "dom":
            dom_edges.append((src, dst))
        elif etype == "postdom":
            postdom_edges.append((src, dst))
        counts[etype] += 1

    if mode == "lite" and counts["data"] != 0:
        _fail("lite mode must not contain data edges")
    if stats.get("node_count") != len(nodes):
        _fail("stats.node_count mismatch")
    if stats.get("total_edges") != len(edges):
        _fail("stats.total_edges mismatch")
    edge_counts = stats.get("edge_counts")
    if set(edge_counts.keys()) != set(EDGE_TYPES):
        _fail("stats.edge_counts must have all six edge types")
    for etype in EDGE_TYPES:
        if edge_counts.get(etype) != counts[etype]:
            _fail(f"stats.edge_counts[{etype}] mismatch")

    _check_tree(dom_edges, root="n0", n_nodes=len(nodes), name="dom")
    _check_tree(
        postdom_edges, root=node_ids[-1], n_nodes=len(nodes), name="postdom"
    )

    for warning in warnings:
        if not isinstance(warning, dict) or set(warning.keys()) != _WARNING_KEYS:
            _fail("warning malformed")
        if not isinstance(warning["code"], str) or not isinstance(
            warning["message"], str
        ):
            _fail("warning fields must be strings")

    try:
        return CagGraph.model_validate(graph)
    except Exception as exc:  # pragma: no cover - defensive
        raise ConstructionFailed(f"CagGraph schema validation failed: {exc}") from exc
