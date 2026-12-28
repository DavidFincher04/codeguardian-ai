"""CAG builder facade (W5).

Contract: docs/workstreams.md §2.5 and docs/contracts/analyzers-and-ml.md.
``analyze_cpp_files`` never raises for malformed or unsupported source; every
function result is ``ok``, ``skipped`` or ``failed`` with safe warnings.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from .builder import build_function_graph
from .constants import (
    CAG_BUILDER_VERSION,
    CAG_DEFAULT_MODE,
    CAG_SCHEMA_VERSION,
    EDGE_TYPES,
    MAX_EDGES,
    MAX_NODES,
)
from .errors import (
    ConstructionFailed,
    EdgeLimitExceeded,
    NodeLimitExceeded,
    UnsupportedConstruct,
)
from .extract import extract_functions
from .validate import validate_graph

__all__ = [
    "CAG_BUILDER_VERSION",
    "CAG_DEFAULT_MODE",
    "CAG_SCHEMA_VERSION",
    "CagFile",
    "CagFunctionResult",
    "CagWarning",
    "MAX_EDGES",
    "MAX_NODES",
    "analyze_cpp_files",
    "analyze_cpp_source",
]


@dataclass(frozen=True)
class CagFile:
    file_id: str
    filename: str
    language: str
    content: str


@dataclass(frozen=True)
class CagWarning:
    code: str
    message: str


@dataclass
class CagFunctionResult:
    file_id: str
    filename: str
    function_name: str
    start_line: int
    end_line: int
    status: str  # "ok" | "skipped" | "failed"
    graph: dict[str, Any] | None
    warnings: list[CagWarning] = field(default_factory=list)


_SUPPORTED_LANGUAGES = {"c", "cpp", "c++"}


def _normalize_mode(mode: str | None) -> str:
    if mode is None:
        return CAG_DEFAULT_MODE
    if mode not in ("full", "lite"):
        raise ValueError(f"unsupported CAG mode: {mode!r}")
    return mode


def _warning(code: str, message: str) -> CagWarning:
    return CagWarning(code=code, message=message)


def _parse_failure_result(
    file: CagFile, failure_line: int, line_count: int
) -> CagFunctionResult:
    return CagFunctionResult(
        file_id=file.file_id,
        filename=file.filename,
        function_name="<file>",
        start_line=1,
        end_line=max(1, line_count),
        status="skipped",
        graph=None,
        warnings=[
            _warning(
                "PARSE_FAILED",
                f"Could not parse source near line {failure_line}",
            )
        ],
    )


def _result_for_function(
    *,
    file: CagFile,
    name: str,
    start_line: int,
    end_line: int,
    status: str,
    graph: dict[str, Any] | None,
    warnings: list[CagWarning] | None = None,
) -> CagFunctionResult:
    return CagFunctionResult(
        file_id=file.file_id,
        filename=file.filename,
        function_name=name,
        start_line=start_line,
        end_line=end_line,
        status=status,
        graph=graph,
        warnings=list(warnings or ()),
    )


def analyze_cpp_files(
    files: Sequence[CagFile],
    max_functions: int | None = None,
    *,
    mode: str | None = None,
) -> list[CagFunctionResult]:
    """Analyze C/C++ files and build deterministic per-function CAG graphs.

    Non-C/C++ files and files with no function definitions produce no results.
    File-level parse failures produce one ``skipped`` result with code
    ``PARSE_FAILED``. Results are ordered by
    ``(filename, start_line, function_name, file_id)``.
    """
    selected_mode = _normalize_mode(mode)
    if max_functions is None:
        cap: int | None = None
    else:
        cap = max(0, int(max_functions))

    # Deferred entries keep deterministic ordering while allowing one shared
    # ``max_functions`` budget across all files.
    pending: list[tuple[tuple[Any, ...], CagFile, dict[str, Any]]] = []

    for file in files:
        if not isinstance(file, CagFile):
            continue
        if (file.language or "").strip().lower() not in _SUPPORTED_LANGUAGES:
            continue
        content = file.content or ""
        if not content.strip():
            continue
        functions, source, failure = extract_functions(content)
        if failure is not None:
            pending.append(
                (
                    (file.filename, 1, "<file>", file.file_id, 0, 0),
                    file,
                    {
                        "kind": "parse_failure",
                        "failure": failure,
                    },
                )
            )
            continue
        for order, fn in enumerate(functions):
            pending.append(
                (
                    (
                        file.filename,
                        fn.start_line,
                        fn.name,
                        file.file_id,
                        fn.end_line,
                        order,
                    ),
                    file,
                    {
                        "kind": "function",
                        "function": fn,
                        "source": source,
                    },
                )
            )

    pending.sort(key=lambda item: item[0])

    results: list[CagFunctionResult] = []
    ok_count = 0

    for _sort_key, file, payload in pending:
        if payload["kind"] == "parse_failure":
            failure = payload["failure"]
            results.append(
                _parse_failure_result(file, failure.line, failure.line_count)
            )
            continue

        fn = payload["function"]
        source = payload["source"]

        if cap is not None and ok_count >= cap:
            results.append(
                _result_for_function(
                    file=file,
                    name=fn.name,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    status="skipped",
                    graph=None,
                    warnings=[
                        _warning(
                            "FUNCTION_LIMIT",
                            f"Function limit reached (max {cap}); function skipped",
                        )
                    ],
                )
            )
            continue

        if fn.pre_unsupported:
            results.append(
                _result_for_function(
                    file=file,
                    name=fn.name,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    status="skipped",
                    graph=None,
                    warnings=[
                        _warning(
                            "UNSUPPORTED_CONSTRUCT",
                            f"Unsupported construct: {fn.pre_unsupported}",
                        )
                    ],
                )
            )
            continue

        if fn.body is None:
            results.append(
                _result_for_function(
                    file=file,
                    name=fn.name,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    status="skipped",
                    graph=None,
                    warnings=[
                        _warning(
                            "NO_FUNCTION_BODY",
                            "Function definition has no body",
                        )
                    ],
                )
            )
            continue

        try:
            graph = build_function_graph(
                source=source,
                definition=fn.definition,
                body=fn.body,
                function_name=fn.name,
                start_line=fn.start_line,
                end_line=fn.end_line,
                mode=selected_mode,
            )
            validate_graph(graph)
        except UnsupportedConstruct as exc:
            message = f"Unsupported construct: {exc.construct}"
            if exc.detail:
                message = f"{message} ({exc.detail})"
            results.append(
                _result_for_function(
                    file=file,
                    name=fn.name,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    status="skipped",
                    graph=None,
                    warnings=[_warning("UNSUPPORTED_CONSTRUCT", message)],
                )
            )
            continue
        except NodeLimitExceeded:
            results.append(
                _result_for_function(
                    file=file,
                    name=fn.name,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    status="skipped",
                    graph=None,
                    warnings=[
                        _warning(
                            "NODE_LIMIT",
                            f"Graph exceeds node limit (max {MAX_NODES}); function skipped",
                        )
                    ],
                )
            )
            continue
        except EdgeLimitExceeded:
            results.append(
                _result_for_function(
                    file=file,
                    name=fn.name,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    status="skipped",
                    graph=None,
                    warnings=[
                        _warning(
                            "EDGE_LIMIT",
                            f"Graph exceeds edge limit (max {MAX_EDGES}); function skipped",
                        )
                    ],
                )
            )
            continue
        except (ConstructionFailed, RecursionError):
            results.append(
                _result_for_function(
                    file=file,
                    name=fn.name,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    status="failed",
                    graph=None,
                    warnings=[
                        _warning(
                            "CONSTRUCTION_FAILED",
                            "Graph construction failed for this function",
                        )
                    ],
                )
            )
            continue
        except Exception:  # pragma: no cover - defensive catch-all
            results.append(
                _result_for_function(
                    file=file,
                    name=fn.name,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    status="failed",
                    graph=None,
                    warnings=[
                        _warning(
                            "CONSTRUCTION_FAILED",
                            "Graph construction failed for this function",
                        )
                    ],
                )
            )
            continue

        ok_count += 1
        results.append(
            _result_for_function(
                file=file,
                name=fn.name,
                start_line=fn.start_line,
                end_line=fn.end_line,
                status="ok",
                graph=graph,
            )
        )

    return results


def analyze_cpp_source(
    content: str,
    *,
    filename: str = "<source>",
    language: str = "c",
    file_id: str = "source",
    max_functions: int | None = None,
    mode: str | None = None,
) -> list[CagFunctionResult]:
    """Convenience helper to analyze a single in-memory C/C++ source string."""
    return analyze_cpp_files(
        [
            CagFile(
                file_id=file_id,
                filename=filename,
                language=language,
                content=content,
            )
        ],
        max_functions=max_functions,
        mode=mode,
    )
