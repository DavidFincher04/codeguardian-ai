"""Control-flow, dominator, post-dominator and control-dependence tests."""

from __future__ import annotations

import pytest

from app.analysis.cag import analyze_cpp_source
from tests.cag.invariants import (
    assert_graph_invariants,
    cfg_succ,
    edges_of_type,
    find_nodes,
    single_node,
)
from tests.cag.util import analyze_one


def _cfg_set(graph: dict) -> set[tuple[str, str, str | None]]:
    return set(edges_of_type(graph, "cfg"))


def test_if_without_else_golden_cfg_control_dom_postdom() -> None:
    source = (
        "int f(int x) {\n"
        "  if (x > 0) {\n"
        "    x = 1;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)
    texts = [node["text"] for node in graph["nodes"]]
    assert texts == [
        "ENTRY f",
        "if (x > 0)",
        "x = 1;",
        "return x;",
        "EXIT f",
    ]
    assert [node["kind"] for node in graph["nodes"]] == [
        "entry",
        "if",
        "assignment",
        "return",
        "exit",
    ]

    assert _cfg_set(graph) == {
        ("n0", "n1", "epsilon"),
        ("n1", "n2", "true"),
        ("n1", "n3", "false"),
        ("n2", "n3", "epsilon"),
        ("n3", "n4", "epsilon"),
    }
    assert set(edges_of_type(graph, "ast")) == {("n1", "n2", "then")}
    assert set(edges_of_type(graph, "control")) == {("n1", "n2", None)}
    assert set(edges_of_type(graph, "dom")) == {
        ("n0", "n1", None),
        ("n1", "n2", None),
        ("n1", "n3", None),
        ("n3", "n4", None),
    }
    assert set(edges_of_type(graph, "postdom")) == {
        ("n1", "n0", None),
        ("n3", "n1", None),
        ("n3", "n2", None),
        ("n4", "n3", None),
    }


def test_if_else_branches_and_join() -> None:
    source = (
        "int f(int x) {\n"
        "  if (x > 0) {\n"
        "    x = x - 1;\n"
        "  } else {\n"
        "    x = 1;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)
    if_id = single_node(graph, "if (x > 0)")
    then_id = single_node(graph, "x = x - 1;")
    else_id = single_node(graph, "x = 1;")
    ret_id = single_node(graph, "return x;")
    entry_id = "n0"
    exit_id = "n5"

    assert set(edges_of_type(graph, "ast")) == {
        (if_id, then_id, "then"),
        (if_id, else_id, "else"),
    }
    assert _cfg_set(graph) == {
        (entry_id, if_id, "epsilon"),
        (if_id, then_id, "true"),
        (if_id, else_id, "false"),
        (then_id, ret_id, "epsilon"),
        (else_id, ret_id, "epsilon"),
        (ret_id, exit_id, "epsilon"),
    }
    assert set(edges_of_type(graph, "control")) == {
        (if_id, then_id, None),
        (if_id, else_id, None),
    }
    # The join point post-dominates both branches and the if predicate.
    postdom = set(edges_of_type(graph, "postdom"))
    assert (ret_id, if_id, None) in postdom
    assert (ret_id, then_id, None) in postdom
    assert (ret_id, else_id, None) in postdom
    assert (exit_id, ret_id, None) in postdom
    # The if predicate dominates both branches and the join.
    dom = set(edges_of_type(graph, "dom"))
    assert {(if_id, then_id, None), (if_id, else_id, None), (if_id, ret_id, None)} <= dom


def test_nested_if_with_early_returns() -> None:
    source = (
        "int f(int a, int b) {\n"
        "  if (a > 0) {\n"
        "    if (b > 0) return 1;\n"
        "    else return 2;\n"
        "  }\n"
        "  return 0;\n"
        "}\n"
    )
    graph = analyze_one(source)
    if_a = single_node(graph, "if (a > 0)")
    if_b = single_node(graph, "if (b > 0)")
    ret1 = single_node(graph, "return 1;")
    ret2 = single_node(graph, "return 2;")
    ret0 = single_node(graph, "return 0;")
    exit_id = "n6"

    assert set(edges_of_type(graph, "ast")) == {
        (if_a, if_b, "then"),
        (if_b, ret1, "then"),
        (if_b, ret2, "else"),
    }
    assert set(edges_of_type(graph, "control")) == {
        (if_a, if_b, None),
        (if_a, ret0, None),
        (if_b, ret1, None),
        (if_b, ret2, None),
    }
    cfg = _cfg_set(graph)
    assert (if_a, if_b, "true") in cfg
    assert (if_a, ret0, "false") in cfg
    assert (if_b, ret1, "true") in cfg
    assert (if_b, ret2, "false") in cfg
    for ret in (ret1, ret2, ret0):
        assert (ret, exit_id, "epsilon") in cfg
    # EXIT post-dominates everything and is the ipdom of both predicates.
    postdom = set(edges_of_type(graph, "postdom"))
    assert (exit_id, if_a, None) in postdom
    assert (exit_id, if_b, None) in postdom
    assert (exit_id, ret1, None) in postdom
    assert (exit_id, ret2, None) in postdom
    assert (exit_id, ret0, None) in postdom
    assert (if_a, "n0", None) in postdom


def test_while_loop_cfg_ast_and_control() -> None:
    source = (
        "int f(int n) {\n"
        "  while (n > 0) {\n"
        "    n--;\n"
        "  }\n"
        "  return n;\n"
        "}\n"
    )
    graph = analyze_one(source)
    loop_id = single_node(graph, "while (n > 0)")
    body_id = single_node(graph, "n--;")
    ret_id = single_node(graph, "return n;")
    assert set(edges_of_type(graph, "ast")) == {(loop_id, body_id, "body")}
    assert _cfg_set(graph) == {
        ("n0", loop_id, "epsilon"),
        (loop_id, body_id, "true"),
        (loop_id, ret_id, "false"),
        (body_id, loop_id, "epsilon"),
        (ret_id, "n4", "epsilon"),
    }
    # The loop predicate controls its body, but the exit is post-dominated.
    assert set(edges_of_type(graph, "control")) == {(loop_id, body_id, None)}
    # Loop body is dominated by the loop predicate and post-dominated by it.
    dom = set(edges_of_type(graph, "dom"))
    postdom = set(edges_of_type(graph, "postdom"))
    assert (loop_id, body_id, None) in dom
    assert (loop_id, body_id, None) in postdom


def test_while_break_and_continue_edges() -> None:
    source = (
        "int f(int x) {\n"
        "  while (x > 0) {\n"
        "    if (x == 2) continue;\n"
        "    if (x == 1) break;\n"
        "    x--;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)
    loop_id = single_node(graph, "while (x > 0)")
    if_cont = single_node(graph, "if (x == 2)")
    cont = single_node(graph, "continue;")
    if_break = single_node(graph, "if (x == 1)")
    brk = single_node(graph, "break;")
    dec = single_node(graph, "x--;")
    ret = single_node(graph, "return x;")
    cfg = _cfg_set(graph)
    assert (cont, loop_id, "epsilon") in cfg
    assert (dec, loop_id, "epsilon") in cfg
    assert (brk, ret, "epsilon") in cfg
    assert (if_break, brk, "true") in cfg
    assert (if_break, dec, "false") in cfg
    assert (if_cont, cont, "true") in cfg
    assert (if_cont, if_break, "false") in cfg
    assert (loop_id, ret, "false") in cfg
    # break and continue are unreachable-after-neighbours: x-- is not placed
    # after break/continue in the CFG.
    succ = cfg_succ(graph)
    assert succ[brk] == {(ret, "epsilon")}
    assert succ[cont] == {(loop_id, "epsilon")}


def test_do_while_condition_after_body() -> None:
    source = (
        "int f(int n) {\n"
        "  do {\n"
        "    n--;\n"
        "  } while (n > 0);\n"
        "  return n;\n"
        "}\n"
    )
    graph = analyze_one(source)
    texts = [node["text"] for node in graph["nodes"]]
    assert texts == [
        "ENTRY f",
        "n--;",
        "while (n > 0)",
        "return n;",
        "EXIT f",
    ]
    assert [node["kind"] for node in graph["nodes"]] == [
        "entry",
        "assignment",
        "loop",
        "return",
        "exit",
    ]
    body = single_node(graph, "n--;")
    cond = single_node(graph, "while (n > 0)")
    ret = single_node(graph, "return n;")
    assert ("n0", body, "epsilon") in _cfg_set(graph)
    assert (body, cond, "epsilon") in _cfg_set(graph)
    assert (cond, body, "true") in _cfg_set(graph)
    assert (cond, ret, "false") in _cfg_set(graph)
    assert (ret, "n4", "epsilon") in _cfg_set(graph)
    assert set(edges_of_type(graph, "ast")) == {
        (cond, body, "body"),
    }


def test_do_while_continue_goes_to_condition() -> None:
    source = (
        "int f(int n) {\n"
        "  do {\n"
        "    n--;\n"
        "    if (n == 5) continue;\n"
        "  } while (n > 0);\n"
        "  return n;\n"
        "}\n"
    )
    graph = analyze_one(source)
    body = single_node(graph, "n--;")
    cond_if = single_node(graph, "if (n == 5)")
    cont = single_node(graph, "continue;")
    cond = single_node(graph, "while (n > 0)")
    assert (cont, cond, "epsilon") in _cfg_set(graph)
    assert (body, cond_if, "epsilon") in _cfg_set(graph)
    assert (cond_if, cont, "true") in _cfg_set(graph)
    assert (cond_if, cond, "false") in _cfg_set(graph)


def test_for_loop_init_update_body_and_continue_break() -> None:
    source = (
        "int f(int n) {\n"
        "  for (int i = 0; i < n; i++) {\n"
        "    if (i == 2) continue;\n"
        "    if (i == 5) break;\n"
        "  }\n"
        "  return n;\n"
        "}\n"
    )
    graph = analyze_one(source)
    texts = [node["text"] for node in graph["nodes"]]
    assert texts == [
        "ENTRY f",
        "for (int i = 0; i < n; i++)",
        "int i = 0;",
        "i++",
        "if (i == 2)",
        "continue;",
        "if (i == 5)",
        "break;",
        "return n;",
        "EXIT f",
    ]
    loop = single_node(graph, "for (int i = 0; i < n; i++)")
    init = single_node(graph, "int i = 0;")
    update = single_node(graph, "i++")
    if_cont = single_node(graph, "if (i == 2)")
    cont = single_node(graph, "continue;")
    if_break = single_node(graph, "if (i == 5)")
    brk = single_node(graph, "break;")
    ret = single_node(graph, "return n;")

    ast = set(edges_of_type(graph, "ast"))
    assert (loop, init, "init") in ast
    assert (loop, update, "update") in ast
    assert (loop, if_cont, "body") in ast
    assert (loop, if_break, "body") in ast
    assert (if_cont, cont, "then") in ast
    assert (if_break, brk, "then") in ast

    cfg = _cfg_set(graph)
    assert ("n0", init, "epsilon") in cfg
    assert (init, loop, "epsilon") in cfg
    assert (loop, if_cont, "true") in cfg
    assert (loop, ret, "false") in cfg
    assert (if_cont, cont, "true") in cfg
    assert (if_cont, if_break, "false") in cfg
    assert (cont, update, "epsilon") in cfg
    assert (if_break, update, "false") in cfg
    assert (if_break, brk, "true") in cfg
    assert (brk, ret, "epsilon") in cfg
    assert (update, loop, "epsilon") in cfg


def test_for_with_expression_init_and_empty_body() -> None:
    source = (
        "int f(int i) {\n"
        "  for (i = 0; i < 2; i += 1) {\n"
        "    i = i;\n"
        "  }\n"
        "  return i;\n"
        "}\n"
    )
    graph = analyze_one(source)
    loop = single_node(graph, "for (i = 0; i < 2; i += 1)")
    init = single_node(graph, "i = 0")
    update = single_node(graph, "i += 1")
    body = single_node(graph, "i = i;")
    assert (init, update, body) == ("n2", "n3", "n4")
    ast = set(edges_of_type(graph, "ast"))
    assert (loop, init, "init") in ast
    assert (loop, update, "update") in ast
    assert (loop, body, "body") in ast
    cfg = _cfg_set(graph)
    assert (init, loop, "epsilon") in cfg
    assert (loop, body, "true") in cfg
    assert (body, update, "epsilon") in cfg
    assert (update, loop, "epsilon") in cfg

    # Empty body with an update: loop true-edge goes to update.
    empty_body_source = "int f(int x) {\n  for (x = 0; x < 2; x++) ;\n  return x;\n}\n"
    graph2 = analyze_one(empty_body_source)
    loop2 = single_node(graph2, "for (x = 0; x < 2; x++)")
    update2 = single_node(graph2, "x++")
    assert (loop2, update2, "true") in _cfg_set(graph2)
    assert (update2, loop2, "epsilon") in _cfg_set(graph2)
    assert set(edges_of_type(graph2, "ast")) == {
        (loop2, single_node(graph2, "x = 0"), "init"),
        (loop2, update2, "update"),
    }


def test_empty_for_with_break_and_self_loops() -> None:
    source = (
        "int f(void) {\n"
        "  for (;;) {\n"
        "    break;\n"
        "  }\n"
        "  return 1;\n"
        "}\n"
    )
    graph = analyze_one(source)
    loop = single_node(graph, "for (;;)")
    brk = single_node(graph, "break;")
    ret = single_node(graph, "return 1;")
    cfg = _cfg_set(graph)
    assert (loop, brk, "true") in cfg
    assert (brk, ret, "epsilon") in cfg
    # always-true condition has no false edge
    assert not any(src == loop and label == "false" for src, _dst, label in cfg)

    # A loop with an empty body and no update gets a documented self-loop.
    empty = analyze_one("int f(int x) {\n  while (x > 0) ;\n  return x;\n}\n")
    loop2 = single_node(empty, "while (x > 0)")
    ret2 = single_node(empty, "return x;")
    cfg2 = _cfg_set(empty)
    assert (loop2, loop2, "true") in cfg2
    assert (loop2, ret2, "false") in cfg2
    # No control node for the loop's self-loop body; the exit is post-dominated.
    assert edges_of_type(empty, "control") == []


def test_switch_break_fallthrough_and_default() -> None:
    source = (
        "int f(int x) {\n"
        "  switch (x) {\n"
        "    case 1:\n"
        "      x = 10;\n"
        "      break;\n"
        "    case 2:\n"
        "      x = 20;\n"
        "    default:\n"
        "      x = 30;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)
    texts = [node["text"] for node in graph["nodes"]]
    assert texts == [
        "ENTRY f",
        "switch (x)",
        "case 1:",
        "x = 10;",
        "break;",
        "case 2:",
        "x = 20;",
        "default:",
        "x = 30;",
        "return x;",
        "EXIT f",
    ]
    kinds = [node["kind"] for node in graph["nodes"]]
    assert kinds[2] == "block-other"
    assert kinds[5] == "block-other"
    assert kinds[7] == "block-other"
    assert kinds[1] == "switch"

    switch = "n1"
    case1, assign10, brk, case2, assign20, default_lbl, assign30, ret = (
        "n2",
        "n3",
        "n4",
        "n5",
        "n6",
        "n7",
        "n8",
        "n9",
    )
    cfg = _cfg_set(graph)
    assert (switch, case1, "true") in cfg
    assert (switch, case2, "true") in cfg
    assert (switch, default_lbl, "true") in cfg
    # fallthrough from case 2 into default
    assert (assign20, default_lbl, "epsilon") in cfg
    # break in case 1 leaves the switch
    assert (brk, ret, "epsilon") in cfg
    # default has no break: falls out to return
    assert (assign30, ret, "epsilon") in cfg
    assert (case1, assign10, "epsilon") in cfg
    assert (assign10, brk, "epsilon") in cfg
    assert (case2, assign20, "epsilon") in cfg
    assert (default_lbl, assign30, "epsilon") in cfg

    ast = set(edges_of_type(graph, "ast"))
    assert (switch, case1, "case") in ast
    assert (switch, case2, "case") in ast
    assert (switch, default_lbl, "case") in ast
    assert (case1, assign10, "body") in ast
    assert (case1, brk, "body") in ast
    assert (case2, assign20, "body") in ast
    assert (default_lbl, assign30, "body") in ast

    # Post-dominator frontier: switch controls every arm statement.
    control = set(edges_of_type(graph, "control"))
    for target in (case1, assign10, brk, case2, assign20, default_lbl, assign30):
        assert (switch, target, None) in control
    assert (switch, ret, None) not in control


def test_switch_without_default_has_false_exit_and_controls_arms() -> None:
    source = (
        "int f(int x) {\n"
        "  switch (x) {\n"
        "    case 1:\n"
        "      x = 2;\n"
        "      break;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)
    switch = single_node(graph, "switch (x)")
    case1 = single_node(graph, "case 1:")
    assign = single_node(graph, "x = 2;")
    brk = single_node(graph, "break;")
    ret = single_node(graph, "return x;")
    cfg = _cfg_set(graph)
    assert (switch, ret, "false") in cfg
    assert (brk, ret, "epsilon") in cfg
    control = set(edges_of_type(graph, "control"))
    assert {(switch, case1, None), (switch, assign, None), (switch, brk, None)} <= control
    assert (switch, ret, None) not in control


def test_switch_grouped_cases_share_body_via_fallthrough() -> None:
    source = (
        "int f(int x) {\n"
        "  switch (x) {\n"
        "    case 1:\n"
        "    case 2:\n"
        "      return 1;\n"
        "    default:\n"
        "      return 0;\n"
        "  }\n"
        "}\n"
    )
    graph = analyze_one(source)
    assert [node["text"] for node in graph["nodes"]] == [
        "ENTRY f",
        "switch (x)",
        "case 1:",
        "case 2:",
        "return 1;",
        "default:",
        "return 0;",
        "EXIT f",
    ]
    case1 = "n2"
    case2 = "n3"
    ret1 = "n4"
    default_lbl = "n5"
    ret0 = "n6"
    cfg = _cfg_set(graph)
    assert (case1, case2, "epsilon") in cfg
    assert (case2, ret1, "epsilon") in cfg
    assert (default_lbl, ret0, "epsilon") in cfg
    assert (ret1, "n7", "epsilon") in cfg
    assert (ret0, "n7", "epsilon") in cfg
    ast = set(edges_of_type(graph, "ast"))
    assert ("n1", case1, "case") in ast
    assert ("n1", case2, "case") in ast
    assert ("n1", default_lbl, "case") in ast
    # empty case 1 has no body statements; its label falls through to case 2
    assert not any(src == case1 and label == "body" for src, _dst, label in ast)


def test_switch_pre_first_case_statements_are_ignored() -> None:
    source = (
        "int f(int x) {\n"
        "  switch (x) {\n"
        "    x = 99;\n"
        "    case 1:\n"
        "      break;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)
    assert find_nodes(graph, "x = 99;") == []
    assert len(graph["nodes"]) == 6
    switch = single_node(graph, "switch (x)")
    case1 = single_node(graph, "case 1:")
    assert (switch, case1, "true") in _cfg_set(graph)


def test_empty_switch_falls_through_false() -> None:
    source = (
        "int f(int x) {\n"
        "  switch (x) {\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    graph = analyze_one(source)
    switch = single_node(graph, "switch (x)")
    ret = single_node(graph, "return x;")
    assert (switch, ret, "false") in _cfg_set(graph)
    assert edges_of_type(graph, "ast") == []
    assert edges_of_type(graph, "control") == []


def test_unreachable_statements_after_unconditional_transfer_omitted() -> None:
    return_graph = analyze_one(
        "int f(int x) {\n"
        "  return x;\n"
        "  x = 2;\n"
        "}\n"
    )
    assert find_nodes(return_graph, "x = 2;") == []
    assert [node["text"] for node in return_graph["nodes"]] == [
        "ENTRY f",
        "return x;",
        "EXIT f",
    ]

    break_graph = analyze_one(
        "int f(int x) {\n"
        "  while (x > 0) {\n"
        "    break;\n"
        "    x = 1;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    assert find_nodes(break_graph, "x = 1;") == []
    brk = single_node(break_graph, "break;")
    ret = single_node(break_graph, "return x;")
    assert (brk, ret, "epsilon") in _cfg_set(break_graph)

    continue_graph = analyze_one(
        "int f(int x) {\n"
        "  while (x > 0) {\n"
        "    continue;\n"
        "    x = 1;\n"
        "  }\n"
        "  return x;\n"
        "}\n"
    )
    assert find_nodes(continue_graph, "x = 1;") == []
    loop = single_node(continue_graph, "while (x > 0)")
    cont = single_node(continue_graph, "continue;")
    assert (cont, loop, "epsilon") in _cfg_set(continue_graph)


def test_unreachable_else_branch_after_return_is_omitted() -> None:
    source = (
        "int f(int x) {\n"
        "  if (x > 0) {\n"
        "    return 1;\n"
        "  } else {\n"
        "    return 2;\n"
        "  }\n"
        "  x = 3;\n"
        "}\n"
    )
    graph = analyze_one(source)
    assert find_nodes(graph, "x = 3;") == []
    ret1 = single_node(graph, "return 1;")
    ret2 = single_node(graph, "return 2;")
    exit_id = graph["nodes"][-1]["id"]
    cfg = _cfg_set(graph)
    assert (ret1, exit_id, "epsilon") in cfg
    assert (ret2, exit_id, "epsilon") in cfg


@pytest.mark.parametrize(
    "source",
    [
        "int f(void) {\n  while (1) { }\n}\n",
        "int f(void) {\n  for (;;) { }\n}\n",
        "int f(void) {\n  do { } while (1);\n}\n",
        "int f(int x) {\n  while (true) { x = 1; }\n}\n",
    ],
)
def test_guaranteed_infinite_loops_are_skipped(source: str) -> None:
    results = analyze_cpp_source(source)
    assert len(results) == 1
    result = results[0]
    assert result.function_name == "f"
    assert result.status == "skipped"
    assert result.graph is None
    assert [w.code for w in result.warnings] == ["UNSUPPORTED_CONSTRUCT"]
    message = result.warnings[0].message
    assert message == (
        "Unsupported construct: infinite loop (CFG cannot reach EXIT)"
    )


def test_infinite_loop_with_break_is_supported() -> None:
    source = (
        "int f(void) {\n"
        "  while (1) {\n"
        "    break;\n"
        "  }\n"
        "  return 1;\n"
        "}\n"
    )
    graph = analyze_one(source)
    loop = single_node(graph, "while (1)")
    brk = single_node(graph, "break;")
    ret = single_node(graph, "return 1;")
    cfg = _cfg_set(graph)
    assert (loop, brk, "true") in cfg
    assert (brk, ret, "epsilon") in cfg
    assert not any(src == loop and label == "false" for src, _dst, label in cfg)


def test_unconditional_return_inside_always_true_loop_skips_infinite() -> None:
    source = (
        "int f(int x) {\n"
        "  while (1) {\n"
        "    return x;\n"
        "  }\n"
        "}\n"
    )
    results = analyze_cpp_source(source)
    assert len(results) == 1
    result = results[0]
    # EXIT is reachable through return, so the function is representable.
    assert result.status == "ok"
    assert result.graph is not None
    assert_graph_invariants(result.graph)
    loop = single_node(result.graph, "while (1)")
    ret = single_node(result.graph, "return x;")
    assert (loop, ret, "true") in _cfg_set(result.graph)


@pytest.mark.parametrize(
    ("source", "language", "expected"),
    [
        (
            "int f(int x) {\n  if (x) goto out;\n  out: return x;\n}\n",
            "c",
            "goto",
        ),
        (
            "int f(int x) {\n  __asm__(\"nop\");\n  return x;\n}\n",
            "c",
            "inline assembly",
        ),
        (
            "int f(int x) {\n  try { return x; } catch (...) { return 0; }\n}\n",
            "cpp",
            "exception handling (try/catch)",
        ),
        (
            "int f(int x) {\n  throw x;\n}\n",
            "cpp",
            "exception handling (throw)",
        ),
        (
            "int f(int x) {\n  auto g = [](int y) { return y; };\n  return g(x);\n}\n",
            "cpp",
            "lambda expression",
        ),
        (
            "int f(void) {\n  int a[2] = {1, 2};\n  int s = 0;\n"
            "  for (int v : a) { s += v; }\n  return s;\n}\n",
            "cpp",
            "range-based for loop",
        ),
        (
            "template <typename T> T f(T x) { return x; }\n",
            "cpp",
            "template",
        ),
        (
            "int f(int x) {\n#ifdef ENABLE\n  return 1;\n#else\n  return 2;\n#endif\n}\n",
            "c",
            "preprocessor conditional",
        ),
        (
            "int f(void) {\n  if (setjmp(env)) return 1;\n  return 0;\n}\n",
            "c",
            "setjmp/longjmp",
        ),
        (
            "int f(int x) {\n  if (longjmp(env, x)) return 1;\n  return 0;\n}\n",
            "c",
            "setjmp/longjmp",
        ),
        (
            "int f(int x) {\n  break;\n  return x;\n}\n",
            "c",
            "break/continue outside loop or switch",
        ),
        (
            "int f(int x) {\n  continue;\n  return x;\n}\n",
            "c",
            "break/continue outside loop or switch",
        ),
        (
            "int f(void) {\n  if (int x = 1) return x;\n  return 0;\n}\n",
            "cpp",
            "declaration in condition",
        ),
        (
            "struct S { int x; S() : x(0) {} };\n",
            "cpp",
            "constructor initializer list",
        ),
    ],
)
def test_unsupported_constructs_are_skipped_and_named(
    source: str, language: str, expected: str
) -> None:
    results = analyze_cpp_source(source, language=language)
    assert len(results) == 1
    result = results[0]
    assert result.status == "skipped"
    assert result.graph is None
    assert [w.code for w in result.warnings] == ["UNSUPPORTED_CONSTRUCT"]
    message = result.warnings[0].message
    assert message.startswith("Unsupported construct: ")
    assert expected in message
    # Source text is never copied into warnings.
    if language == "cpp" and expected == "exception handling (throw)":
        assert "throw x" not in message
