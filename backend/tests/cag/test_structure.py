"""Structural CAG tests: nodes, tokens, positions, extraction and determinism."""

from __future__ import annotations

from app.analysis.cag import CagFile, analyze_cpp_files, analyze_cpp_source
from tests.cag.invariants import (
    assert_graph_invariants,
    cfg_succ,
    data_pairs,
    edges_of_type,
    find_nodes,
    node_map,
    single_node,
)
from tests.cag.util import analyze_one


def test_straight_line_golden_graph() -> None:
    source = (
        "int add(int a, int b) {\n"
        "  int x = a + b;\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)

    assert graph["schema_version"] == "cag-json-1"
    assert graph["builder_version"] == "1.0.0"
    assert graph["mode"] == "full"
    assert graph["warnings"] == []

    assert graph["nodes"] == [
        {
            "id": "n0",
            "kind": "entry",
            "text": "ENTRY add",
            "tokens": ["ENTRY", "add"],
            "start_line": 1,
            "end_line": 1,
            "start_col": None,
            "end_col": None,
            "is_synthetic": True,
        },
        {
            "id": "n1",
            "kind": "declaration",
            "text": "int x = a + b;",
            "tokens": ["int", "x", "a", "b"],
            "start_line": 2,
            "end_line": 2,
            "start_col": 3,
            "end_col": 16,
            "is_synthetic": False,
        },
        {
            "id": "n2",
            "kind": "return",
            "text": "return x;",
            "tokens": ["return", "x"],
            "start_line": 3,
            "end_line": 3,
            "start_col": 3,
            "end_col": 11,
            "is_synthetic": False,
        },
        {
            "id": "n3",
            "kind": "exit",
            "text": "EXIT add",
            "tokens": ["EXIT", "add"],
            "start_line": 4,
            "end_line": 4,
            "start_col": None,
            "end_col": None,
            "is_synthetic": True,
        },
    ]
    assert graph["edges"] == [
        {"source": "n0", "target": "n1", "type": "cfg", "label": "epsilon"},
        {"source": "n1", "target": "n2", "type": "cfg", "label": "epsilon"},
        {"source": "n2", "target": "n3", "type": "cfg", "label": "epsilon"},
        {"source": "n0", "target": "n1", "type": "data", "label": "a"},
        {"source": "n0", "target": "n1", "type": "data", "label": "b"},
        {"source": "n1", "target": "n2", "type": "data", "label": "x"},
        {"source": "n0", "target": "n1", "type": "dom", "label": None},
        {"source": "n1", "target": "n2", "type": "dom", "label": None},
        {"source": "n2", "target": "n3", "type": "dom", "label": None},
        {"source": "n1", "target": "n0", "type": "postdom", "label": None},
        {"source": "n2", "target": "n1", "type": "postdom", "label": None},
        {"source": "n3", "target": "n2", "type": "postdom", "label": None},
    ]
    assert graph["stats"] == {
        "node_count": 4,
        "total_edges": 12,
        "edge_counts": {
            "ast": 0,
            "cfg": 3,
            "control": 0,
            "data": 3,
            "dom": 3,
            "postdom": 3,
        },
    }
    for node in graph["nodes"]:
        assert "attention" not in node


def test_tokens_redact_literals_strip_comments_and_skip_punctuation() -> None:
    source = (
        "// leading comment\n"
        "int f(void) {\n"
        '  const char *s = "secret-value";\n'
        "  char c = 'x';\n"
        "  int n = 12345; // trailing secret\n"
        "  return s != 0 && c != 0 && n > 0;\n"
        "}\n"
    )
    graph = analyze_one(source)
    nodes = node_map(graph)

    assert nodes["n1"]["text"] == 'const char *s = "secret-value";'
    assert nodes["n1"]["tokens"] == ["const", "char", "s", "<STR>"]
    assert nodes["n2"]["tokens"] == ["char", "c", "<STR>"]
    assert nodes["n3"]["tokens"] == ["int", "n", "<NUM>"]
    assert nodes["n4"]["tokens"] == [
        "return",
        "s",
        "<NUM>",
        "c",
        "<NUM>",
        "n",
        "<NUM>",
    ]
    all_tokens = [token for node in graph["nodes"] for token in node["tokens"]]
    assert "secret-value" not in all_tokens
    assert "12345" not in all_tokens
    assert "comment" not in all_tokens
    # punctuation/operators never appear as tokens
    for node in graph["nodes"]:
        for token in node["tokens"]:
            assert token in ("<STR>", "<NUM>") or token[0].isalpha() or token[0] == "_"

    # ENTRY/EXIT line numbers come from the function definition, not line 1.
    assert nodes["n0"]["start_line"] == 2
    assert nodes["n5"]["start_line"] == 7


def test_tokens_are_capped_at_ten() -> None:
    source = (
        "int f(void) {\n"
        "  int total = alpha + beta + gamma + delta + epsilon + zeta + eta + theta + iota;\n"
        "  return total;\n"
        "}\n"
    )
    graph = analyze_one(source)
    decl = next(node for node in graph["nodes"] if node["kind"] == "declaration")
    assert len(decl["tokens"]) == 10
    assert decl["tokens"] == [
        "int",
        "total",
        "alpha",
        "beta",
        "gamma",
        "delta",
        "epsilon",
        "zeta",
        "eta",
        "theta",
    ]


def test_comments_empty_statements_and_uninitialized_declarations_omitted() -> None:
    source = (
        "int f(int x) {\n"
        "  int uninitialized;\n"
        "  ;\n"
        "  { ; /* nested empty */ }\n"
        "  // only a comment\n"
        "  int y = 1;\n"
        "  {\n"
        "    y = y + x;\n"
        "  }\n"
        "  return y;\n"
        "}\n"
    )
    graph = analyze_one(source)
    texts = [node["text"] for node in graph["nodes"]]
    assert texts == [
        "ENTRY f",
        "int y = 1;",
        "y = y + x;",
        "return y;",
        "EXIT f",
    ]
    kinds = [node["kind"] for node in graph["nodes"]]
    assert kinds == ["entry", "declaration", "assignment", "return", "exit"]
    # Compound wrappers are flattened: statements become direct CFG sequence.
    succ = cfg_succ(graph)
    y_decl = single_node(graph, "int y = 1;")
    assign = single_node(graph, "y = y + x;")
    ret = single_node(graph, "return y;")
    assert succ[y_decl] == {(assign, "epsilon")}
    assert succ[assign] == {(ret, "epsilon")}


def test_expression_statement_kinds_and_jumps() -> None:
    source = (
        "int h(int v);\n"
        "int f(int x) {\n"
        "  h(x);\n"
        "  x = 3;\n"
        "  x++;\n"
        "  x + 1;\n"
        "  return h(x);\n"
        "}\n"
    )
    graph = analyze_one(source)
    kinds = {node["text"]: node["kind"] for node in graph["nodes"]}
    assert kinds["h(x);"] == "call"
    assert kinds["x = 3;"] == "assignment"
    assert kinds["x++;"] == "assignment"
    assert kinds["x + 1;"] == "expression-other"
    assert kinds["return h(x);"] == "return"


def test_declaration_only_and_prototype_files_produce_no_functions() -> None:
    assert analyze_cpp_source("") == []
    assert analyze_cpp_source("   \n\t\n") == []
    assert analyze_cpp_source("/* comment only */\n// line\n") == []
    declarations = (
        "int proto(int x);\n"
        "int global_value;\n"
        "extern int other(void);\n"
        "struct S { int field; };\n"
    )
    assert analyze_cpp_source(declarations) == []
    assert analyze_cpp_source(declarations, language="cpp") == []


def test_multiple_functions_and_cpp_qualified_names() -> None:
    source = (
        "namespace ns {\n"
        "  class C {\n"
        "  public:\n"
        "    int get(int x) { return x + 1; }\n"
        "  };\n"
        "}\n"
        "int ns::C::twice(int x) {\n"
        "  return x * 2;\n"
        "}\n"
        "int proto(int x);\n"
    )
    results = analyze_cpp_source(source, language="cpp")
    summary = [(r.function_name, r.start_line, r.end_line, r.status) for r in results]
    assert summary == [
        ("ns::C::get", 4, 4, "ok"),
        ("ns::C::twice", 7, 9, "ok"),
    ]
    for result in results:
        assert result.graph is not None
        assert_graph_invariants(result.graph)
        assert result.graph["nodes"][0]["text"] == f"ENTRY {result.function_name}"
        assert result.graph["nodes"][-1]["text"] == f"EXIT {result.function_name}"


def test_function_ids_follow_source_traversal_order() -> None:
    source = (
        "int f(int x) {\n"
        "  if (x > 0) {\n"
        "    x = 1;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)
    assert [node["id"] for node in graph["nodes"]] == ["n0", "n1", "n2", "n3", "n4"]
    assert find_nodes(graph, "if (x > 0)") == ["n1"]
    assert find_nodes(graph, "x = 1;") == ["n2"]
    assert find_nodes(graph, "return x;") == ["n3"]
    assert data_pairs(graph, "x") == {("n0", "n1"), ("n0", "n3"), ("n2", "n3")}


def test_ast_labels_cover_control_children() -> None:
    source = (
        "int f(int x, int y) {\n"
        "  if (x > 0) {\n"
        "    y = 1;\n"
        "  } else {\n"
        "    y = 2;\n"
        "  }\n"
        "  while (y > 0) {\n"
        "    y--;\n"
        "  }\n"
        "  for (y = 0; y < 2; y++) {\n"
        "    x = y;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)
    ast = edges_of_type(graph, "ast")
    labels = {(src, dst): label for src, dst, label in ast}
    if_id = single_node(graph, "if (x > 0)")
    then_id = single_node(graph, "y = 1;")
    else_id = single_node(graph, "y = 2;")
    while_id = single_node(graph, "while (y > 0)")
    dec_id = single_node(graph, "y--;")
    for_id = single_node(graph, "for (y = 0; y < 2; y++)")
    init_id = single_node(graph, "y = 0")
    update_id = single_node(graph, "y++")
    body_id = single_node(graph, "x = y;")

    assert labels[(if_id, then_id)] == "then"
    assert labels[(if_id, else_id)] == "else"
    assert labels[(while_id, dec_id)] == "body"
    assert labels[(for_id, init_id)] == "init"
    assert labels[(for_id, update_id)] == "update"
    assert labels[(for_id, body_id)] == "body"
    # every ast label produced is in the documented set
    assert {label for _src, _dst, label in ast} <= {
        "condition",
        "body",
        "case",
        "then",
        "else",
        "init",
        "update",
    }


def test_rebuilding_produces_identical_graphs() -> None:
    source = (
        "int f(int n) {\n"
        "  int total = 0;\n"
        "  for (int i = 0; i < n; i++) {\n"
        "    if (i % 2 == 0) {\n"
        "      total += i;\n"
        "    } else if (i == 3) {\n"
        "      continue;\n"
        "    } else {\n"
        "      total -= 1;\n"
        "    }\n"
        "  }\n"
        "  return total;\n"
        "}\n"
    )
    first = analyze_one(source)
    second = analyze_one(source)
    assert first == second

    files = [
        CagFile(file_id="f2", filename="b.c", language="c", content=source),
        CagFile(file_id="f1", filename="a.c", language="c", content="int g(int x) { return x; }"),
    ]
    run1 = analyze_cpp_files(files)
    run2 = analyze_cpp_files(files)
    assert [(r.file_id, r.filename, r.function_name, r.graph) for r in run1] == [
        (r.file_id, r.filename, r.function_name, r.graph) for r in run2
    ]
    for result in run1:
        assert result.status == "ok"
        assert result.graph is not None
        assert_graph_invariants(result.graph)
