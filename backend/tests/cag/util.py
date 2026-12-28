"""Small helpers shared by W5 CAG tests."""

from __future__ import annotations

from typing import Any

from app.analysis.cag import CagFunctionResult, analyze_cpp_source
from tests.cag.invariants import assert_graph_invariants


def analyze_one(
    source: str,
    *,
    language: str = "c",
    mode: str | None = None,
) -> dict[str, Any]:
    results = analyze_cpp_source(source, language=language, mode=mode)
    assert len(results) == 1, f"expected one function result, got {results}"
    result = results[0]
    assert result.status == "ok", (
        f"function {result.function_name} not ok: {result.status} "
        f"{[w.code for w in result.warnings]} {[w.message for w in result.warnings]}"
    )
    assert result.graph is not None
    assert_graph_invariants(result.graph)
    return result.graph


def analyze_all(
    source: str,
    *,
    language: str = "c",
    mode: str | None = None,
    max_functions: int | None = None,
) -> list[CagFunctionResult]:
    return analyze_cpp_source(
        source,
        language=language,
        mode=mode,
        max_functions=max_functions,
    )


def warning_codes(result: CagFunctionResult) -> list[str]:
    return [warning.code for warning in result.warnings]
