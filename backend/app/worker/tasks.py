"""Scan processing pipeline (owner W3).

Contract: ``docs/workstreams.md`` A2.3 and W3 task 5.  ``process_scan`` is
called by the in-process worker after a scan id is dequeued.  It drives one
scan through detecting, SAST, CAG, scoring and summarizing, persists every
intermediate result, and always leaves the scan in a terminal status.
"""

from __future__ import annotations

import copy
import logging
import shutil
import tempfile
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.analysis.cag import CAG_DEFAULT_MODE, CagFile, analyze_cpp_files
from app.analysis.sast import SourceFile, run_sast
from app.core.config import settings
from app.db import SessionLocal
from app.models import (
    Confidence,
    Finding,
    FindingSource,
    FunctionAnalysis,
    FunctionStatus,
    RiskBand,
    Scan,
    ScanFile,
    ScanStatus,
    Severity,
)
from app.services.summary_service import (
    compute_summary,
    make_diagnostic,
    normalize_summary,
)

logger = logging.getLogger("app.worker.tasks")

MAX_TOP_NODES = 10
ERROR_NO_OUTPUT = "Scan failed: no analysis layer produced usable output."
ERROR_INTERNAL = "Scan failed due to an internal pipeline error."

_CAG_LANGUAGES = {"c", "cpp"}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _enum_text(value: Any) -> str:
    raw = getattr(value, "value", value)
    return _text(raw).strip().lower()


def _coerce_confidence(value: Any) -> Confidence | None:
    if value is None:
        return None
    text = _text(value).strip().lower()
    if not text:
        return None
    try:
        return Confidence(text)
    except ValueError:
        return None


def _append_diagnostic(
    existing: Any, diagnostic: dict[str, Any]
) -> list[dict[str, Any]]:
    items = list(existing) if isinstance(existing, list) else []
    items.append(diagnostic)
    return items


def _resolve_file(
    *,
    raw_file_id: Any,
    raw_filename: Any,
    file_id_by_str: Mapping[str, uuid.UUID],
    file_id_by_name: Mapping[str, uuid.UUID],
    file_name_by_id: Mapping[str, str],
) -> tuple[uuid.UUID, str] | None:
    """Map an adapter-reported file reference back to a persisted scan file."""
    if raw_file_id is not None:
        resolved = file_id_by_str.get(str(raw_file_id))
        if resolved is not None:
            return resolved, file_name_by_id.get(str(resolved), "")
    for candidate in (raw_filename,):
        if not isinstance(candidate, str) or not candidate:
            continue
        resolved = file_id_by_name.get(candidate)
        if resolved is None:
            basename = candidate.replace("\\", "/").rsplit("/", 1)[-1]
            resolved = file_id_by_name.get(basename)
        if resolved is not None:
            return resolved, file_name_by_id.get(str(resolved), candidate)
    return None


# ---------------------------------------------------------------------------
# SAST stage
# ---------------------------------------------------------------------------


def _sast_diagnostic(raw: Any) -> dict[str, Any]:
    return make_diagnostic(
        _text(getattr(raw, "code", "SAST_DIAGNOSTIC")),
        _text(getattr(raw, "message", "")),
        severity=_text(getattr(raw, "severity", "warning")),
        stage="sast",
        file_id=getattr(raw, "file_id", None),
        filename=getattr(raw, "filename", None),
        details=getattr(raw, "details", None),
    )


def _collect_sast_diagnostics(
    outcome_diagnostics: Sequence[Any],
    tools: Mapping[str, Any],
) -> list[dict[str, Any]]:
    diagnostics = [_sast_diagnostic(item) for item in outcome_diagnostics]
    referenced_tools: set[str] = set()
    for item in outcome_diagnostics:
        details = getattr(item, "details", None)
        if isinstance(details, Mapping):
            tool = details.get("tool")
            if isinstance(tool, str):
                referenced_tools.add(tool)
    for name, tool in tools.items():
        if bool(getattr(tool, "ok", False)):
            continue
        if name in referenced_tools:
            continue
        diagnostics.append(
            make_diagnostic(
                "TOOL_FAILED",
                f"{name} did not complete successfully.",
                severity="error",
                stage="sast",
                details={"tool": name},
            )
        )
    return diagnostics


def _store_findings(
    session: Session,
    scan_id: uuid.UUID,
    raw_findings: Sequence[Any],
    *,
    file_id_by_str: Mapping[str, uuid.UUID],
    file_id_by_name: Mapping[str, uuid.UUID],
    file_name_by_id: Mapping[str, str],
) -> list[dict[str, Any]]:
    diagnostics: list[dict[str, Any]] = []
    for raw in raw_findings:
        metadata = getattr(raw, "metadata", None)
        metadata_dict = dict(metadata) if isinstance(metadata, Mapping) else {}
        resolved = _resolve_file(
            raw_file_id=metadata_dict.get("file_id"),
            raw_filename=metadata_dict.get("filename") or metadata_dict.get("path"),
            file_id_by_str=file_id_by_str,
            file_id_by_name=file_id_by_name,
            file_name_by_id=file_name_by_id,
        )
        if resolved is None:
            diagnostics.append(
                make_diagnostic(
                    "FINDING_FILE_UNKNOWN",
                    "A finding referenced a file that is not part of this scan.",
                    severity="warning",
                    stage="sast",
                    details={"rule_id": _text(getattr(raw, "rule_id", ""))},
                )
            )
            continue
        file_uuid, filename = resolved
        try:
            source = FindingSource(_enum_text(getattr(raw, "source", "")))
            severity = Severity(_enum_text(getattr(raw, "severity", "")))
        except ValueError:
            diagnostics.append(
                make_diagnostic(
                    "SAST_FINDING_INVALID",
                    "A finding had an unrecognized source or severity and was skipped.",
                    severity="warning",
                    stage="sast",
                    file_id=str(file_uuid),
                    filename=filename,
                    details={"rule_id": _text(getattr(raw, "rule_id", ""))},
                )
            )
            continue
        session.add(
            Finding(
                id=uuid.uuid4(),
                scan_id=scan_id,
                file_id=file_uuid,
                source=source,
                rule_id=_text(getattr(raw, "rule_id", "")),
                title=_text(getattr(raw, "title", "")),
                message=_text(getattr(raw, "message", "")),
                explanation=_text(getattr(raw, "explanation", "")),
                remediation=_text(getattr(raw, "remediation", "")),
                cwe=getattr(raw, "cwe", None),
                severity=severity,
                confidence=_coerce_confidence(getattr(raw, "confidence", None)),
                start_line=getattr(raw, "start_line", None),
                end_line=getattr(raw, "end_line", None),
                start_col=getattr(raw, "start_col", None),
                end_col=getattr(raw, "end_col", None),
                evidence=getattr(raw, "evidence", None),
                metadata_=metadata_dict,
            )
        )
    return diagnostics


# ---------------------------------------------------------------------------
# CAG stage
# ---------------------------------------------------------------------------


def _warning_diagnostic(
    *,
    code: str,
    message: str,
    file_id: str,
    filename: str,
    function_name: str,
    severity: str = "warning",
) -> dict[str, Any]:
    return make_diagnostic(
        code,
        message,
        severity=severity,
        stage="cag",
        file_id=file_id,
        filename=filename,
        function_name=function_name,
    )


def _store_function_results(
    session: Session,
    scan_id: uuid.UUID,
    results: Sequence[Any],
    *,
    file_id_by_str: Mapping[str, uuid.UUID],
    file_id_by_name: Mapping[str, uuid.UUID],
    file_name_by_id: Mapping[str, str],
) -> list[uuid.UUID]:
    pending_ids: list[uuid.UUID] = []
    for result in results:
        function_name = _text(getattr(result, "function_name", "<function>"))
        resolved = _resolve_file(
            raw_file_id=getattr(result, "file_id", None),
            raw_filename=getattr(result, "filename", None),
            file_id_by_str=file_id_by_str,
            file_id_by_name=file_id_by_name,
            file_name_by_id=file_name_by_id,
        )
        if resolved is None:
            logger.warning(
                "cag_result_file_unknown scan_id=%s function=%s",
                scan_id,
                function_name,
            )
            continue
        file_uuid, filename = resolved

        diagnostics = [
            _warning_diagnostic(
                code=_text(getattr(warning, "code", "CAG_WARNING")),
                message=_text(getattr(warning, "message", "")),
                file_id=str(file_uuid),
                filename=filename,
                function_name=function_name,
            )
            for warning in (getattr(result, "warnings", None) or ())
        ]

        raw_status = _enum_text(getattr(result, "status", ""))
        raw_graph = getattr(result, "graph", None)
        graph: dict[str, Any] | None = None
        if raw_status == "ok" and isinstance(raw_graph, dict):
            graph = copy.deepcopy(raw_graph)
        elif raw_status == "ok":
            raw_status = "failed"

        if raw_status == "ok":
            row_status = FunctionStatus.skipped  # pending scoring
            row_id = uuid.uuid4()
            pending_ids.append(row_id)
        elif raw_status == "failed":
            row_status = FunctionStatus.failed
            row_id = uuid.uuid4()
            if not diagnostics:
                diagnostics.append(
                    _warning_diagnostic(
                        code="CONSTRUCTION_FAILED",
                        message="Graph construction failed for this function",
                        file_id=str(file_uuid),
                        filename=filename,
                        function_name=function_name,
                    )
                )
        else:
            row_status = FunctionStatus.skipped
            row_id = uuid.uuid4()
            if not diagnostics:
                diagnostics.append(
                    _warning_diagnostic(
                        code="CAG_SKIPPED",
                        message="Function was skipped by the graph builder.",
                        file_id=str(file_uuid),
                        filename=filename,
                        function_name=function_name,
                    )
                )

        session.add(
            FunctionAnalysis(
                id=row_id,
                scan_id=scan_id,
                file_id=file_uuid,
                function_name=function_name,
                start_line=int(getattr(result, "start_line", 1) or 1),
                end_line=int(
                    getattr(result, "end_line", getattr(result, "start_line", 1)) or 1
                ),
                status=row_status,
                risk_probability=None,
                risk_band=None,
                graph=graph,
                top_nodes=[],
                diagnostics=diagnostics,
                model_version=None,
            )
        )
    return pending_ids


# ---------------------------------------------------------------------------
# Scoring stage
# ---------------------------------------------------------------------------


def _graph_with_null_attention(graph: Any) -> Any:
    if not isinstance(graph, dict):
        return graph
    updated = copy.deepcopy(graph)
    nodes = updated.get("nodes")
    if isinstance(nodes, list):
        for node in nodes:
            if isinstance(node, dict):
                node["attention"] = None
    return updated


def _mark_scoring_failed(
    row: FunctionAnalysis,
    *,
    message: str,
    filename: str | None,
    clear_graph: bool = True,
) -> None:
    row.status = FunctionStatus.failed
    row.risk_probability = None
    row.risk_band = None
    row.top_nodes = []
    row.model_version = None
    if clear_graph:
        row.graph = None
    diagnostic = make_diagnostic(
        "SCORE_FAILED",
        message,
        severity="error",
        stage="scoring",
        file_id=str(row.file_id),
        filename=filename,
        function_name=row.function_name,
    )
    row.diagnostics = _append_diagnostic(row.diagnostics, diagnostic)


def _apply_score(row: FunctionAnalysis, score: Any) -> None:
    attention_raw = getattr(score, "attention", None)
    attention: Mapping[str, Any] = (
        attention_raw if isinstance(attention_raw, Mapping) else {}
    )
    graph = copy.deepcopy(row.graph) if isinstance(row.graph, dict) else None
    top_candidates: list[tuple[float, str, Mapping[str, Any]]] = []
    if isinstance(graph, dict):
        nodes = graph.get("nodes")
        if isinstance(nodes, list):
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                node_id = _text(node.get("id", ""))
                raw_weight = attention.get(node_id)
                weight: float | None = None
                if isinstance(raw_weight, (int, float)) and not isinstance(
                    raw_weight, bool
                ):
                    weight = float(raw_weight)
                node["attention"] = weight
                if weight is not None and node_id:
                    top_candidates.append((weight, node_id, node))
    top_candidates.sort(key=lambda item: (-item[0], item[1]))
    top_nodes: list[dict[str, Any]] = []
    for weight, node_id, node in top_candidates[:MAX_TOP_NODES]:
        kind = node.get("kind")
        text = node.get("text")
        if not isinstance(kind, str) or not isinstance(text, str):
            continue
        top_nodes.append(
            {
                "node_id": node_id,
                "attention": weight,
                "kind": kind,
                "text": text,
                "start_line": node.get("start_line"),
                "end_line": node.get("end_line"),
            }
        )
    risk_band = RiskBand(_enum_text(getattr(score, "risk_band", "")))
    model_version = getattr(score, "model_version", None)
    row.graph = graph
    row.top_nodes = top_nodes
    row.risk_probability = float(getattr(score, "risk_probability"))
    row.risk_band = risk_band
    row.model_version = (
        None if model_version is None else _text(model_version)
    )
    row.status = FunctionStatus.scored


def _mark_model_unavailable(
    rows: Sequence[FunctionAnalysis],
    scan_diagnostics: list[dict[str, Any]],
    exc: Exception,
) -> None:
    reason = _text(exc)
    scan_diagnostics.append(
        make_diagnostic(
            "MODEL_UNAVAILABLE",
            "Risk scoring model is unavailable; function graphs were built but not scored.",
            severity="warning",
            stage="scoring",
            details={"reason": reason} if reason else None,
        )
    )
    for row in rows:
        row.status = FunctionStatus.skipped
        row.risk_probability = None
        row.risk_band = None
        row.top_nodes = []
        row.model_version = None
        row.graph = _graph_with_null_attention(row.graph)


def load_scorer(artifact_dir: Path) -> Any:
    """Lazily resolve the ML scorer so SAST-only scans never import PyTorch."""
    from app.analysis.ml import load_scorer as _load_scorer

    return _load_scorer(artifact_dir)


def _score_functions(
    session: Session,
    scan: Scan,
    pending_ids: Sequence[uuid.UUID],
    scan_diagnostics: list[dict[str, Any]],
    *,
    file_name_by_id: Mapping[str, str],
) -> None:
    from app.analysis.ml import GraphInput, ModelUnavailable

    loaded = (
        session.execute(
            select(FunctionAnalysis).where(FunctionAnalysis.id.in_(pending_ids))
        )
        .scalars()
        .all()
    )
    by_id = {row.id: row for row in loaded}
    rows = [by_id[row_id] for row_id in pending_ids if row_id in by_id]
    if not rows:
        return

    try:
        scorer = load_scorer(Path(settings.model_artifact_dir))
    except Exception as exc:  # noqa: BLE001 - missing/corrupt model is expected
        if not isinstance(exc, ModelUnavailable):
            logger.warning(
                "model_load_failed scan_id=%s error=%s",
                scan.id,
                type(exc).__name__,
            )
        _mark_model_unavailable(rows, scan_diagnostics, exc)
        return

    inputs = [GraphInput(key=str(row.id), graph=row.graph or {}) for row in rows]
    try:
        scores = scorer.score_graphs(inputs)
    except Exception as exc:  # noqa: BLE001 - scorer failure must not abort scan
        logger.exception("scorer_failed scan_id=%s", scan.id)
        scan_diagnostics.append(
            make_diagnostic(
                "SCORING_FAILED",
                f"Risk scoring failed ({type(exc).__name__}).",
                severity="error",
                stage="scoring",
                details={"error": type(exc).__name__},
            )
        )
        for row in rows:
            _mark_scoring_failed(
                row,
                message="Risk scoring failed for this function.",
                filename=file_name_by_id.get(str(row.file_id)),
            )
        return

    score_by_key: dict[str, Any] = {}
    for score in scores or ():
        key = getattr(score, "key", None)
        if key is not None:
            score_by_key[str(key)] = score

    for row in rows:
        filename = file_name_by_id.get(str(row.file_id))
        score = score_by_key.get(str(row.id))
        if score is None:
            _mark_scoring_failed(
                row,
                message="The scoring model returned no score for this function.",
                filename=filename,
            )
            continue
        try:
            _apply_score(row, score)
        except Exception:  # noqa: BLE001 - isolate per-function scoring errors
            logger.exception(
                "score_apply_failed scan_id=%s function_id=%s", scan.id, row.id
            )
            _mark_scoring_failed(
                row,
                message="Risk scoring failed for this function.",
                filename=filename,
            )
            continue
        if scan.model_version is None and row.model_version is not None:
            scan.model_version = row.model_version


# ---------------------------------------------------------------------------
# Finalization and unexpected-failure recovery
# ---------------------------------------------------------------------------


def _collect_db_rows(
    session: Session, scan_id: uuid.UUID
) -> tuple[list[ScanFile], list[Finding], list[FunctionAnalysis]]:
    files = (
        session.execute(
            select(ScanFile)
            .where(ScanFile.scan_id == scan_id)
            .order_by(ScanFile.filename.asc(), ScanFile.id.asc())
        )
        .scalars()
        .all()
    )
    findings = (
        session.execute(
            select(Finding)
            .where(Finding.scan_id == scan_id)
            .order_by(Finding.id.asc())
        )
        .scalars()
        .all()
    )
    functions = (
        session.execute(
            select(FunctionAnalysis)
            .where(FunctionAnalysis.scan_id == scan_id)
            .order_by(
                FunctionAnalysis.function_name.asc(),
                FunctionAnalysis.start_line.asc(),
                FunctionAnalysis.id.asc(),
            )
        )
        .scalars()
        .all()
    )
    return list(files), list(findings), list(functions)


def _terminalize_unexpected_failure(scan_id: uuid.UUID, exc: Exception) -> None:
    session = SessionLocal()
    try:
        scan = session.get(Scan, scan_id)
        if scan is None:
            return
        if scan.status not in (ScanStatus.queued, ScanStatus.running):
            return

        diagnostic = make_diagnostic(
            "WORKER_ERROR",
            "The scan pipeline encountered an unexpected error.",
            severity="error",
            stage="failed",
            details={"error": type(exc).__name__},
        )
        files, findings, functions = _collect_db_rows(session, scan_id)
        existing_summary = normalize_summary(scan.summary)
        try:
            summary, terminal_status = compute_summary(
                files=files,
                findings=findings,
                functions=functions,
                files_skipped=existing_summary.get("files_skipped"),
                existing_summary=existing_summary,
                extra_diagnostics=[diagnostic],
                findings_capped=bool(existing_summary.get("findings_capped")),
                graph_mode=CAG_DEFAULT_MODE,
            )
            resolved_status = (
                terminal_status
                if isinstance(terminal_status, ScanStatus)
                else ScanStatus(_enum_text(terminal_status))
            )
            try:
                summary = normalize_summary(summary, graph_mode=CAG_DEFAULT_MODE)
            except Exception:  # noqa: BLE001 - keep computed summary as-is
                pass
        except Exception:  # noqa: BLE001 - summary failure still terminalizes
            logger.exception(
                "scan_failure_summary_failed scan_id=%s", scan_id
            )
            resolved_status = ScanStatus.failed
            summary = normalize_summary(existing_summary)
            summary["diagnostics"] = [
                *(summary.get("diagnostics") or []),
                diagnostic,
            ]

        now = _now()
        scan.status = resolved_status
        scan.summary = summary
        scan.stage = (
            "failed" if resolved_status == ScanStatus.failed else "done"
        )
        scan.progress = 100
        scan.completed_at = now
        scan.error_message = (
            ERROR_INTERNAL if resolved_status == ScanStatus.failed else None
        )
        session.commit()
    except Exception:  # noqa: BLE001 - terminalization must not crash worker
        logger.exception("scan_terminalization_failed scan_id=%s", scan_id)
        try:
            session.rollback()
        except Exception:  # noqa: BLE001
            pass
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def process_scan(scan_id: str) -> None:
    """Run the full analysis pipeline for one queued scan id."""
    try:
        scan_uuid = uuid.UUID(str(scan_id))
    except (ValueError, AttributeError, TypeError):
        logger.warning("process_scan_invalid_id scan_id=%r", scan_id)
        return

    session: Session | None = None
    workdir: Path | None = None
    try:
        session = SessionLocal()
        scan = session.get(Scan, scan_uuid)
        if scan is None:
            logger.info("process_scan_skipped_missing scan_id=%s", scan_uuid)
            return
        if scan.status not in (ScanStatus.queued, ScanStatus.running):
            logger.info(
                "process_scan_skipped_terminal scan_id=%s status=%s",
                scan_uuid,
                _enum_text(scan.status),
            )
            return

        scan.status = ScanStatus.running
        if scan.started_at is None:
            scan.started_at = _now()
        scan.stage = "detecting"
        scan.progress = 5
        scan.error_message = None
        # A scan is only processed once; clear leftovers from any aborted attempt.
        session.execute(delete(Finding).where(Finding.scan_id == scan_uuid))
        session.execute(
            delete(FunctionAnalysis).where(FunctionAnalysis.scan_id == scan_uuid)
        )
        session.commit()

        db_files = (
            session.execute(
                select(ScanFile)
                .where(ScanFile.scan_id == scan_uuid)
                .order_by(ScanFile.filename.asc(), ScanFile.id.asc())
            )
            .scalars()
            .all()
        )
        source_files = [
            SourceFile(
                id=str(row.id),
                filename=row.filename,
                language=row.language,
                content=row.content,
            )
            for row in db_files
        ]
        cag_files = [
            CagFile(
                file_id=str(row.id),
                filename=row.filename,
                language=row.language,
                content=row.content,
            )
            for row in db_files
            if (row.language or "").strip().lower() in _CAG_LANGUAGES
        ]
        file_id_by_str = {str(row.id): row.id for row in db_files}
        file_id_by_name = {row.filename: row.id for row in db_files}
        file_name_by_id = {str(row.id): row.filename for row in db_files}

        workdir = Path(tempfile.mkdtemp(prefix="cg-scan-"))

        scan_diagnostics: list[dict[str, Any]] = []
        tools: dict[str, Any] = {}
        findings_capped = False
        pending_function_ids: list[uuid.UUID] = []

        # --- SAST -----------------------------------------------------------
        scan.stage = "sast"
        scan.progress = 20
        session.commit()
        try:
            outcome = run_sast(source_files, workdir)
            raw_tools = getattr(outcome, "tools", None)
            stage_diagnostics = _collect_sast_diagnostics(
                list(getattr(outcome, "diagnostics", None) or ()),
                raw_tools if isinstance(raw_tools, Mapping) else {},
            )
            stage_diagnostics.extend(
                _store_findings(
                    session,
                    scan_uuid,
                    list(getattr(outcome, "findings", None) or ()),
                    file_id_by_str=file_id_by_str,
                    file_id_by_name=file_id_by_name,
                    file_name_by_id=file_name_by_id,
                )
            )
            tools = (
                dict(outcome.tools)
                if isinstance(getattr(outcome, "tools", None), Mapping)
                else {}
            )
            findings_capped = bool(getattr(outcome, "findings_capped", False))
            session.commit()
            scan_diagnostics.extend(stage_diagnostics)
        except Exception as exc:  # noqa: BLE001 - isolate SAST failures
            session.rollback()
            logger.exception("sast_stage_failed scan_id=%s", scan_uuid)
            scan = session.get(Scan, scan_uuid) or scan
            tools = {}
            findings_capped = False
            scan_diagnostics.append(
                make_diagnostic(
                    "SAST_FAILED",
                    f"Static analysis failed ({type(exc).__name__}).",
                    severity="error",
                    stage="sast",
                    details={"error": type(exc).__name__},
                )
            )

        # --- CAG ------------------------------------------------------------
        if cag_files:
            scan.stage = "cag"
            scan.progress = 50
            session.commit()
            try:
                results = analyze_cpp_files(
                    cag_files, max_functions=settings.max_cag_functions
                )
                pending_function_ids = _store_function_results(
                    session,
                    scan_uuid,
                    list(results or ()),
                    file_id_by_str=file_id_by_str,
                    file_id_by_name=file_id_by_name,
                    file_name_by_id=file_name_by_id,
                )
                session.commit()
            except Exception as exc:  # noqa: BLE001 - isolate CAG failures
                session.rollback()
                logger.exception("cag_stage_failed scan_id=%s", scan_uuid)
                scan = session.get(Scan, scan_uuid) or scan
                pending_function_ids = []
                scan_diagnostics.append(
                    make_diagnostic(
                        "CAG_FAILED",
                        f"CAG analysis failed ({type(exc).__name__}).",
                        severity="error",
                        stage="cag",
                        details={"error": type(exc).__name__},
                    )
                )

        # --- Scoring --------------------------------------------------------
        if pending_function_ids:
            scan.stage = "scoring"
            scan.progress = 70
            session.commit()
            try:
                _score_functions(
                    session,
                    scan,
                    pending_function_ids,
                    scan_diagnostics,
                    file_name_by_id=file_name_by_id,
                )
                session.commit()
            except Exception as exc:  # noqa: BLE001 - isolate scoring failures
                session.rollback()
                logger.exception("scoring_stage_failed scan_id=%s", scan_uuid)
                scan = session.get(Scan, scan_uuid) or scan
                scan_diagnostics.append(
                    make_diagnostic(
                        "SCORING_FAILED",
                        f"Risk scoring failed ({type(exc).__name__}).",
                        severity="error",
                        stage="scoring",
                        details={"error": type(exc).__name__},
                    )
                )

        # --- Summarize ------------------------------------------------------
        scan.stage = "summarizing"
        scan.progress = 90
        session.commit()

        existing_summary = normalize_summary(scan.summary)
        db_files, db_findings, db_functions = _collect_db_rows(session, scan_uuid)
        summary, terminal_status = compute_summary(
            files=db_files,
            findings=db_findings,
            functions=db_functions,
            files_skipped=existing_summary.get("files_skipped"),
            existing_summary=existing_summary,
            extra_diagnostics=scan_diagnostics,
            findings_capped=findings_capped,
            graph_mode=CAG_DEFAULT_MODE,
            tools=tools,
        )
        resolved_status = (
            terminal_status
            if isinstance(terminal_status, ScanStatus)
            else ScanStatus(_enum_text(terminal_status))
        )
        try:
            summary = normalize_summary(summary, graph_mode=CAG_DEFAULT_MODE)
        except Exception:  # noqa: BLE001 - computed summary is already canonical
            pass

        scan.status = resolved_status
        scan.summary = summary
        scan.completed_at = _now()
        scan.progress = 100
        if resolved_status == ScanStatus.failed:
            scan.stage = "failed"
            scan.error_message = ERROR_NO_OUTPUT
        else:
            scan.stage = "done"
            scan.error_message = None
        session.commit()
    except Exception as exc:  # noqa: BLE001 - never leave a scan running
        logger.exception("scan_pipeline_failed scan_id=%s", scan_uuid)
        if session is not None:
            try:
                session.rollback()
            except Exception:  # noqa: BLE001
                pass
            try:
                session.close()
            except Exception:  # noqa: BLE001
                pass
            session = None
        _terminalize_unexpected_failure(scan_uuid, exc)
    finally:
        if session is not None:
            try:
                session.close()
            except Exception:  # noqa: BLE001
                pass
        if workdir is not None:
            shutil.rmtree(workdir, ignore_errors=True)


__all__ = ["ERROR_INTERNAL", "ERROR_NO_OUTPUT", "MAX_TOP_NODES", "process_scan"]
