"""Shared seed helpers for W7 results, analytics, meta and report tests.

All rows are seeded directly through the ORM (no scan pipeline or worker is
involved) using the canonical W0 fixtures and the W2 ``make_scan`` fixture.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app import models

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = REPO_ROOT / "fixtures"

FIXTURE_SCAN_ID = "11111111-1111-4111-8111-111111111111"
FIXTURE_GRAPH_FUNCTION_ID = "c1000000-0000-4000-8000-000000000003"

FIXTURE_CREATED_AT = datetime(2026, 12, 27, 10, 0, 0, tzinfo=timezone.utc)
FIXTURE_STARTED_AT = datetime(2026, 12, 27, 10, 0, 1, tzinfo=timezone.utc)
FIXTURE_COMPLETED_AT = datetime(2026, 12, 27, 10, 0, 9, tzinfo=timezone.utc)

# Upload/insertion order of the five fixture source files.
FIXTURE_FILES: tuple[tuple[str, str, str, int], ...] = (
    ("a1000000-0000-4000-8000-000000000001", "vulnerable.py", "python", 25),
    ("a1000000-0000-4000-8000-000000000002", "app.js", "javascript", 19),
    ("a1000000-0000-4000-8000-000000000003", "buffer.c", "c", 71),
    ("a1000000-0000-4000-8000-000000000004", "safe.c", "c", 42),
    ("a1000000-0000-4000-8000-000000000005", "utils.ts", "typescript", 21),
)

FIXTURE_FILE_IDS = {name: file_id for file_id, name, _, _ in FIXTURE_FILES}


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def fixture_summary() -> dict[str, Any]:
    return load_fixture("sample-scan-detail.json")["summary"]


def fixture_files() -> tuple[tuple[str, str, str, int], ...]:
    return FIXTURE_FILES


def seed_fixture_scan(
    db: Session,
    make_scan,
    user,
    *,
    scan_id: str = FIXTURE_SCAN_ID,
    status=models.ScanStatus.partial,
    stage: str | None = "done",
    progress: int = 100,
    source_kind=models.SourceKind.files,
    engine_version: str = "0.1.0",
    model_version: str | None = "cag-gnn-v1",
    summary: dict[str, Any] | None = None,
    error_message: str | None = None,
    created_at: datetime | None = FIXTURE_CREATED_AT,
    started_at: datetime | None = FIXTURE_STARTED_AT,
    completed_at: datetime | None = FIXTURE_COMPLETED_AT,
    include_files: bool = True,
    include_findings: bool = True,
    include_functions: bool = True,
    with_graph: bool = False,
    db_commit: bool = True,
):
    """Seed one scan mirroring the W0 fixture (summary/files/findings/functions)."""
    scan = make_scan(
        user,
        scan_id=scan_id,
        status=status,
        stage=stage,
        progress=progress,
        source_kind=source_kind,
        engine_version=engine_version,
        model_version=model_version,
        summary=fixture_summary() if summary is None else summary,
        error_message=error_message,
        created_at=created_at,
        started_at=started_at,
        completed_at=completed_at,
    )

    if include_files:
        for file_id, filename, language, size_bytes in FIXTURE_FILES:
            db.add(
                models.ScanFile(
                    id=uuid.UUID(file_id),
                    scan_id=scan.id,
                    filename=filename,
                    language=language,
                    size_bytes=size_bytes,
                    content=f"// fixture content for {filename}\n",
                    sha256=hashlib.sha256(filename.encode("utf-8")).hexdigest(),
                    diagnostics=[],
                )
            )

    if include_findings:
        for item in load_fixture("sample-findings.json")["items"]:
            confidence = item.get("confidence")
            db.add(
                models.Finding(
                    id=uuid.UUID(item["id"]),
                    scan_id=scan.id,
                    file_id=uuid.UUID(item["file_id"]),
                    source=models.FindingSource(item["source"]),
                    rule_id=item["rule_id"],
                    title=item["title"],
                    message=item["message"],
                    explanation=item["explanation"],
                    remediation=item["remediation"],
                    cwe=item.get("cwe"),
                    severity=models.Severity(item["severity"]),
                    confidence=(
                        models.Confidence(confidence) if confidence else None
                    ),
                    start_line=item.get("start_line"),
                    end_line=item.get("end_line"),
                    start_col=item.get("start_col"),
                    end_col=item.get("end_col"),
                    evidence=item.get("evidence"),
                    metadata_=dict(item.get("metadata") or {}),
                )
            )

    if include_functions:
        graph_doc = load_fixture("sample-graph.json")["graph"]
        for item in load_fixture("sample-functions.json")["items"]:
            risk_band = item.get("risk_band")
            graph = (
                graph_doc
                if with_graph and item["id"] == FIXTURE_GRAPH_FUNCTION_ID
                else None
            )
            db.add(
                models.FunctionAnalysis(
                    id=uuid.UUID(item["id"]),
                    scan_id=scan.id,
                    file_id=uuid.UUID(item["file_id"]),
                    function_name=item["function_name"],
                    start_line=item["start_line"],
                    end_line=item["end_line"],
                    status=models.FunctionStatus(item["status"]),
                    risk_probability=item.get("risk_probability"),
                    risk_band=(
                        models.RiskBand(risk_band) if risk_band else None
                    ),
                    graph=graph,
                    top_nodes=list(item.get("top_nodes") or []),
                    diagnostics=list(item.get("diagnostics") or []),
                    model_version=item.get("model_version"),
                )
            )

    if db_commit:
        db.commit()
        db.refresh(scan)
    return scan


def add_file(
    db: Session,
    scan,
    filename: str,
    language: str = "python",
    *,
    file_id: str | None = None,
    size_bytes: int | None = None,
    content: str | None = None,
    sha256: str | None = None,
    diagnostics: list[dict[str, Any]] | None = None,
    commit: bool = True,
) -> models.ScanFile:
    body = f"// test content for {filename}\n" if content is None else content
    row = models.ScanFile(
        id=uuid.UUID(file_id) if file_id else uuid.uuid4(),
        scan_id=scan.id,
        filename=filename,
        language=language,
        size_bytes=(
            len(body.encode("utf-8")) if size_bytes is None else size_bytes
        ),
        content=body,
        sha256=sha256 or hashlib.sha256(filename.encode("utf-8")).hexdigest(),
        diagnostics=list(diagnostics or []),
    )
    db.add(row)
    if commit:
        db.commit()
        db.refresh(row)
    return row


def add_finding(
    db: Session,
    scan,
    scan_file,
    *,
    finding_id: str | None = None,
    source: str = "bandit",
    rule_id: str = "B101",
    title: str = "Test finding",
    message: str = "Test message",
    explanation: str = "Test explanation",
    remediation: str = "Test remediation",
    cwe: str | None = "CWE-79",
    severity: str = "high",
    confidence: str | None = "high",
    start_line: int | None = 1,
    end_line: int | None = 1,
    start_col: int | None = 1,
    end_col: int | None = 2,
    evidence: str | None = "test evidence",
    metadata: dict[str, Any] | None = None,
    commit: bool = True,
) -> models.Finding:
    row = models.Finding(
        id=uuid.UUID(finding_id) if finding_id else uuid.uuid4(),
        scan_id=scan.id,
        file_id=scan_file.id,
        source=models.FindingSource(source),
        rule_id=rule_id,
        title=title,
        message=message,
        explanation=explanation,
        remediation=remediation,
        cwe=cwe,
        severity=models.Severity(severity),
        confidence=models.Confidence(confidence) if confidence else None,
        start_line=start_line,
        end_line=end_line,
        start_col=start_col,
        end_col=end_col,
        evidence=evidence,
        metadata_=dict(metadata or {}),
    )
    db.add(row)
    if commit:
        db.commit()
        db.refresh(row)
    return row


def add_function(
    db: Session,
    scan,
    scan_file,
    *,
    function_id: str | None = None,
    function_name: str = "test_fn",
    start_line: int = 1,
    end_line: int = 3,
    status: str = "scored",
    risk_probability: float | None = 0.42,
    risk_band: str | None = "medium",
    graph: dict[str, Any] | None = None,
    top_nodes: list[dict[str, Any]] | None = None,
    diagnostics: list[dict[str, Any]] | None = None,
    model_version: str | None = "cag-gnn-v1",
    commit: bool = True,
) -> models.FunctionAnalysis:
    row = models.FunctionAnalysis(
        id=uuid.UUID(function_id) if function_id else uuid.uuid4(),
        scan_id=scan.id,
        file_id=scan_file.id,
        function_name=function_name,
        start_line=start_line,
        end_line=end_line,
        status=models.FunctionStatus(status),
        risk_probability=risk_probability,
        risk_band=models.RiskBand(risk_band) if risk_band else None,
        graph=graph,
        top_nodes=list(top_nodes or []),
        diagnostics=list(diagnostics or []),
        model_version=model_version,
    )
    db.add(row)
    if commit:
        db.commit()
        db.refresh(row)
    return row


def error_envelope(code: str, message: str, details=None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


__all__ = [
    "FIXTURE_COMPLETED_AT",
    "FIXTURE_CREATED_AT",
    "FIXTURE_FILES",
    "FIXTURE_FILE_IDS",
    "FIXTURE_GRAPH_FUNCTION_ID",
    "FIXTURE_SCAN_ID",
    "FIXTURE_STARTED_AT",
    "FIXTURES_DIR",
    "REPO_ROOT",
    "add_file",
    "add_finding",
    "add_function",
    "error_envelope",
    "fixture_files",
    "fixture_summary",
    "load_fixture",
    "seed_fixture_scan",
]
