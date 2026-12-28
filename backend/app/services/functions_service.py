"""Functions and graph listing service (owner W7)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import FunctionAnalysis, Scan, ScanFile
from app.schemas import (
    CagGraph,
    Diagnostic,
    FunctionGraph,
    FunctionList,
    FunctionStatus,
    FunctionSummary,
    RiskBand,
    TopNode,
)


def _top_nodes(raw: Any) -> list[TopNode]:
    if not isinstance(raw, list):
        return []
    return [TopNode.model_validate(item) for item in raw]


def _diagnostics(raw: Any) -> list[Diagnostic]:
    if not isinstance(raw, list):
        return []
    return [Diagnostic.model_validate(item) for item in raw]


def _summary_from_values(
    *,
    id: Any,
    scan_id: Any,
    file_id: Any,
    filename: str,
    function_name: str,
    start_line: int,
    end_line: int,
    status: Any,
    risk_probability: float | None,
    risk_band: Any,
    top_nodes: Any,
    diagnostics: Any,
    model_version: str | None,
) -> FunctionSummary:
    status_value = status.value if hasattr(status, "value") else status
    band_value = risk_band.value if hasattr(risk_band, "value") else risk_band
    return FunctionSummary(
        id=str(id),
        scan_id=str(scan_id),
        file_id=str(file_id),
        filename=filename,
        function_name=function_name,
        start_line=start_line,
        end_line=end_line,
        status=FunctionStatus(status_value),
        risk_probability=risk_probability,
        risk_band=RiskBand(band_value) if band_value is not None else None,
        top_nodes=_top_nodes(top_nodes),
        diagnostics=_diagnostics(diagnostics),
        model_version=model_version,
    )


def _summary_from_row(row: Any) -> FunctionSummary:
    return _summary_from_values(
        id=row.id,
        scan_id=row.scan_id,
        file_id=row.file_id,
        filename=row.filename,
        function_name=row.function_name,
        start_line=row.start_line,
        end_line=row.end_line,
        status=row.status,
        risk_probability=row.risk_probability,
        risk_band=row.risk_band,
        top_nodes=row.top_nodes,
        diagnostics=row.diagnostics,
        model_version=row.model_version,
    )


def list_functions(db: Session, scan: Scan) -> FunctionList:
    """List all functions for a scan without loading the graph JSON column."""
    rows = db.execute(
        select(
            FunctionAnalysis.id,
            FunctionAnalysis.scan_id,
            FunctionAnalysis.file_id,
            ScanFile.filename,
            FunctionAnalysis.function_name,
            FunctionAnalysis.start_line,
            FunctionAnalysis.end_line,
            FunctionAnalysis.status,
            FunctionAnalysis.risk_probability,
            FunctionAnalysis.risk_band,
            FunctionAnalysis.top_nodes,
            FunctionAnalysis.diagnostics,
            FunctionAnalysis.model_version,
        )
        .join(ScanFile, FunctionAnalysis.file_id == ScanFile.id)
        .where(FunctionAnalysis.scan_id == scan.id)
        .order_by(
            FunctionAnalysis.start_line.asc(),
            ScanFile.filename.asc(),
            FunctionAnalysis.id.asc(),
        )
    ).all()
    items = [_summary_from_row(row) for row in rows]
    return FunctionList(items=items, total=len(items))


def get_function_graph(
    db: Session, scan: Scan, function_id: str
) -> FunctionGraph:
    """Return one function and its stored CAG graph (or ``None``)."""
    try:
        parsed_id = uuid.UUID(str(function_id))
    except (ValueError, AttributeError, TypeError) as exc:
        raise AppError("NOT_FOUND", "Function not found", 404) from exc

    row = db.execute(
        select(FunctionAnalysis, ScanFile.filename)
        .join(ScanFile, FunctionAnalysis.file_id == ScanFile.id)
        .where(
            FunctionAnalysis.id == parsed_id,
            FunctionAnalysis.scan_id == scan.id,
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", "Function not found", 404)

    fn, filename = row
    summary = _summary_from_values(
        id=fn.id,
        scan_id=fn.scan_id,
        file_id=fn.file_id,
        filename=filename,
        function_name=fn.function_name,
        start_line=fn.start_line,
        end_line=fn.end_line,
        status=fn.status,
        risk_probability=fn.risk_probability,
        risk_band=fn.risk_band,
        top_nodes=fn.top_nodes,
        diagnostics=fn.diagnostics,
        model_version=fn.model_version,
    )
    graph = CagGraph.model_validate(fn.graph) if fn.graph is not None else None
    return FunctionGraph(function=summary, graph=graph)


__all__ = ["get_function_graph", "list_functions"]
