"""Reaching-definitions data-flow tests and lite-mode behavior."""

from __future__ import annotations

import pytest

from app.analysis.cag import CAG_DEFAULT_MODE, analyze_cpp_source
from tests.cag.invariants import (
    assert_graph_invariants,
    data_pairs,
    edges_of_type,
    single_node,
)
from tests.cag.util import analyze_one


def test_straight_line_parameter_and_local_data_flow() -> None:
    graph = analyze_one(
        "int add(int a, int b) {\n"
        "  int x = a + b;\n"
        "  return x;\n"
        "}\n"
    )
    assert data_pairs(graph, "a") == {("n0", "n1")}
    assert data_pairs(graph, "b") == {("n0", "n1")}
    assert data_pairs(graph, "x") == {("n1", "n2")}
    # No data edges for non-variable tokens.
    labels = {label for _src, _dst, label in edges_of_type(graph, "data")}
    assert labels == {"a", "b", "x"}


def test_unused_parameter_has_no_data_edge() -> None:
    graph = analyze_one("int f(int a, int b) {\n  return a;\n}\n")
    assert data_pairs(graph, "a") == {("n0", "n1")}
    assert data_pairs(graph, "b") == set()


def test_reassignment_kills_previous_definition() -> None:
    graph = analyze_one(
        "int f(int n) {\n"
        "  int x = 1;\n"
        "  x = 2;\n"
        "  return x;\n"
        "}\n"
    )
    x_pairs = data_pairs(graph, "x")
    assert ("n2", "n3") in x_pairs
    assert ("n1", "n3") not in x_pairs
    assert x_pairs == {("n2", "n3")}


def test_branch_join_keeps_both_reaching_definitions() -> None:
    graph = analyze_one(
        "int f(int n) {\n"
        "  int x = 1;\n"
        "  if (n > 0) x = 2; else x = 3;\n"
        "  int y = x + n;\n"
        "  x += y;\n"
        "  return x;\n"
        "}\n"
    )
    assert data_pairs(graph, "n") == {("n0", "n2"), ("n0", "n5")}
    assert data_pairs(graph, "x") == {
        ("n3", "n5"),
        ("n4", "n5"),
        ("n3", "n6"),
        ("n4", "n6"),
        ("n6", "n7"),
    }
    assert data_pairs(graph, "y") == {("n5", "n6")}


def test_initial_x_definition_is_killed_before_join() -> None:
    graph = analyze_one(
        "int f(int n) {\n"
        "  int x = 1;\n"
        "  if (n > 0) x = 2; else x = 3;\n"
        "  return x;\n"
        "}\n"
    )
    x_pairs = data_pairs(graph, "x")
    # Branch assignments n3/n4 kill the initial n1 definition.
    assert x_pairs == {("n3", "n5"), ("n4", "n5")}
    assert ("n1", "n5") not in x_pairs


def test_compound_assignment_updates_and_nested_assignment() -> None:
    graph = analyze_one(
        "int f(int n) {\n"
        "  int x;\n"
        "  int y = n;\n"
        "  ++x;\n"
        "  x = y = y + 1;\n"
        "  y--;\n"
        "  return x + y + sizeof(x);\n"
        "}\n"
    )
    assert data_pairs(graph, "n") == {("n0", "n1")}
    # ++x uses and defines x, but x has no prior definition.
    assert data_pairs(graph, "x") == {("n3", "n5")}
    # y's initializer is the definition reaching the chained assignment; the
    # chained assignment redefines y and reaches y-- and the final return.
    assert data_pairs(graph, "y") == {
        ("n1", "n3"),
        ("n3", "n4"),
        ("n4", "n5"),
    }


def test_sizeof_operand_is_not_a_use_but_other_uses_are() -> None:
    graph = analyze_one(
        "int h(int v);\n"
        "int f(int x) {\n"
        "  int y = sizeof(x);\n"
        "  return y;\n"
        "}\n"
    )
    assert data_pairs(graph, "x") == set()
    assert data_pairs(graph, "y") == {("n1", "n2")}

    graph2 = analyze_one(
        "int h(int v);\n"
        "int f(int x) {\n"
        "  return h(x);\n"
        "}\n"
    )
    # The callee identifier is not a variable; the argument is a use.
    assert data_pairs(graph2, "x") == {("n0", "n1")}
    labels = {label for _src, _dst, label in edges_of_type(graph2, "data")}
    assert labels == {"x"}


def test_uses_in_conditions_and_call_arguments() -> None:
    graph = analyze_one(
        "int h(int v);\n"
        "int f(int a, int b) {\n"
        "  if (a > b) {\n"
        "    return h(a);\n"
        "  }\n"
        "  return b;\n"
        "}\n"
    )
    assert data_pairs(graph, "a") == {("n0", "n1"), ("n0", "n2")}
    assert data_pairs(graph, "b") == {("n0", "n1"), ("n0", "n3")}


def test_for_loop_update_and_condition_uses_reach_fixed_point() -> None:
    graph = analyze_one(
        "int f(int n) {\n"
        "  for (int i = 0; i < n; i++) {\n"
        "    if (i == 2) continue;\n"
        "    if (i == 5) break;\n"
        "  }\n"
        "  return n;\n"
        "}\n"
    )
    assert data_pairs(graph, "n") == {("n0", "n1"), ("n0", "n8")}
    assert data_pairs(graph, "i") == {
        ("n2", "n1"),
        ("n2", "n3"),
        ("n2", "n4"),
        ("n2", "n6"),
        ("n3", "n1"),
        ("n3", "n4"),
        ("n3", "n6"),
    }


def test_while_carried_definition_reaches_next_iteration_and_exit() -> None:
    graph = analyze_one(
        "int f(int n) {\n"
        "  int x = 0;\n"
        "  while (n > 0) {\n"
        "    x = x + 1;\n"
        "    n--;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    x_pairs = data_pairs(graph, "x")
    # n1 defines x; n3 uses and redefines x; n3 reaches itself through the
    # loop, but self-edges are not emitted. Both n1 (loop skipped) and n3
    # reach the exit return.
    assert ("n1", "n3") in x_pairs
    assert ("n3", "n3") not in x_pairs
    assert x_pairs == {("n1", "n3"), ("n1", "n5"), ("n3", "n5")}
    # n is used by the loop condition (n2) and decremented (n4); the
    # decremented value carries back to the next condition check.
    n_pairs = data_pairs(graph, "n")
    assert n_pairs == {("n0", "n2"), ("n0", "n4"), ("n4", "n2")}


def test_pointers_arrays_globals_fields_and_address_taken_are_omitted() -> None:
    source = (
        "int g;\n"
        "int f(int *p, int a[3]) {\n"
        "  int local = 1;\n"
        "  int addr = 2;\n"
        "  int *q = &addr;\n"
        "  g = local;\n"
        "  p[0] = local;\n"
        "  q = p;\n"
        "  return g + a[0] + *q + addr;\n"
        "}\n"
    )
    graph = analyze_one(source)
    labels = {label for _src, _dst, label in edges_of_type(graph, "data")}
    assert labels == {"local"}
    assert data_pairs(graph, "local") == {("n1", "n4"), ("n1", "n5")}
    for excluded in ("g", "p", "a", "addr", "q"):
        assert data_pairs(graph, excluded) == set()


def test_struct_fields_and_struct_parameters_are_omitted() -> None:
    source = (
        "struct S { int f; };\n"
        "int g(struct S s, int x) {\n"
        "  s.f = x;\n"
        "  return s.f;\n"
        "}\n"
    )
    graph = analyze_one(source)
    assert data_pairs(graph, "x") == {("n0", "n1")}
    labels = {label for _src, _dst, label in edges_of_type(graph, "data")}
    assert labels == {"x"}


def test_ampersand_address_taken_local_is_excluded_from_all_data_edges() -> None:
    source = (
        "int f(int x) {\n"
        "  int y = x + 1;\n"
        "  int *ptr = &y;\n"
        "  return x + y;\n"
        "}\n"
    )
    graph = analyze_one(source)
    # y is address-taken, so it is excluded entirely even from its own uses.
    assert data_pairs(graph, "y") == set()
    assert data_pairs(graph, "x") == {("n0", "n1"), ("n0", "n3")}
    labels = {label for _src, _dst, label in edges_of_type(graph, "data")}
    assert labels == {"x"}


def test_lite_mode_drops_data_edges_and_zero_fills_counts() -> None:
    source = (
        "int f(int x) {\n"
        "  int y = x + 1;\n"
        "  if (y > 0) {\n"
        "    return y;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    full = analyze_one(source)
    lite = analyze_one(source, mode="lite")
    assert CAG_DEFAULT_MODE == "full"
    assert full["mode"] == "full"
    assert full["stats"]["edge_counts"]["data"] > 0
    assert lite["mode"] == "lite"
    assert lite["stats"]["edge_counts"]["data"] == 0
    assert set(lite["stats"]["edge_counts"]) == {
        "ast",
        "cfg",
        "control",
        "data",
        "dom",
        "postdom",
    }
    assert edges_of_type(lite, "data") == []
    for edge_type in ("ast", "cfg", "control", "dom", "postdom"):
        assert lite["stats"]["edge_counts"][edge_type] == full["stats"]["edge_counts"][edge_type]
    # Nodes and all non-data edges are identical between modes.
    assert lite["nodes"] == full["nodes"]
    assert [e for e in lite["edges"]] == [
        e for e in full["edges"] if e["type"] != "data"
    ]
    assert lite["stats"]["total_edges"] == len(lite["edges"])


def test_default_mode_is_full_when_mode_omitted() -> None:
    results = analyze_cpp_source("int f(int x) { return x; }")
    assert len(results) == 1
    assert results[0].status == "ok"
    assert results[0].graph is not None
    assert results[0].graph["mode"] == "full"
    assert_graph_invariants(results[0].graph)


@pytest.mark.parametrize("bad_mode", ["weird", "", "FULL", "Full", "lite "])
def test_invalid_mode_raises_value_error(bad_mode: str) -> None:
    with pytest.raises(ValueError):
        analyze_cpp_source("int f(void) { return 1; }", mode=bad_mode)
