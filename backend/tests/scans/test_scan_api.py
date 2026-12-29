"""Scan API tests: intake, validation errors, list/detail/files, delete, limits."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models
from app.core.config import settings
from app.core.rate_limit import limiter
from app.db import SessionLocal
from app.models import Finding, FunctionAnalysis, Scan, ScanFile, User
from app.services.summary_service import empty_summary
from app.worker import worker as worker_module


def _error(response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert error["details"] is None or isinstance(error["details"], dict)
    return error


def _paste_parts(
    *, filename: str | None = "app.py", content: str | None = "print('hi')\n"
) -> list[tuple[str, tuple[None, str]]]:
    parts: list[tuple[str, tuple[None, str]]] = [("mode", (None, "paste"))]
    if filename is not None:
        parts.append(("filename", (None, filename)))
    if content is not None:
        parts.append(("content", (None, content)))
    return parts


def _files_parts(
    files: list[tuple[str, bytes]],
) -> list[tuple[str, Any]]:
    parts: list[tuple[str, Any]] = [("mode", (None, "files"))]
    for name, data in files:
        parts.append(("files", (name, data, "text/plain")))
    return parts


def _post_parts(client: TestClient, parts: list[tuple[str, Any]]):
    return client.post("/api/v1/scans", files=parts)


@pytest.fixture
def enqueued(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def fake_enqueue(scan_id: str) -> None:
        calls.append(scan_id)

    monkeypatch.setattr(worker_module, "enqueue_scan", fake_enqueue)
    return calls


def _add_file(
    db: Session,
    scan: Scan,
    *,
    filename: str = "main.py",
    language: str = "python",
    content: str = "print(1)\n",
    diagnostics: list[dict[str, Any]] | None = None,
) -> ScanFile:
    row = ScanFile(
        scan_id=scan.id,
        filename=filename,
        language=language,
        size_bytes=len(content.encode("utf-8")),
        content=content,
        sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        diagnostics=list(diagnostics or []),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


# ---------------------------------------------------------------------------
# Intake success
# ---------------------------------------------------------------------------


def test_create_paste_scan_returns_202_location_and_persists(
    auth_client: TestClient,
    auth_user: User,
    db: Session,
    enqueued: list[str],
) -> None:
    response = _post_parts(
        auth_client, _paste_parts(filename="app.py", content="print('hi')\n")
    )
    assert response.status_code == 202, response.text
    body = response.json()
    assert set(body) == {"id", "status", "created_at"}
    assert body["status"] == "queued"
    assert body["created_at"].endswith("Z")
    scan_id = body["id"]
    assert response.headers["location"] == f"/api/v1/scans/{scan_id}"

    scan = db.get(Scan, uuid.UUID(scan_id))
    assert scan is not None
    assert scan.user_id == auth_user.id
    assert scan.status == models.ScanStatus.queued
    assert scan.stage == "queued"
    assert scan.progress == 0
    assert scan.source_kind == models.SourceKind.paste
    assert scan.engine_version == settings.engine_version
    assert scan.started_at is None
    assert scan.completed_at is None
    assert scan.error_message is None

    expected = empty_summary()
    expected["files_total"] = 1
    expected["files_scanned"] = 1
    assert scan.summary == expected

    files = db.execute(
        select(ScanFile).where(ScanFile.scan_id == scan.id)
    ).scalars().all()
    assert len(files) == 1
    stored = files[0]
    assert stored.filename == "app.py"
    assert stored.language == "python"
    assert stored.content == "print('hi')\n"
    assert stored.size_bytes == len("print('hi')\n".encode("utf-8"))
    assert stored.sha256 == hashlib.sha256(b"print('hi')\n").hexdigest()
    assert stored.diagnostics == []

    assert enqueued == [scan_id]


def test_create_scan_enqueues_after_commit(
    auth_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: dict[str, Any] = {}

    def fake_enqueue(scan_id: str) -> None:
        session = SessionLocal()
        try:
            row = session.get(Scan, uuid.UUID(scan_id))
            observed["status"] = None if row is None else row.status.value
            observed["files"] = (
                0
                if row is None
                else session.execute(
                    select(func.count())
                    .select_from(ScanFile)
                    .where(ScanFile.scan_id == row.id)
                ).scalar_one()
            )
        finally:
            session.close()

    monkeypatch.setattr(worker_module, "enqueue_scan", fake_enqueue)
    response = _post_parts(auth_client, _paste_parts())
    assert response.status_code == 202, response.text
    assert observed == {"status": "queued", "files": 1}


def test_create_files_scan_mixed_skips_records_diagnostics(
    auth_client: TestClient,
    db: Session,
    enqueued: list[str],
) -> None:
    parts = _files_parts(
        [
            ("good.py", b"print(1)\n"),
            ("notes.txt", b"hello\n"),
            ("image.png", b"\x89PNG\x00\x01"),
        ]
    )
    response = _post_parts(auth_client, parts)
    assert response.status_code == 202, response.text
    scan_id = response.json()["id"]
    scan = db.get(Scan, uuid.UUID(scan_id))
    assert scan is not None
    assert scan.source_kind == models.SourceKind.files
    summary = scan.summary
    assert summary["files_total"] == 3
    assert summary["files_scanned"] == 1
    assert summary["files_skipped"] == 2
    diags = summary["diagnostics"]
    assert {item["code"] for item in diags} == {"UNSUPPORTED_FILE", "BINARY_FILE"}
    by_code = {item["code"]: item for item in diags}
    assert by_code["UNSUPPORTED_FILE"]["filename"] == "notes.txt"
    assert by_code["UNSUPPORTED_FILE"]["severity"] == "warning"
    assert by_code["UNSUPPORTED_FILE"]["stage"] == "detecting"
    assert by_code["BINARY_FILE"]["filename"] == "image.png"

    files = db.execute(
        select(ScanFile).where(ScanFile.scan_id == scan.id)
    ).scalars().all()
    assert [row.filename for row in files] == ["good.py"]
    assert enqueued == [scan_id]


# ---------------------------------------------------------------------------
# Intake validation errors
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("parts", "status", "code"),
    [
        (_paste_parts(content=""), 422, "EMPTY_SCAN"),
        (_paste_parts(content="   \n\t"), 422, "EMPTY_SCAN"),
        (_paste_parts(content=None), 422, "EMPTY_SCAN"),
        (_paste_parts(filename="notes.txt"), 422, "UNSUPPORTED_FILE"),
        (_paste_parts(filename="app.exe"), 422, "UNSUPPORTED_FILE"),
        (_paste_parts(content="a\x00b"), 422, "BINARY_FILE"),
        (_paste_parts(filename=None), 422, "VALIDATION_ERROR"),
        (_paste_parts(filename="dir/app.py"), 422, "VALIDATION_ERROR"),
        (_paste_parts(filename="..\\app.py"), 422, "VALIDATION_ERROR"),
        ([("mode", (None, "zip"))], 422, "ZIP_UNSUPPORTED"),
        ([("mode", (None, "bogus")), ("filename", (None, "a.py")), ("content", (None, "x"))], 422, "VALIDATION_ERROR"),
        ([("filename", (None, "a.py")), ("content", (None, "x"))], 422, "VALIDATION_ERROR"),
    ],
)
def test_create_paste_validation_errors(
    auth_client: TestClient,
    db: Session,
    enqueued: list[str],
    parts: list[tuple[str, Any]],
    status: int,
    code: str,
) -> None:
    response = _post_parts(auth_client, parts)
    _error(response, status, code)
    assert db.execute(select(func.count()).select_from(Scan)).scalar_one() == 0
    assert enqueued == []


def test_create_paste_too_large(
    auth_client: TestClient,
    db: Session,
    enqueued: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "max_total_bytes", 10)
    response = _post_parts(auth_client, _paste_parts(content="x" * 11))
    _error(response, 413, "PAYLOAD_TOO_LARGE")
    assert db.execute(select(func.count()).select_from(Scan)).scalar_one() == 0
    assert enqueued == []


def test_create_requires_multipart(
    auth_client: TestClient,
    enqueued: list[str],
) -> None:
    response = auth_client.post(
        "/api/v1/scans",
        json={"mode": "paste", "filename": "app.py", "content": "print(1)"},
    )
    _error(response, 422, "VALIDATION_ERROR")
    assert enqueued == []


@pytest.mark.parametrize(
    ("files", "status", "code"),
    [
        ([], 422, "EMPTY_SCAN"),
        ([("a.py", b"x=1\n"), ("a.py", b"y=2\n")], 422, "DUPLICATE_FILENAME"),
        ([("a.txt", b"x\n")], 422, "UNSUPPORTED_FILE"),
        ([("a.txt", b"x\n"), ("b.md", b"y\n")], 422, "UNSUPPORTED_FILE"),
        ([("a.py", b"x\x00y")], 422, "BINARY_FILE"),
        ([("nested/a.py", b"x=1\n")], 422, "VALIDATION_ERROR"),
    ],
)
def test_create_files_validation_errors(
    auth_client: TestClient,
    db: Session,
    enqueued: list[str],
    files: list[tuple[str, bytes]],
    status: int,
    code: str,
) -> None:
    response = _post_parts(auth_client, _files_parts(files))
    _error(response, status, code)
    assert db.execute(select(func.count()).select_from(Scan)).scalar_one() == 0
    assert enqueued == []


def test_create_files_too_many(
    auth_client: TestClient,
    db: Session,
    enqueued: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "max_files", 2)
    response = _post_parts(
        auth_client,
        _files_parts([("a.py", b"a=1\n"), ("b.py", b"b=2\n"), ("c.py", b"c=3\n")]),
    )
    _error(response, 422, "TOO_MANY_FILES")
    assert db.execute(select(func.count()).select_from(Scan)).scalar_one() == 0
    assert enqueued == []


def test_create_files_parser_too_many_maps_to_code(
    auth_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "max_files", 1)
    response = _post_parts(
        auth_client,
        _files_parts([("a.py", b"a=1\n"), ("b.py", b"b=2\n"), ("c.py", b"c=3\n")]),
    )
    _error(response, 422, "TOO_MANY_FILES")


def test_create_files_total_too_large(
    auth_client: TestClient,
    db: Session,
    enqueued: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "max_total_bytes", 10)
    response = _post_parts(
        auth_client,
        _files_parts([("a.py", b"x = 12"), ("b.py", b"y = 34")]),
    )
    _error(response, 413, "PAYLOAD_TOO_LARGE")
    assert db.execute(select(func.count()).select_from(Scan)).scalar_one() == 0
    assert enqueued == []


# ---------------------------------------------------------------------------
# Authentication / ownership
# ---------------------------------------------------------------------------


def test_scans_endpoints_require_authentication(
    client: TestClient,
    make_scan,
    auth_user: User,
) -> None:
    scan = make_scan(auth_user)
    _error(_post_parts(client, _paste_parts()), 401, "UNAUTHENTICATED")
    assert client.get("/api/v1/scans").status_code == 401
    assert client.get(f"/api/v1/scans/{scan.id}").status_code == 401
    assert client.get(f"/api/v1/scans/{scan.id}/files").status_code == 401
    assert client.delete(f"/api/v1/scans/{scan.id}").status_code == 401


def test_other_user_gets_404_for_detail_files_delete(
    other_auth_client: TestClient,
    make_scan,
    auth_user: User,
) -> None:
    scan = make_scan(auth_user)
    _error(other_auth_client.get(f"/api/v1/scans/{scan.id}"), 404, "NOT_FOUND")
    _error(other_auth_client.get(f"/api/v1/scans/{scan.id}/files"), 404, "NOT_FOUND")
    _error(other_auth_client.delete(f"/api/v1/scans/{scan.id}"), 404, "NOT_FOUND")
    _error(other_auth_client.get("/api/v1/scans/not-a-uuid"), 404, "NOT_FOUND")
    _error(other_auth_client.get(f"/api/v1/scans/{uuid.uuid4()}"), 404, "NOT_FOUND")


# ---------------------------------------------------------------------------
# List / detail / files
# ---------------------------------------------------------------------------


def test_list_scans_filters_paginates_and_normalizes_summary(
    auth_client: TestClient,
    auth_user: User,
    other_user: User,
    db: Session,
    make_scan,
) -> None:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    oldest = make_scan(
        auth_user,
        status=models.ScanStatus.completed,
        source_kind=models.SourceKind.paste,
        summary={},
        created_at=base,
    )
    middle = make_scan(
        auth_user,
        status=models.ScanStatus.failed,
        source_kind=models.SourceKind.files,
        summary={"files_total": 2},
        created_at=base + timedelta(minutes=1),
        error_message="Scan failed.",
    )
    newest = make_scan(
        auth_user,
        status=models.ScanStatus.completed,
        source_kind=models.SourceKind.files,
        summary={"files_total": 1, "files_scanned": 1},
        created_at=base + timedelta(minutes=2),
    )
    _add_file(db, newest, filename="main.cpp", language="cpp")
    _add_file(db, middle, filename="app.py", language="python")
    make_scan(
        other_user,
        status=models.ScanStatus.completed,
        created_at=base + timedelta(minutes=5),
    )

    response = auth_client.get("/api/v1/scans")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 3
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert [item["id"] for item in body["items"]] == [
        str(newest.id),
        str(middle.id),
        str(oldest.id),
    ]

    # Defensive summary normalization on old/incomplete rows.
    oldest_item = body["items"][2]
    summary = oldest_item["summary"]
    assert summary["files_total"] == 0
    assert summary["findings_by_severity"] == {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }
    assert summary["findings_by_source"] == {"bandit": 0, "semgrep": 0}
    assert summary["functions_by_band"] == {"low": 0, "medium": 0, "high": 0}
    assert summary["graph_mode"] == "full"
    assert summary["diagnostics"] == []
    assert oldest_item["stage"] == "done"
    assert oldest_item["status"] == "completed"
    assert oldest_item["source_kind"] == "paste"
    middle_item = body["items"][1]
    assert middle_item["stage"] == "failed"
    assert middle_item["status"] == "failed"
    assert middle_item["error_message"] == "Scan failed."
    assert middle_item["summary"]["files_total"] == 2
    assert middle_item["summary"]["findings_total"] == 0

    # status filter
    failed = auth_client.get("/api/v1/scans", params={"status": "failed"})
    assert failed.status_code == 200
    assert [item["id"] for item in failed.json()["items"]] == [str(middle.id)]
    assert failed.json()["total"] == 1

    # language filter (EXISTS on scan_files)
    cpp = auth_client.get("/api/v1/scans", params={"language": "cpp"})
    assert cpp.status_code == 200
    assert [item["id"] for item in cpp.json()["items"]] == [str(newest.id)]
    assert cpp.json()["total"] == 1

    python = auth_client.get("/api/v1/scans", params={"language": "python"})
    assert [item["id"] for item in python.json()["items"]] == [str(middle.id)]

    # pagination
    page = auth_client.get("/api/v1/scans", params={"limit": 1, "offset": 1})
    assert page.status_code == 200
    page_body = page.json()
    assert page_body["total"] == 3
    assert page_body["limit"] == 1
    assert page_body["offset"] == 1
    assert [item["id"] for item in page_body["items"]] == [str(middle.id)]

    beyond = auth_client.get("/api/v1/scans", params={"offset": 10})
    assert beyond.status_code == 200
    assert beyond.json()["items"] == []
    assert beyond.json()["total"] == 3


@pytest.mark.parametrize(
    "params",
    [
        {"status": "banana"},
        {"language": "ruby"},
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
    ],
)
def test_list_scans_invalid_query_is_validation_error(
    auth_client: TestClient, params: dict[str, Any]
) -> None:
    response = auth_client.get("/api/v1/scans", params=params)
    _error(response, 422, "VALIDATION_ERROR")


def test_get_scan_detail_returns_files_and_summary(
    auth_client: TestClient,
    auth_user: User,
    db: Session,
    make_scan,
) -> None:
    scan = make_scan(
        auth_user,
        status=models.ScanStatus.completed,
        source_kind=models.SourceKind.files,
        model_version="cag-gnn-v1",
        summary={},
    )
    _add_file(db, scan, filename="b.py", language="python", content="b = 2\n")
    _add_file(db, scan, filename="a.c", language="c", content="int a;\n")

    response = auth_client.get(f"/api/v1/scans/{scan.id}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == str(scan.id)
    assert body["engine_version"] == settings.engine_version
    assert body["model_version"] == "cag-gnn-v1"
    assert body["source_kind"] == "files"
    assert body["stage"] == "done"
    assert [item["filename"] for item in body["files"]] == ["a.c", "b.py"]
    for item in body["files"]:
        assert set(item) == {"id", "filename", "language", "size_bytes", "sha256"}
        assert "content" not in item
    assert body["summary"]["findings_total"] == 0
    assert set(body["summary"]["findings_by_severity"]) == {
        "critical",
        "high",
        "medium",
        "low",
        "info",
    }


def test_list_scan_files_returns_contents_and_diagnostics(
    auth_client: TestClient,
    auth_user: User,
    db: Session,
    make_scan,
) -> None:
    scan = make_scan(auth_user)
    diag = {
        "code": "TOOL_WARNING",
        "severity": "warning",
        "stage": "sast",
        "message": "Something to note.",
        "file_id": None,
        "filename": "app.py",
        "function_name": None,
        "details": None,
    }
    _add_file(
        db,
        scan,
        filename="app.py",
        language="python",
        content="import os\n",
        diagnostics=[diag],
    )

    response = auth_client.get(f"/api/v1/scans/{scan.id}/files")
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"items"}
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["filename"] == "app.py"
    assert item["language"] == "python"
    assert item["content"] == "import os\n"
    assert item["diagnostics"] == [diag]


# ---------------------------------------------------------------------------
# Delete cascade
# ---------------------------------------------------------------------------


def test_delete_scan_cascades_files_findings_functions(
    auth_client: TestClient,
    auth_user: User,
    db: Session,
    make_scan,
) -> None:
    scan = make_scan(auth_user)
    file_row = _add_file(db, scan)
    finding = Finding(
        scan_id=scan.id,
        file_id=file_row.id,
        source=models.FindingSource.bandit,
        rule_id="B101",
        title="Title",
        message="Message",
        explanation="Explanation",
        remediation="Remediation",
        severity=models.Severity.high,
    )
    function = FunctionAnalysis(
        scan_id=scan.id,
        file_id=file_row.id,
        function_name="main",
        start_line=1,
        end_line=1,
        status=models.FunctionStatus.skipped,
    )
    db.add_all([finding, function])
    db.commit()
    scan_id = scan.id

    response = auth_client.delete(f"/api/v1/scans/{scan_id}")
    assert response.status_code == 204, response.text
    assert response.content == b""

    db.expire_all()
    assert db.get(Scan, scan_id) is None
    for model in (ScanFile, Finding, FunctionAnalysis):
        assert (
            db.execute(
                select(func.count())
                .select_from(model)
                .where(model.scan_id == scan_id)
            ).scalar_one()
            == 0
        )

    _error(auth_client.get(f"/api/v1/scans/{scan_id}"), 404, "NOT_FOUND")
    _error(auth_client.delete(f"/api/v1/scans/{scan_id}"), 404, "NOT_FOUND")


# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------


def test_create_scan_rate_limited(
    auth_client: TestClient,
    db: Session,
    enqueued: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(limiter, "limit", 1)
    first = _post_parts(auth_client, _paste_parts())
    assert first.status_code == 202, first.text

    second = _post_parts(auth_client, _paste_parts())
    error = _error(second, 429, "RATE_LIMITED")
    assert "Retry-After" in second.headers
    assert int(second.headers["Retry-After"]) >= 1
    assert error["details"]["retry_after_seconds"] >= 1
    assert db.execute(select(func.count()).select_from(Scan)).scalar_one() == 1
    assert enqueued == [first.json()["id"]]
