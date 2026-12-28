"""CAG builder facade (W0 placeholder; owner W5 replaces the internals).

Contract: docs/workstreams.md §2.5. ``analyze_cpp_files`` must never raise for
malformed or unsupported source; the placeholder builds no graphs yet.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

CAG_SCHEMA_VERSION = "cag-json-1"
CAG_DEFAULT_MODE = "full"
CAG_BUILDER_VERSION = "0.0.0"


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


def analyze_cpp_files(
    files: Sequence[CagFile], max_functions: int | None = None
) -> list[CagFunctionResult]:
    """Placeholder: no functions are extracted or graphed until W5 lands."""
    del files, max_functions
    return []


__all__ = [
    "CAG_BUILDER_VERSION",
    "CAG_DEFAULT_MODE",
    "CAG_SCHEMA_VERSION",
    "CagFile",
    "CagFunctionResult",
    "CagWarning",
    "analyze_cpp_files",
]
