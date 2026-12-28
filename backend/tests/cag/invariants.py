"""Reusable CAG invariant checker and graph query helpers for W5 tests.

This module is intentionally independent of the production validator in
``app.analysis.cag.validate`` so tests can catch mistakes in either side.
"""

from __future__ import annotations

from typing import Any

from app.schemas.common import EdgeType, NodeKind
from app.schemas.results import CagGraph

EDGE_TYPES = ("ast", "cfg", "control", "data", "dom", "postdom")
AST_LABELS = {"condition", "body", "case", "then", "else", "init", "update"}
CFG_LABELS = {"true", "false", "epsilon"}
NODE_KINDS = {kind.value for kind in NodeKind}


def _fail(message: str) -> None:
    raise AssertionError(f"CAG invariant failed: {message}")


def _assert_plain(value: Any, path: str = "graph") -> None:
    if value is None or type(value) in (str, int, float, bool):
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _assert_plain(item, f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                _fail(f"dict key at {path} is not a plain str")
            _assert_plain(item, f"{path}.{key}")
        return
    _fail(f"value at {path} is not a plain JSON primitive: {type(value)!r}")


def _tree_ok(edges: list[tuple[str, str]], *, root: str, node_ids: set[str], name: str) -> None:
    if len(edges) != len(node_ids) - 1:
        _fail(f"{name} has {len(edges)} edges, expected {len(node_ids) - 1}")
    parents: dict[str, str] = {}
    children: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for src, dst in edges:
        if src not in node_ids or dst not in node_ids:
            _fail(f"{name} edge references missing node")
        if dst == root:
            _fail(f"{name} edge enters root")
        if dst in parents:
            _fail(f"{name} node {dst} has multiple parents")
        parents[dst] = src
        children[src].append(dst)
    seen: set[str] = set()
    stack = [root]
    while stack:
        cur = stack.pop()
        if cur in seen:
            _fail(f"{name} not a tree (cycle or repeated visit)")
        seen.add(cur)
        stack.extend(children.get(cur, []))
    if seen != node_ids:
        _fail(f"{name} does not span all nodes")


def assert_graph_invariants(graph: dict[str, Any]) -> CagGraph:
    """Assert every structural CAG invariant and return the frozen model."""
    _assert_plain(graph)
    if not isinstance(graph, dict):
        _fail("graph not a dict")
    expected_top = {
        "schema_version",
        "mode",
        "builder_version",
        "nodes",
        "edges",
        "stats",
        "warnings",
    }
    if set(graph) != expected_top:
        _fail(f"top-level keys mismatch: {sorted(graph)}")
    if graph["schema_version"] != "cag-json-1":
        _fail("schema_version mismatch")
    if graph["builder_version"] != "1.0.0":
        _fail("builder_version mismatch")
    if graph["mode"] not in ("full", "lite"):
        _fail("invalid mode")

    model = CagGraph.model_validate(graph)

    nodes = graph["nodes"]
    edges = graph["edges"]
    if not nodes:
        _fail("graph has no nodes")
    if len(nodes) > 300:
        _fail("more than 300 nodes")
    if len(edges) > 4000:
        _fail("more than 4000 edges")

    node_ids = [node["id"] for node in nodes]
    expected_ids = [f"n{i}" for i in range(len(nodes))]
    if node_ids != expected_ids:
        _fail("node ids are not n0..nN in order")
    node_id_set = set(node_ids)
    kinds: dict[str, str] = {}

    for node in nodes:
        if set(node) != {
            "id",
            "kind",
            "text",
            "tokens",
            "start_line",
            "end_line",
            "start_col",
            "end_col",
            "is_synthetic",
        }:
            _fail(f"node keys mismatch: {sorted(node)}")
        if "attention" in node:
            _fail("attention key present on node")
        if node["kind"] not in NODE_KINDS:
            _fail(f"unknown node kind {node['kind']!r}")
        kinds[node["id"]] = node["kind"]
        if not isinstance(node["text"], str) or not node["text"]:
            _fail("node text must be non-empty")
        if node["text"] != node["text"].strip():
            _fail("node text is not trimmed")
        tokens = node["tokens"]
        if not isinstance(tokens, list) or len(tokens) > 10:
            _fail("node tokens must be a list of at most 10 entries")
        if not all(isinstance(t, str) and t for t in tokens):
            _fail("tokens must be non-empty strings")
        for token in tokens:
            if token in ("<STR>", "<NUM>"):
                continue
            if not (token[0].isalpha() or token[0] == "_"):
                _fail(f"token {token!r} is not an identifier/keyword/literal")
        if not isinstance(node["is_synthetic"], bool):
            _fail("is_synthetic not bool")
        if node["is_synthetic"]:
            if node["kind"] not in ("entry", "exit"):
                _fail("synthetic node is not entry/exit")
            if node["start_col"] is not None or node["end_col"] is not None:
                _fail("synthetic node should not have columns")
        else:
            if node["start_col"] is None or node["end_col"] is None:
                _fail("non-synthetic node needs columns")
            if node["start_col"] < 1 or node["end_col"] < 1:
                _fail("columns must be 1-based")
        for key in ("start_line", "end_line"):
            if not isinstance(node[key], int) or node[key] < 1:
                _fail(f"{key} must be a positive 1-based int")
        if node["start_line"] > node["end_line"]:
            _fail("start_line after end_line")

    if kinds[node_ids[0]] != "entry" or not nodes[0]["is_synthetic"]:
        _fail("first node is not synthetic entry")
    if kinds[node_ids[-1]] != "exit" or not nodes[-1]["is_synthetic"]:
        _fail("last node is not synthetic exit")
    if sum(1 for node in nodes if node["is_synthetic"]) != 2:
        _fail("exactly ENTRY and EXIT may be synthetic")

    ast_edges: list[tuple[str, str, str | None]] = []
    cfg_edges: list[tuple[str, str, str | None]] = []
    control_edges: list[tuple[str, str]] = []
    data_edges: list[tuple[str, str, str | None]] = []
    dom_edges: list[tuple[str, str]] = []
    postdom_edges: list[tuple[str, str]] = []
    seen: set[tuple[Any, Any, Any, Any]] = set()
    counts = {etype: 0 for etype in EDGE_TYPES}

    for edge in edges:
        if set(edge) != {"source", "target", "type", "label"}:
            _fail(f"edge keys mismatch: {sorted(edge)}")
        src = edge["source"]
        dst = edge["target"]
        etype = edge["type"]
        label = edge["label"]
        if src not in node_id_set or dst not in node_id_set:
            _fail("dangling edge")
        if etype not in counts:
            _fail(f"unknown edge type {etype!r}")
        if label is not None and not isinstance(label, str):
            _fail("edge label must be str or None")
        key = (src, dst, etype, label)
        if key in seen:
            _fail(f"duplicate edge {key}")
        seen.add(key)
        if src == dst:
            if not (etype == "cfg" and label == "true" and kinds[src] == "loop"):
                _fail(f"unexpected self-loop {key}")
        if etype == "ast":
            if label not in AST_LABELS:
                _fail(f"invalid ast label {label!r}")
            ast_edges.append((src, dst, label))
        elif etype == "cfg":
            if label not in CFG_LABELS:
                _fail(f"invalid cfg label {label!r}")
            cfg_edges.append((src, dst, label))
        elif etype == "control":
            if label is not None:
                _fail("control label must be null")
            control_edges.append((src, dst))
        elif etype == "data":
            if not isinstance(label, str) or not label:
                _fail("data label must be variable name")
            if src == dst:
                _fail("self data edge")
            data_edges.append((src, dst, label))
        elif etype == "dom":
            if label is not None:
                _fail("dom label must be null")
            dom_edges.append((src, dst))
        elif etype == "postdom":
            if label is not None:
                _fail("postdom label must be null")
            postdom_edges.append((src, dst))
        counts[etype] += 1

    # AST graph must be acyclic.
    ast_children: dict[str, list[str]] = {}
    for src, dst, _label in ast_edges:
        ast_children.setdefault(src, []).append(dst)
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(nid: str) -> None:
        if nid in done:
            return
        if nid in visiting:
            _fail("ast edges contain a cycle")
        visiting.add(nid)
        for child in ast_children.get(nid, []):
            visit(child)
        visiting.remove(nid)
        done.add(nid)

    for nid in node_ids:
        visit(nid)

    # CFG reachability: all nodes reachable from ENTRY and can reach EXIT.
    successors: dict[str, list[str]] = {nid: [] for nid in node_ids}
    predecessors: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for src, dst, _label in cfg_edges:
        successors[src].append(dst)
        predecessors[dst].append(src)
    reachable: set[str] = set()
    stack = ["n0"]
    while stack:
        cur = stack.pop()
        if cur in reachable:
            continue
        reachable.add(cur)
        stack.extend(successors[cur])
    if reachable != node_id_set:
        _fail(f"unreachable nodes: {sorted(node_id_set - reachable)}")
    can_exit: set[str] = set()
    exit_id = node_ids[-1]
    stack = [exit_id]
    while stack:
        cur = stack.pop()
        if cur in can_exit:
            continue
        can_exit.add(cur)
        stack.extend(predecessors[cur])
    if can_exit != node_id_set:
        _fail(f"nodes that cannot reach EXIT: {sorted(node_id_set - can_exit)}")
    if successors[exit_id]:
        _fail("EXIT must not have outgoing cfg edges")

    # Each non-synthetic return jumps to EXIT.
    for node in nodes:
        if node["kind"] == "return":
            if not any(dst == exit_id for dst in successors[node["id"]]):
                _fail(f"return node {node['id']} does not edge to EXIT")

    _tree_ok(dom_edges, root="n0", node_ids=node_id_set, name="dom")
    _tree_ok(postdom_edges, root=exit_id, node_ids=node_id_set, name="postdom")

    stats = graph["stats"]
    if set(stats) != {"node_count", "total_edges", "edge_counts"}:
        _fail("stats keys mismatch")
    if stats["node_count"] != len(nodes):
        _fail("stats.node_count mismatch")
    if stats["total_edges"] != len(edges):
        _fail("stats.total_edges mismatch")
    if set(stats["edge_counts"]) != set(EDGE_TYPES):
        _fail("edge_counts missing edge types")
    for etype in EDGE_TYPES:
        if stats["edge_counts"][etype] != counts[etype]:
            _fail(f"edge_counts[{etype}] mismatch")
    if graph["mode"] == "lite" and counts["data"] != 0:
        _fail("lite graph contains data edges")

    # Schema model should succeed and agree on counts.
    if model.stats.node_count != len(nodes) or model.stats.total_edges != len(edges):
        _fail("CagGraph model counts disagree")
    for edge_type in EdgeType:
        if edge_type.value not in stats["edge_counts"]:
            _fail(f"missing EdgeType {edge_type}")
    return model


# ---------------------------------------------------------------- query helpers


def edges_of_type(graph: dict[str, Any], etype: str) -> list[tuple[str, str, str | None]]:
    return [
        (edge["source"], edge["target"], edge["label"])
        for edge in graph["edges"]
        if edge["type"] == etype
    ]


def cfg_succ(graph: dict[str, Any]) -> dict[str, set[tuple[str, str | None]]]:
    out: dict[str, set[tuple[str, str | None]]] = {
        node["id"]: set() for node in graph["nodes"]
    }
    for src, dst, label in edges_of_type(graph, "cfg"):
        out[src].add((dst, label))
    return out


def data_pairs(graph: dict[str, Any], variable: str) -> set[tuple[str, str]]:
    return {
        (src, dst)
        for src, dst, label in edges_of_type(graph, "data")
        if label == variable
    }


def node_map(graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {node["id"]: node for node in graph["nodes"]}


def find_nodes(graph: dict[str, Any], text: str) -> list[str]:
    return [node["id"] for node in graph["nodes"] if node["text"] == text]


def single_node(graph: dict[str, Any], text: str) -> str:
    found = find_nodes(graph, text)
    if len(found) != 1:
        raise AssertionError(f"expected exactly one node with text {text!r}, got {found}")
    return found[0]
