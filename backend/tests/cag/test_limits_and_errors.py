"""Limits, malformed input, function caps and failure containment tests."""

from __future__ import annotations

import pytest

from app.analysis.cag import (
    MAX_EDGES,
    MAX_NODES,
    CagFile,
    analyze_cpp_files,
    analyze_cpp_source,
)
from app.analysis.cag import builder as builder_module
from app.analysis.cag.errors import ConstructionFailed
from tests.cag.invariants import assert_graph_invariants
from tests.cag.util import analyze_one, warning_codes


def test_node_limit_boundary_exact_300_passes_and_301_is_skipped() -> None:
    at_limit = (
        "void f(void) { " + "x = 1; " * (MAX_NODES - 2) + "}"
    )
    result = analyze_cpp_source(at_limit)[0]
    assert result.status == "ok"
    assert result.graph is not None
    assert len(result.graph["nodes"]) == MAX_NODES
    assert result.graph["stats"]["node_count"] == MAX_NODES
    assert_graph_invariants(result.graph)
    assert [w.code for w in result.warnings] == []

    over_limit = (
        "void f(void) { " + "x = 1; " * (MAX_NODES - 1) + "}"
    )
    result = analyze_cpp_source(over_limit)[0]
    assert result.status == "skipped"
    assert result.graph is None
    assert warning_codes(result) == ["NODE_LIMIT"]
    assert result.warnings[0].message == (
        f"Graph exceeds node limit (max {MAX_NODES}); function skipped"
    )


def test_edge_limit_boundary_ok_and_over_limit_skipped() -> None:
    small_body = " ".join(f"if (x == {i}) x = {i};" for i in range(60))
    small = analyze_cpp_source(
        "int f(int x) { " + small_body + " return x; }"
    )[0]
    assert small.status == "ok"
    assert small.graph is not None
    assert small.graph["stats"]["total_edges"] <= MAX_EDGES
    assert small.graph["stats"]["total_edges"] == len(small.graph["edges"])
    assert_graph_invariants(small.graph)

    large_body = " ".join(f"if (x == {i}) x = {i};" for i in range(135))
    large = analyze_cpp_source(
        "int f(int x) { " + large_body + " return x; }"
    )[0]
    assert large.status == "skipped"
    assert large.graph is None
    assert warning_codes(large) == ["EDGE_LIMIT"]
    assert large.warnings[0].message == (
        f"Graph exceeds edge limit (max {MAX_EDGES}); function skipped"
    )


def test_lite_mode_fits_limit_when_full_mode_exceeds_edge_limit() -> None:
    # Data edges push this graph over the edge limit in full mode; dropping
    # data (lite mode) brings it under the limit and yields a valid graph.
    body = " ".join(f"if (x == {i}) x = {i};" for i in range(135))
    source = "int f(int x) { " + body + " return x; }"
    full = analyze_cpp_source(source)[0]
    assert full.status == "skipped"
    assert warning_codes(full) == ["EDGE_LIMIT"]

    lite = analyze_cpp_source(source, mode="lite")[0]
    assert lite.status == "ok"
    assert lite.graph is not None
    assert lite.graph["mode"] == "lite"
    assert lite.graph["stats"]["edge_counts"]["data"] == 0
    assert lite.graph["stats"]["total_edges"] == len(lite.graph["edges"])
    assert lite.graph["stats"]["total_edges"] <= MAX_EDGES
    assert_graph_invariants(lite.graph)


def test_malformed_source_produces_single_parse_failed_file_result() -> None:
    source = (
        "int good(int x) { return x; }\n"
        "int broken(int x) {\n"
        "  if (x > 0) {\n"
        "    return x;\n"
        "  \n"
        "  return x;\n"
        "}\n"
    )
    results = analyze_cpp_source(
        source, filename="broken.c", file_id="file-42"
    )
    assert len(results) == 1
    result = results[0]
    assert result.file_id == "file-42"
    assert result.filename == "broken.c"
    assert result.function_name == "<file>"
    assert result.start_line == 1
    # Tree-sitter line count includes the trailing newline as a final line.
    assert result.end_line == max(1, source.count("\n") + 1)
    assert result.end_line >= len(source.splitlines())
    assert result.status == "skipped"
    assert result.graph is None
    assert warning_codes(result) == ["PARSE_FAILED"]
    message = result.warnings[0].message
    assert message.startswith("Could not parse source near line ")
    line_token = message.rsplit(" ", 1)[-1]
    assert line_token.isdigit()
    assert 1 <= int(line_token) <= result.end_line
    # No source text is echoed into the warning; no per-function results.
    assert "int " not in message
    assert "return" not in message
    assert "broken" not in message


def test_parse_failure_in_one_file_does_not_hide_other_files() -> None:
    files = [
        CagFile(
            file_id="bad",
            filename="a_bad.c",
            language="c",
            content="int broken( { return ;\n",
        ),
        CagFile(
            file_id="good",
            filename="b_good.c",
            language="c",
            content="int ok_fn(int x) {\n  return x + 1;\n}\n",
        ),
    ]
    results = analyze_cpp_files(files)
    assert [(r.filename, r.function_name, r.status) for r in results] == [
        ("a_bad.c", "<file>", "skipped"),
        ("b_good.c", "ok_fn", "ok"),
    ]
    assert warning_codes(results[0]) == ["PARSE_FAILED"]
    assert results[1].graph is not None
    assert_graph_invariants(results[1].graph)


def test_function_cap_only_counts_successful_graphs() -> None:
    source = (
        "int a(int x) { return x; }\n"
        "int b(int x) { goto bad; }\n"
        "int c(int x) { return x + 1; }\n"
        "int d(int x) { return x + 2; }\n"
    )
    results = analyze_cpp_source(source, max_functions=2)
    assert [(r.function_name, r.status, warning_codes(r)) for r in results] == [
        ("a", "ok", []),
        ("b", "skipped", ["UNSUPPORTED_CONSTRUCT"]),
        ("c", "ok", []),
        ("d", "skipped", ["FUNCTION_LIMIT"]),
    ]
    assert results[0].graph is not None
    assert results[2].graph is not None
    assert results[3].graph is None
    assert results[3].warnings[0].message == (
        "Function limit reached (max 2); function skipped"
    )
    assert_graph_invariants(results[0].graph)
    assert_graph_invariants(results[2].graph)


@pytest.mark.parametrize("cap", [0, -1, -100])
def test_non_positive_function_cap_skips_all_functions(cap: int) -> None:
    source = "int a(void) { return 1; }\nint b(void) { return 2; }\n"
    results = analyze_cpp_source(source, max_functions=cap)
    assert [r.function_name for r in results] == ["a", "b"]
    for result in results:
        assert result.status == "skipped"
        assert result.graph is None
        assert warning_codes(result) == ["FUNCTION_LIMIT"]


def test_none_function_cap_has_no_function_limit() -> None:
    source = "\n".join(
        f"int f{i}(void) {{ return {i}; }}" for i in range(12)
    )
    results = analyze_cpp_source(source, max_functions=None)
    assert len(results) == 12
    assert all(r.status == "ok" and r.graph is not None for r in results)
    for result in results:
        assert result.graph is not None
        assert_graph_invariants(result.graph)


def test_max_functions_budget_spans_files_and_parse_failure_does_not_consume() -> None:
    files = [
        CagFile(
            file_id="bad",
            filename="a_bad.c",
            language="c",
            content="int broken( { return ;\n",
        ),
        CagFile(
            file_id="one",
            filename="b_one.c",
            language="c",
            content="int first(void) { return 1; }\n",
        ),
        CagFile(
            file_id="two",
            filename="c_two.c",
            language="c",
            content="int second(void) { return 2; }\n",
        ),
    ]
    results = analyze_cpp_files(files, max_functions=1)
    assert [(r.filename, r.function_name, r.status, warning_codes(r)) for r in results] == [
        ("a_bad.c", "<file>", "skipped", ["PARSE_FAILED"]),
        ("b_one.c", "first", "ok", []),
        ("c_two.c", "second", "skipped", ["FUNCTION_LIMIT"]),
    ]


def test_construction_failure_is_reported_as_failed_result(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(**_kwargs: object) -> dict:
        raise ConstructionFailed("synthetic failure")

    monkeypatch.setattr(builder_module, "build_function_graph", boom)
    import app.analysis.cag as cag_module

    monkeypatch.setattr(cag_module, "build_function_graph", boom)

    results = analyze_cpp_source("int f(void) { return 1; }\n")
    assert len(results) == 1
    result = results[0]
    assert result.function_name == "f"
    assert result.status == "failed"
    assert result.graph is None
    assert warning_codes(result) == ["CONSTRUCTION_FAILED"]
    assert result.warnings[0].message == (
        "Graph construction failed for this function"
    )


def test_unexpected_exception_is_contained_as_failed_result(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.analysis.cag as cag_module

    def boom(**_kwargs: object) -> dict:
        raise RuntimeError("unexpected internal error")

    monkeypatch.setattr(cag_module, "build_function_graph", boom)
    results = analyze_cpp_source("int f(void) { return 1; }\n")
    assert len(results) == 1
    assert results[0].status == "failed"
    assert results[0].graph is None
    assert warning_codes(results[0]) == ["CONSTRUCTION_FAILED"]
    assert "unexpected internal error" not in results[0].warnings[0].message


def test_boundary_node_graph_in_lite_mode_has_no_data_edges() -> None:
    source = (
        "int f(int x) {\n"
        "  int y = x;\n"
        "  if (y > 0) {\n"
        "    y = y + 1;\n"
        "  }\n"
        "  return y;\n"
        "}\n"
    )
    lite = analyze_one(source, mode="lite")
    assert lite["mode"] == "lite"
    assert lite["stats"]["edge_counts"]["data"] == 0
    assert all(e["type"] != "data" for e in lite["edges"])
    assert_graph_invariants(lite)
