"""Helpers for normalising stored scan summaries into frozen schemas (W7)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError

from app.schemas import (
    FindingSource,
    GraphMode,
    Language,
    RiskBand,
    ScanSummary,
    Severity,
)


def zero_summary_dict(graph_mode: GraphMode = GraphMode.lite) -> dict[str, Any]:
    """Return a complete zero-filled ``ScanSummary`` payload."""
    return {
        "files_total": 0,
        "files_scanned": 0,
        "files_skipped": 0,
        "findings_total": 0,
        "findings_by_severity": {severity.value: 0 for severity in Severity},
        "findings_by_source": {source.value: 0 for source in FindingSource},
        "findings_by_language": {},
        "top_cwes": [],
        "functions_total": 0,
        "functions_scored": 0,
        "functions_skipped": 0,
        "functions_failed": 0,
        "functions_by_band": {band.value: 0 for band in RiskBand},
        "findings_capped": False,
        "graph_mode": graph_mode.value,
        "diagnostics": [],
    }


_MAP_FIELDS = ("findings_by_severity", "findings_by_source", "functions_by_band")


def build_scan_summary(raw: Mapping[str, Any] | None) -> ScanSummary:
    """Zero-fill and validate a stored (possibly partial) scan summary.

    Missing or malformed summaries fall back to a complete zero-filled summary
    whose ``graph_mode`` is ``"lite"`` (the conservative fallback when the
    stored summary does not record a valid mode).
    """
    base = zero_summary_dict()
    if not isinstance(raw, Mapping):
        return ScanSummary.model_validate(base)

    merged: dict[str, Any] = dict(base)
    for key in base:
        if key in raw:
            merged[key] = raw[key]

    for field in _MAP_FIELDS:
        incoming = raw.get(field)
        if isinstance(incoming, Mapping):
            nested = dict(base[field])
            nested.update(incoming)
            merged[field] = nested

    if merged.get("graph_mode") not in {mode.value for mode in GraphMode}:
        merged["graph_mode"] = GraphMode.lite.value

    try:
        return ScanSummary.model_validate(merged)
    except ValidationError:
        return ScanSummary.model_validate(base)


def coerce_language(value: Any) -> Language:
    """Convert a stored language string (or enum) to the frozen schema enum."""
    if isinstance(value, Language):
        return value
    return Language(str(value))


__all__ = ["build_scan_summary", "coerce_language", "zero_summary_dict"]
