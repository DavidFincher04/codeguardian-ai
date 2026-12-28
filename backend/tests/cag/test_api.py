"""Public API, contract and determinism tests for the CAG facade."""

from __future__ import annotations

import inspect
import json
from dataclasses import fields, is_dataclass

import pytest

from app.analysis.cag import (
    CAG_BUILDER_VERSION,
    CAG_DEFAULT_MODE,
    CAG_SCHEMA_VERSION,
    CagFile,
    CagFunctionResult,
    CagWarning,
    analyze_cpp_files,
    analyze_cpp_source,
)
from app.schemas.results import CagGraph
from tests.cag.invariants import assert_graph_invariants


def test_contract_constants() -> None:
    assert CAG_SCHEMA_VERSION == "cag-json-1"
    assert CAG_BUILDER_VERSION == "1.0.0"
    assert CAG_DEFAULT_MODE == "full"


def test_frozen_result_types_and_signature() -> None:
    assert is_dataclass(CagFile)
    assert is_dataclass(CagWarning)
    assert is_dataclass(CagFunctionResult)
    assert [f.name for f in fields(CagFile)] == [
        "file_id",
        "filename",
        "language",
        "content",
    ]
    assert [f.name for f in fields(CagWarning)] == ["code", "message"]
    assert [f.name for f in fields(CagFunctionResult)] == [
        "file_id",
        "filename",
        "function_name",
        "start_line",
        "end_line",
        "status",
        "graph",
        "warnings",
    ]
    with pytest.raises(Exception):
        CagFile(  # type: ignore[misc]
            file_id="a", filename="a.c", language="c", content=""
        ).file_id = "b"

    sig = inspect.signature(analyze_cpp_files)
    params = list(sig.parameters.values())
    assert [p.name for p in params] == ["files", "max_functions", "mode"]
    assert params[0].default is inspect.Parameter.empty
    assert params[1].default is None
    assert params[2].kind is inspect.Parameter.KEYWORD_ONLY
    assert params[2].default is None

    src_sig = inspect.signature(analyze_cpp_source)
    assert list(src_sig.parameters)[0] == "content"
    for keyword_only in ("filename", "language", "file_id", "max_functions", "mode"):
        assert src_sig.parameters[keyword_only].kind is inspect.Parameter.KEYWORD_ONLY


def test_empty_input_and_non_c_languages_return_no_results() -> None:
    assert analyze_cpp_files([]) == []
    assert analyze_cpp_files(()) == []
    files = [
        CagFile(file_id="p", filename="a.py", language="python", content="def f():\n    return 1\n"),
        CagFile(file_id="t", filename="b.ts", language="typescript", content="function f() { return 1; }\n"),
        CagFile(file_id="j", filename="c.js", language="javascript", content="function f() { return 1; }\n"),
        CagFile(file_id="empty", filename="d.c", language="c", content="   \n\t\n"),
        CagFile(file_id="decl", filename="e.c", language="c", content="int proto(int x);\n"),
    ]
    assert analyze_cpp_files(files) == []
    assert analyze_cpp_files(tuple(files)) == []


@pytest.mark.parametrize("language", ["c", "C", "cpp", "CPP", "c++", "C++", " cpp "])
def test_supported_language_matching_is_case_insensitive(language: str) -> None:
    files = [
        CagFile(
            file_id="f",
            filename="f.c",
            language=language,
            content="int f(int x) { return x; }\n",
        )
    ]
    results = analyze_cpp_files(files)
    assert len(results) == 1
    assert results[0].status == "ok"
    assert results[0].graph is not None
    assert_graph_invariants(results[0].graph)


def test_graph_is_plain_json_serializable_and_validates_frozen_schema() -> None:
    source = (
        "int f(int n) {\n"
        "  int total = 0;\n"
        "  for (int i = 0; i < n; i++) {\n"
        "    if (i % 2 == 0) total += i;\n"
        "    else total -= 1;\n"
        "  }\n"
        "  return total;\n"
        "}\n"
    )
    result = analyze_cpp_source(source)[0]
    assert result.status == "ok"
    graph = result.graph
    assert graph is not None
    # JSON round-trip with plain primitives only.
    encoded = json.dumps(graph, sort_keys=True)
    decoded = json.loads(encoded)
    assert decoded == graph
    schema_graph = CagGraph.model_validate(graph)
    assert schema_graph.schema_version == CAG_SCHEMA_VERSION
    assert schema_graph.builder_version == CAG_BUILDER_VERSION
    assert schema_graph.stats.node_count == len(graph["nodes"])
    assert schema_graph.stats.total_edges == len(graph["edges"])
    for node in graph["nodes"]:
        assert "attention" not in node
        assert set(node) == {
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
        assert isinstance(node["text"], str)
        assert isinstance(node["tokens"], list)
        assert all(isinstance(t, str) for t in node["tokens"])
    for edge in graph["edges"]:
        assert set(edge) == {"source", "target", "type", "label"}
        assert edge["label"] is None or isinstance(edge["label"], str)
    assert_graph_invariants(graph)


def test_result_order_is_global_and_independent_of_input_file_order() -> None:
    files = [
        CagFile(
            file_id="b",
            filename="b.c",
            language="c",
            content="int zeta(void) { return 1; }\nint alpha(void) { return 2; }\n",
        ),
        CagFile(
            file_id="a",
            filename="a.c",
            language="c",
            content="int m(void) { return 3; }\n",
        ),
    ]
    forward = analyze_cpp_files(files)
    backward = analyze_cpp_files(list(reversed(files)))
    summary = [(r.filename, r.function_name, r.start_line, r.file_id) for r in forward]
    assert summary == [
        ("a.c", "m", 1, "a"),
        ("b.c", "zeta", 1, "b"),
        ("b.c", "alpha", 2, "b"),
    ]
    assert [(r.filename, r.function_name, r.start_line, r.file_id) for r in backward] == summary

    # Same start line: order by function_name, then file_id.
    tie_files = [
        CagFile(file_id="f2", filename="same.c", language="c", content="int b(void) { return 1; }\n"),
        CagFile(file_id="f1", filename="same.c", language="c", content="int a(void) { return 1; }\n"),
    ]
    tied = analyze_cpp_files(tie_files)
    assert [(r.function_name, r.file_id) for r in tied] == [
        ("a", "f1"),
        ("b", "f2"),
    ]


def test_all_ok_results_have_empty_result_warnings_and_graph_warnings() -> None:
    results = analyze_cpp_source(
        "int f(int x) {\n  if (x > 0) return x;\n  return -x;\n}\n"
    )
    assert len(results) == 1
    result = results[0]
    assert result.status == "ok"
    assert result.warnings == []
    assert result.graph is not None
    assert result.graph["warnings"] == []


def test_lite_mode_can_be_selected_through_both_entry_points() -> None:
    files = [
        CagFile(
            file_id="f",
            filename="f.c",
            language="c",
            content="int f(int x) { int y = x; return y; }\n",
        )
    ]
    via_files = analyze_cpp_files(files, mode="lite")[0]
    via_source = analyze_cpp_source(files[0].content, mode="lite")[0]
    assert via_files.graph is not None
    assert via_source.graph is not None
    assert via_files.graph == via_source.graph
    assert via_files.graph["mode"] == "lite"
    assert via_files.graph["stats"]["edge_counts"]["data"] == 0
    assert_graph_invariants(via_files.graph)


@pytest.mark.parametrize("bad_mode", ["invalid", "", "FULL", "LITE"])
def test_invalid_mode_raises_value_error_from_both_entry_points(bad_mode: str) -> None:
    files = [
        CagFile(file_id="f", filename="f.c", language="c", content="int f(void) { return 1; }\n")
    ]
    with pytest.raises(ValueError):
        analyze_cpp_files(files, mode=bad_mode)
    with pytest.raises(ValueError):
        analyze_cpp_source("int f(void) { return 1; }\n", mode=bad_mode)
    # Invalid mode is rejected even when there is nothing to analyze.
    with pytest.raises(ValueError):
        analyze_cpp_files([], mode=bad_mode)


def test_analyze_cpp_source_defaults_and_file_metadata() -> None:
    results = analyze_cpp_source("int f(void) { return 1; }\n")
    assert len(results) == 1
    result = results[0]
    assert result.file_id == "source"
    assert result.filename == "<source>"
    assert result.function_name == "f"
    assert result.start_line == 1
    assert result.end_line == 1
    assert result.status == "ok"
    assert isinstance(result.warnings, list)
    assert result.graph is not None
    assert_graph_invariants(result.graph)
