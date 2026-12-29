"""Scan pipeline (worker.tasks.process_scan) tests."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.cag import CagFunctionResult, CagWarning
from app.analysis.ml import ModelUnavailable
from app.analysis.sast.types import (
    AnalysisDiagnostic,
    RawFinding,
    SastOutcome,
    ToolStatus,
)
from app.models import (
    Finding,
    FindingSource,
    FunctionAnalysis,
    FunctionStatus,
    RiskBand,
    Scan,
    ScanFile,
    ScanStatus,
    Severity,
    SourceKind,
)
from app.services.summary_service import build_initial_summary
from app.worker import tasks as tasks_module

FIXTURE_PROJECT = (
    Path(__file__).resolve().parents[3] / "fixtures" / "sample-project"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_scan(
    db: Session,
    user,
    files: list[tuple[str, str, str]],
    *,
    files_skipped: int = 0,
    diagnostics: list[dict[str, Any]] | None = None,
    status: ScanStatus = ScanStatus.queued,
) -> tuple[Scan, dict[str, uuid.UUID]]:
    scan = Scan(
        id=uuid.uuid4(),
        user_id=user.id,
        status=status,
        stage="queued",
        progress=0,
        source_kind=SourceKind.files,
        engine_version="0.1.0",
        summary=build_initial_summary(
            files_scanned=len(files),
            files_skipped=files_skipped,
            diagnostics=diagnostics or [],
        ),
    )
    db.add(scan)
    db.flush()
    ids: dict[str, uuid.UUID] = {}
    for filename, language, content in files:
        row = ScanFile(
            id=uuid.uuid4(),
            scan_id=scan.id,
            filename=filename,
            language=language,
            size_bytes=len(content.encode("utf-8")),
            content=content,
            sha256="0" * 64,
        )
        db.add(row)
        ids[filename] = row.id
    db.commit()
    db.refresh(scan)
    return scan, ids


def _reload(db: Session, scan_id: uuid.UUID) -> Scan:
    db.expire_all()
    row = db.get(Scan, scan_id)
    assert row is not None
    return row


def _ok_tools() -> dict[str, ToolStatus]:
    return {
        "bandit": ToolStatus(rerun=True, ok=True, version="1.0", error=None),
        "semgrep": ToolStatus(rerun=True, ok=True, version="1.0", error=None),
    }


def _raw_finding(file_id: str, *, rule_id: str = "B105") -> RawFinding:
    return RawFinding(
        source="bandit",
        rule_id=rule_id,
        title="Hardcoded password",
        message="Possible hardcoded password",
        explanation="Secrets in source are exposed.",
        remediation="Load secrets from the environment.",
        cwe="CWE-798",
        severity="high",
        confidence="high",
        start_line=10,
        end_line=10,
        start_col=1,
        end_col=20,
        evidence='password = "hunter2"',
        metadata={
            "file_id": file_id,
            "filename": "app.py",
            "language": "python",
            "tool": "bandit",
        },
    )


def _fake_sast(
    findings: list[RawFinding] | None = None,
    *,
    tools: dict[str, ToolStatus] | None = None,
    diagnostics: list[AnalysisDiagnostic] | None = None,
    capped: bool = False,
):
    def runner(files, workdir):
        del workdir
        return SastOutcome(
            findings=list(findings or []),
            diagnostics=list(diagnostics or []),
            tools=_ok_tools() if tools is None else tools,
            findings_capped=capped,
        )

    return runner


def _stub_graph(child_ids: list[str] | None = None) -> dict[str, Any]:
    child_ids = child_ids or ["n1"]
    nodes = [
        {
            "id": "n0",
            "kind": "entry",
            "text": "ENTRY f",
            "tokens": ["ENTRY", "f"],
            "start_line": 1,
            "end_line": 1,
            "start_col": None,
            "end_col": None,
            "is_synthetic": True,
        },
        *[
            {
                "id": node_id,
                "kind": "return",
                "text": f"return {node_id};",
                "tokens": ["return"],
                "start_line": i + 1,
                "end_line": i + 1,
                "start_col": 1,
                "end_col": 12,
                "is_synthetic": False,
            }
            for i, node_id in enumerate(child_ids)
        ],
        {
            "id": "n2",
            "kind": "exit",
            "text": "EXIT f",
            "tokens": ["EXIT", "f"],
            "start_line": 2,
            "end_line": 2,
            "start_col": None,
            "end_col": None,
            "is_synthetic": True,
        },
    ]
    return {
        "schema_version": "cag-json-1",
        "mode": "full",
        "builder_version": "1.0.0",
        "nodes": nodes,
        "edges": [
            {"source": "n0", "target": "n1", "type": "cfg", "label": "epsilon"}
        ],
        "stats": {
            "node_count": len(nodes),
            "total_edges": 1,
            "edge_counts": {
                "ast": 0,
                "cfg": 1,
                "control": 0,
                "data": 0,
                "dom": 0,
                "postdom": 0,
            },
        },
        "warnings": [],
    }


def _cag_ok(
    file_id: str, filename: str = "main.c", name: str = "f"
) -> CagFunctionResult:
    return CagFunctionResult(
        file_id=file_id,
        filename=filename,
        function_name=name,
        start_line=1,
        end_line=2,
        status="ok",
        graph=_stub_graph(),
    )


class _Score:
    def __init__(
        self,
        key: str,
        *,
        attention: dict[str, float],
        probability: float = 0.87,
        band: str = "high",
        model_version: str = "cag-gnn-toy",
    ) -> None:
        self.key = key
        self.attention = attention
        self.risk_probability = probability
        self.risk_band = band
        self.model_version = model_version


class _StubScorer:
    def __init__(self, score_fn) -> None:
        self.model_version = "cag-gnn-toy"
        self._score_fn = score_fn
        self.calls: list[list[Any]] = []

    def score_graphs(self, inputs):
        self.calls.append(list(inputs))
        return self._score_fn(list(inputs))


# ---------------------------------------------------------------------------
# Happy paths and real fixture
# ---------------------------------------------------------------------------


def test_real_pipeline_with_fixture_project(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user = user_factory()
    files = []
    for path in sorted(FIXTURE_PROJECT.iterdir()):
        if path.suffix in {".py", ".js", ".ts", ".c"}:
            language = {
                ".py": "python",
                ".js": "javascript",
                ".ts": "typescript",
                ".c": "c",
            }[path.suffix]
            files.append((path.name, language, path.read_text(encoding="utf-8")))
    scan, ids = _make_scan(db, user, files)

    recorded: list[Path] = []
    real_mkdtemp = tasks_module.tempfile.mkdtemp

    def spy_mkdtemp(*args, **kwargs):
        created = Path(real_mkdtemp(*args, **kwargs))
        recorded.append(created)
        return str(created)

    monkeypatch.setattr(tasks_module.tempfile, "mkdtemp", spy_mkdtemp)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    assert row.stage == "done"
    assert row.progress == 100
    assert row.started_at is not None
    assert row.completed_at is not None
    assert row.error_message is None

    findings = (
        db.execute(select(Finding).where(Finding.scan_id == scan.id)).scalars().all()
    )
    functions = (
        db.execute(
            select(FunctionAnalysis).where(FunctionAnalysis.scan_id == scan.id)
        )
        .scalars()
        .all()
    )
    assert len(findings) >= 1
    assert len(functions) >= 1
    assert any(fn.graph is not None for fn in functions)

    summary = row.summary
    assert row.model_version == "cag-gnn-v1"
    assert summary["files_scanned"] == len(files)
    assert summary["files_total"] == len(files)
    assert summary["findings_total"] == len(findings)
    assert summary["functions_total"] == len(functions)
    scored = [fn for fn in functions if fn.status == FunctionStatus.scored]
    skipped = [fn for fn in functions if fn.status == FunctionStatus.skipped]
    assert len(scored) == 8
    assert len(skipped) == 1
    assert summary["functions_scored"] == len(scored)
    assert summary["functions_skipped"] == len(skipped)
    assert summary["graph_mode"] == "full"
    codes = {diag["code"] for diag in summary["diagnostics"]}
    assert "MODEL_UNAVAILABLE" not in codes
    # The fixture's `goto` construct is reported honestly, not hidden.
    assert "UNSUPPORTED_CONSTRUCT" in codes

    for fn in scored:
        assert fn.graph is not None
        assert fn.risk_probability is not None
        assert 0.0 <= fn.risk_probability <= 1.0
        assert fn.risk_band in {RiskBand.low, RiskBand.medium, RiskBand.high}
        assert fn.model_version == "cag-gnn-v1"
        assert fn.top_nodes
        assert any(node["attention"] is not None for node in fn.graph["nodes"])

    for fn in skipped:
        assert fn.graph is None
        assert fn.risk_band is None
        assert fn.risk_probability is None
        assert fn.model_version is None
        assert fn.top_nodes == []

    assert len(recorded) == 1
    assert not recorded[0].exists()


def test_python_only_completed_without_functions(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("app.py", "python", "print('hi')\n")])
    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast())

    def fail_if_called(*args, **kwargs):
        raise AssertionError("CAG should be skipped without C/C++ files")

    monkeypatch.setattr(tasks_module, "analyze_cpp_files", fail_if_called)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.completed
    assert row.stage == "done"
    assert row.progress == 100
    assert row.summary["functions_total"] == 0
    assert row.summary["findings_total"] == 0
    assert row.summary["diagnostics"] == []
    assert row.model_version is None
    functions = (
        db.execute(
            select(FunctionAnalysis).where(FunctionAnalysis.scan_id == scan.id)
        )
        .scalars()
        .all()
    )
    assert functions == []


def test_scoring_merges_attention_and_top_nodes(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, ids = _make_scan(db, user, [("main.c", "c", "int f(){return 1;}\n")])

    def fake_cag(files, max_functions=None):
        assert max_functions is not None
        return [_cag_ok(files[0].file_id, files[0].filename)]

    def score_fn(inputs):
        graph = inputs[0].graph
        child_ids = [
            node["id"]
            for node in graph["nodes"]
            if node["kind"] not in ("entry", "exit")
        ]
        attention = {child_ids[0]: 0.25, "n0": 0.5}
        return [_Score(inputs[0].key, attention=attention)]

    scorer = _StubScorer(score_fn)
    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast())
    monkeypatch.setattr(tasks_module, "analyze_cpp_files", fake_cag)
    monkeypatch.setattr(tasks_module, "load_scorer", lambda path: scorer)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.completed
    assert row.model_version == "cag-gnn-toy"
    assert len(scorer.calls) == 1
    assert len(scorer.calls[0]) == 1
    assert scorer.calls[0][0].key

    functions = (
        db.execute(
            select(FunctionAnalysis).where(FunctionAnalysis.scan_id == scan.id)
        )
        .scalars()
        .all()
    )
    assert len(functions) == 1
    fn = functions[0]
    assert fn.status == FunctionStatus.scored
    assert fn.risk_probability == pytest.approx(0.87)
    assert fn.risk_band == RiskBand.high
    assert fn.model_version == "cag-gnn-toy"
    assert fn.diagnostics == []
    attention_by_id = {node["id"]: node["attention"] for node in fn.graph["nodes"]}
    assert attention_by_id["n0"] == pytest.approx(0.5)
    assert attention_by_id["n2"] is None
    assert fn.top_nodes[0]["node_id"] == "n0"
    assert fn.top_nodes[0]["attention"] == pytest.approx(0.5)
    assert fn.top_nodes[0]["kind"] == "entry"
    assert fn.top_nodes[0]["text"] == "ENTRY f"
    assert fn.top_nodes[0]["start_line"] == 1
    assert fn.top_nodes[0]["end_line"] == 1
    assert fn.top_nodes[1]["node_id"] == "n1"
    assert row.summary["functions_scored"] == 1
    assert row.summary["functions_by_band"]["high"] == 1


def test_top_nodes_limited_to_ten_with_tie_break(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("main.c", "c", "int f(){return 1;}\n")])
    many_ids = [f"n{index}" for index in range(1, 13)]

    def fake_cag(files, max_functions=None):
        result = _cag_ok(files[0].file_id, files[0].filename)
        result.graph = _stub_graph(child_ids=many_ids)
        return [result]

    def score_fn(inputs):
        graph = inputs[0].graph
        # Every node weight equal -> ties resolved by node id ascending.
        attention = {node["id"]: 0.5 for node in graph["nodes"]}
        return [_Score(inputs[0].key, attention=attention)]

    scorer = _StubScorer(score_fn)
    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast())
    monkeypatch.setattr(tasks_module, "analyze_cpp_files", fake_cag)
    monkeypatch.setattr(tasks_module, "load_scorer", lambda path: scorer)

    tasks_module.process_scan(str(scan.id))

    fn = (
        db.execute(
            select(FunctionAnalysis).where(FunctionAnalysis.scan_id == scan.id)
        )
        .scalars()
        .one()
    )
    assert len(fn.top_nodes) == 10
    node_ids = [item["node_id"] for item in fn.top_nodes]
    assert node_ids == sorted(node_ids)
    assert node_ids[0] == "n0"


# ---------------------------------------------------------------------------
# Model / scoring failures
# ---------------------------------------------------------------------------


def test_missing_model_is_partial_and_preserves_outputs(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, ids = _make_scan(
        db,
        user,
        [
            ("app.py", "python", "password = 'x'\n"),
            ("main.c", "c", "int f(){return 1;}\n"),
        ],
    )

    def fake_sast(files, workdir):
        del workdir
        python_file = next(f for f in files if f.filename == "app.py")
        return SastOutcome(
            findings=[_raw_finding(python_file.id)],
            diagnostics=[],
            tools=_ok_tools(),
        )

    def fake_cag(files, max_functions=None):
        return [_cag_ok(files[0].file_id, files[0].filename)]

    monkeypatch.setattr(tasks_module, "run_sast", fake_sast)
    monkeypatch.setattr(tasks_module, "analyze_cpp_files", fake_cag)

    def unavailable(path):
        raise ModelUnavailable("model artifact not available")

    monkeypatch.setattr(tasks_module, "load_scorer", unavailable)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    assert row.stage == "done"
    assert row.progress == 100
    assert row.model_version is None
    findings = (
        db.execute(select(Finding).where(Finding.scan_id == scan.id)).scalars().all()
    )
    assert len(findings) == 1
    assert findings[0].file_id == ids["app.py"]
    assert findings[0].source == FindingSource.bandit
    assert findings[0].severity == Severity.high
    assert findings[0].metadata_["file_id"] == str(ids["app.py"])

    fn = (
        db.execute(
            select(FunctionAnalysis).where(FunctionAnalysis.scan_id == scan.id)
        )
        .scalars()
        .one()
    )
    assert fn.status == FunctionStatus.skipped
    assert fn.graph is not None
    assert all(node["attention"] is None for node in fn.graph["nodes"])
    assert fn.risk_probability is None
    assert fn.risk_band is None
    assert fn.model_version is None

    summary = row.summary
    assert summary["findings_total"] == 1
    assert summary["functions_total"] == 1
    assert summary["functions_skipped"] == 1
    model_diags = [
        diag for diag in summary["diagnostics"] if diag["code"] == "MODEL_UNAVAILABLE"
    ]
    assert len(model_diags) == 1
    assert model_diags[0]["severity"] == "warning"
    assert model_diags[0]["stage"] == "scoring"


def test_scorer_unexpected_loader_error_treated_as_model_unavailable(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("main.c", "c", "int f(){return 1;}\n")])
    monkeypatch.setattr(
        tasks_module,
        "analyze_cpp_files",
        lambda files, max_functions=None: [
            _cag_ok(files[0].file_id, files[0].filename)
        ],
    )
    monkeypatch.setattr(
        tasks_module, "run_sast", _fake_sast()
    )
    monkeypatch.setattr(
        tasks_module,
        "load_scorer",
        lambda path: (_ for _ in ()).throw(RuntimeError("corrupt artifact")),
    )

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    assert any(
        diag["code"] == "MODEL_UNAVAILABLE" for diag in row.summary["diagnostics"]
    )


def test_per_function_scorer_failure_does_not_abort_others(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(
        db,
        user,
        [
            ("a.c", "c", "int a(){return 1;}\n"),
            ("b.c", "c", "int b(){return 2;}\n"),
        ],
    )

    def fake_cag(files, max_functions=None):
        return [
            _cag_ok(files[0].file_id, files[0].filename, "a"),
            _cag_ok(files[1].file_id, files[1].filename, "b"),
        ]

    def score_fn(inputs):
        # Return a score only for the first function; second gets SCORE_FAILED.
        first = inputs[0]
        return [
            _Score(
                first.key,
                attention={"n0": 0.6, "n1": 0.4},
                probability=0.2,
                band="low",
            )
        ]

    scorer = _StubScorer(score_fn)
    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast())
    monkeypatch.setattr(tasks_module, "analyze_cpp_files", fake_cag)
    monkeypatch.setattr(tasks_module, "load_scorer", lambda path: scorer)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    functions = (
        db.execute(
            select(FunctionAnalysis)
            .where(FunctionAnalysis.scan_id == scan.id)
            .order_by(FunctionAnalysis.function_name.asc())
        )
        .scalars()
        .all()
    )
    assert len(functions) == 2
    first, second = functions
    assert first.status == FunctionStatus.scored
    assert first.risk_band == RiskBand.low
    assert second.status == FunctionStatus.failed
    assert second.graph is None
    assert second.risk_probability is None
    assert second.risk_band is None
    assert second.top_nodes == []
    assert any(diag["code"] == "SCORE_FAILED" for diag in second.diagnostics)
    assert row.summary["functions_scored"] == 1
    assert row.summary["functions_failed"] == 1
    assert any(
        diag["code"] == "SCORE_FAILED" for diag in row.summary["diagnostics"]
    )


def test_scorer_batch_exception_marks_all_failed(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("main.c", "c", "int f(){return 1;}\n")])
    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast())
    monkeypatch.setattr(
        tasks_module,
        "analyze_cpp_files",
        lambda files, max_functions=None: [
            _cag_ok(files[0].file_id, files[0].filename)
        ],
    )

    def explode(inputs):
        raise RuntimeError("inference blew up")

    scorer = _StubScorer(explode)
    monkeypatch.setattr(tasks_module, "load_scorer", lambda path: scorer)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    assert any(
        diag["code"] == "SCORING_FAILED" for diag in row.summary["diagnostics"]
    )
    fn = (
        db.execute(
            select(FunctionAnalysis).where(FunctionAnalysis.scan_id == scan.id)
        )
        .scalars()
        .one()
    )
    assert fn.status == FunctionStatus.failed
    assert fn.graph is None
    assert any(diag["code"] == "SCORE_FAILED" for diag in fn.diagnostics)


def test_model_unavailable_sets_only_pending_graph_functions_skipped(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(
        db,
        user,
        [
            ("a.c", "c", "int a(){return 1;}\n"),
            ("b.c", "c", "int b(){return 2;}\n"),
        ],
    )

    def fake_cag(files, max_functions=None):
        return [
            _cag_ok(files[0].file_id, files[0].filename, "a"),
            CagFunctionResult(
                file_id=files[1].file_id,
                filename=files[1].filename,
                function_name="b",
                start_line=1,
                end_line=1,
                status="skipped",
                graph=None,
                warnings=[CagWarning("UNSUPPORTED_CONSTRUCT", "goto")],
            ),
        ]

    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast())
    monkeypatch.setattr(tasks_module, "analyze_cpp_files", fake_cag)
    monkeypatch.setattr(
        tasks_module,
        "load_scorer",
        lambda path: (_ for _ in ()).throw(ModelUnavailable("no model")),
    )

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    functions = {
        fn.function_name: fn
        for fn in db.execute(
            select(FunctionAnalysis).where(FunctionAnalysis.scan_id == scan.id)
        )
        .scalars()
        .all()
    }
    assert functions["a"].status == FunctionStatus.skipped
    assert functions["a"].graph is not None
    assert all(node["attention"] is None for node in functions["a"].graph["nodes"])
    assert functions["b"].status == FunctionStatus.skipped
    assert functions["b"].graph is None
    assert row.summary["functions_skipped"] == 2
    assert row.summary["functions_total"] == 2


# ---------------------------------------------------------------------------
# Tool / stage failure handling
# ---------------------------------------------------------------------------


def test_tool_failure_yields_partial(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("app.py", "python", "print('hi')\n")])
    tools = {
        "bandit": ToolStatus(rerun=False, ok=False, version=None, error="missing"),
        "semgrep": ToolStatus(rerun=True, ok=True, version="1.0", error=None),
    }
    diagnostics = [
        AnalysisDiagnostic(
            code="TOOL_MISSING",
            severity="error",
            message="Bandit is not available",
            details={"tool": "bandit"},
        )
    ]
    monkeypatch.setattr(
        tasks_module,
        "run_sast",
        _fake_sast(tools=tools, diagnostics=diagnostics),
    )

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    assert row.stage == "done"
    codes = [diag["code"] for diag in row.summary["diagnostics"]]
    assert codes.count("TOOL_MISSING") == 1
    assert "TOOL_FAILED" not in codes


def test_tool_status_failure_without_diagnostic_is_synthesized(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("app.py", "python", "print('hi')\n")])
    tools = {
        "bandit": ToolStatus(rerun=True, ok=True, version="1.0", error=None),
        "semgrep": ToolStatus(rerun=False, ok=False, version=None, error="boom"),
    }
    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast(tools=tools))

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    tool_diags = [
        diag for diag in row.summary["diagnostics"] if diag["code"] == "TOOL_FAILED"
    ]
    assert len(tool_diags) == 1
    assert tool_diags[0]["details"] == {"tool": "semgrep"}


def test_sast_exception_continues_to_cag_and_partial(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("main.c", "c", "int f(){return 1;}\n")])

    def explode(files, workdir):
        raise RuntimeError("sast exploded")

    monkeypatch.setattr(tasks_module, "run_sast", explode)
    monkeypatch.setattr(
        tasks_module,
        "analyze_cpp_files",
        lambda files, max_functions=None: [
            _cag_ok(files[0].file_id, files[0].filename)
        ],
    )
    monkeypatch.setattr(
        tasks_module,
        "load_scorer",
        lambda path: (_ for _ in ()).throw(ModelUnavailable("no model")),
    )

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    codes = {diag["code"] for diag in row.summary["diagnostics"]}
    assert "SAST_FAILED" in codes
    assert "MODEL_UNAVAILABLE" in codes
    assert row.summary["findings_total"] == 0
    assert row.summary["functions_total"] == 1


def test_sast_exception_without_any_usable_output_is_failed(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("app.py", "python", "print('hi')\n")])

    def explode(files, workdir):
        raise RuntimeError("sast exploded")

    monkeypatch.setattr(tasks_module, "run_sast", explode)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.failed
    assert row.stage == "failed"
    assert row.progress == 100
    assert row.completed_at is not None
    assert row.error_message
    assert any(
        diag["code"] == "SAST_FAILED" and diag["severity"] == "error"
        for diag in row.summary["diagnostics"]
    )


def test_cag_exception_adds_cag_failed_and_continues(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("main.c", "c", "int f(){return 1;}\n")])
    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast())

    def explode(files, max_functions=None):
        raise RuntimeError("cag exploded")

    monkeypatch.setattr(tasks_module, "analyze_cpp_files", explode)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    assert any(
        diag["code"] == "CAG_FAILED" and diag["stage"] == "cag"
        for diag in row.summary["diagnostics"]
    )


def test_cag_skipped_and_failed_functions_become_partial(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("main.c", "c", "int f(){return 1;}\n")])

    def fake_cag(files, max_functions=None):
        file_id = files[0].file_id
        return [
            CagFunctionResult(
                file_id=file_id,
                filename="main.c",
                function_name="skipped_fn",
                start_line=1,
                end_line=1,
                status="skipped",
                graph=None,
                warnings=[CagWarning("UNSUPPORTED_CONSTRUCT", "Unsupported: goto")],
            ),
            CagFunctionResult(
                file_id=file_id,
                filename="main.c",
                function_name="failed_fn",
                start_line=3,
                end_line=5,
                status="failed",
                graph=None,
                warnings=[
                    CagWarning("CONSTRUCTION_FAILED", "Graph construction failed")
                ],
            ),
        ]

    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast())
    monkeypatch.setattr(tasks_module, "analyze_cpp_files", fake_cag)

    def fail_if_called(path):
        raise AssertionError("scorer must not load when no graph is pending")

    monkeypatch.setattr(tasks_module, "load_scorer", fail_if_called)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    functions = {
        fn.function_name: fn
        for fn in db.execute(
            select(FunctionAnalysis).where(FunctionAnalysis.scan_id == scan.id)
        )
        .scalars()
        .all()
    }
    assert functions["skipped_fn"].status == FunctionStatus.skipped
    assert functions["skipped_fn"].graph is None
    diag = functions["skipped_fn"].diagnostics[0]
    assert diag["code"] == "UNSUPPORTED_CONSTRUCT"
    assert diag["stage"] == "cag"
    assert diag["filename"] == "main.c"
    assert diag["function_name"] == "skipped_fn"
    assert functions["failed_fn"].status == FunctionStatus.failed
    assert functions["failed_fn"].graph is None
    assert row.summary["functions_skipped"] == 1
    assert row.summary["functions_failed"] == 1
    codes = [diag["code"] for diag in row.summary["diagnostics"]]
    assert "UNSUPPORTED_CONSTRUCT" in codes
    assert "CONSTRUCTION_FAILED" in codes


def test_findings_capped_and_intake_diagnostics_preserved(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()

    def fake_sast(files, workdir):
        del workdir
        return SastOutcome(
            findings=[_raw_finding(files[0].id)],
            diagnostics=[
                AnalysisDiagnostic(
                    code="FINDINGS_CAPPED",
                    severity="warning",
                    message="Findings were capped at 1.",
                    details={"max_findings": 1, "total_findings": 2},
                )
            ],
            tools=_ok_tools(),
            findings_capped=True,
        )

    intake_diag = {
        "code": "UNSUPPORTED_FILE",
        "severity": "warning",
        "stage": "detecting",
        "message": "Skipped unsupported file",
        "file_id": None,
        "filename": "notes.txt",
        "function_name": None,
        "details": None,
    }
    scan, _ = _make_scan(
        db,
        user,
        [("app.py", "python", "password = 'x'\n")],
        files_skipped=1,
        diagnostics=[intake_diag],
    )
    monkeypatch.setattr(tasks_module, "run_sast", fake_sast)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    assert row.summary["files_scanned"] == 1
    assert row.summary["files_skipped"] == 1
    assert row.summary["files_total"] == 2
    assert row.summary["findings_capped"] is True
    codes = [diag["code"] for diag in row.summary["diagnostics"]]
    assert "UNSUPPORTED_FILE" in codes
    assert "FINDINGS_CAPPED" in codes


# ---------------------------------------------------------------------------
# Unhandled failure, checkpoints, no-op inputs
# ---------------------------------------------------------------------------


def test_unhandled_exception_terminalizes_failed_with_worker_error(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("app.py", "python", "print('hi')\n")])
    monkeypatch.setattr(tasks_module, "run_sast", _fake_sast())

    def explode_summary(*args, **kwargs):
        raise RuntimeError("summary exploded")

    monkeypatch.setattr(tasks_module, "compute_summary", explode_summary)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.failed
    assert row.stage == "failed"
    assert row.progress == 100
    assert row.completed_at is not None
    assert row.error_message == tasks_module.ERROR_INTERNAL
    worker_diags = [
        diag for diag in row.summary["diagnostics"] if diag["code"] == "WORKER_ERROR"
    ]
    assert len(worker_diags) == 1
    assert worker_diags[0]["severity"] == "error"
    assert worker_diags[0]["stage"] == "failed"
    assert worker_diags[0]["details"] == {"error": "RuntimeError"}


def test_unhandled_exception_with_committed_outputs_becomes_partial(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, ids = _make_scan(db, user, [("app.py", "python", "password = 'x'\n")])
    real_compute = tasks_module.compute_summary
    calls = {"count": 0}

    def fake_sast(files, workdir):
        del workdir
        return SastOutcome(
            findings=[_raw_finding(files[0].id)],
            diagnostics=[],
            tools=_ok_tools(),
        )

    def flaky_summary(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("late failure")
        return real_compute(*args, **kwargs)

    monkeypatch.setattr(tasks_module, "run_sast", fake_sast)
    monkeypatch.setattr(tasks_module, "compute_summary", flaky_summary)

    tasks_module.process_scan(str(scan.id))

    row = _reload(db, scan.id)
    assert row.status == ScanStatus.partial
    assert row.stage == "done"
    assert row.progress == 100
    assert row.completed_at is not None
    assert any(
        diag["code"] == "WORKER_ERROR" for diag in row.summary["diagnostics"]
    )
    findings = (
        db.execute(select(Finding).where(Finding.scan_id == scan.id)).scalars().all()
    )
    assert len(findings) == 1
    assert findings[0].file_id == ids["app.py"]
    assert row.summary["findings_total"] == 1


def test_progress_checkpoints_are_committed_before_stages(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.db import SessionLocal

    user = user_factory()
    scan, _ = _make_scan(db, user, [("main.c", "c", "int f(){return 1;}\n")])
    observed: list[tuple[str | None, int, ScanStatus]] = []

    def snapshot() -> tuple[str | None, int, ScanStatus]:
        probe = SessionLocal()
        try:
            row = probe.get(Scan, scan.id)
            assert row is not None
            return row.stage, row.progress, row.status
        finally:
            probe.close()

    def fake_sast(files, workdir):
        observed.append(snapshot())
        return SastOutcome(findings=[], diagnostics=[], tools=_ok_tools())

    def fake_cag(files, max_functions=None):
        observed.append(snapshot())
        return [_cag_ok(files[0].file_id, files[0].filename)]

    class _Scorer:
        model_version = "v1"

        def score_graphs(self, inputs):
            observed.append(snapshot())
            return [
                _Score(
                    inputs[0].key,
                    attention={"n0": 0.5, "n1": 0.5},
                    model_version="v1",
                )
            ]

    real_compute = tasks_module.compute_summary

    def spy_compute(*args, **kwargs):
        observed.append(snapshot())
        return real_compute(*args, **kwargs)

    monkeypatch.setattr(tasks_module, "run_sast", fake_sast)
    monkeypatch.setattr(tasks_module, "analyze_cpp_files", fake_cag)
    monkeypatch.setattr(tasks_module, "load_scorer", lambda path: _Scorer())
    monkeypatch.setattr(tasks_module, "compute_summary", spy_compute)

    tasks_module.process_scan(str(scan.id))

    assert observed == [
        ("sast", 20, ScanStatus.running),
        ("cag", 50, ScanStatus.running),
        ("scoring", 70, ScanStatus.running),
        ("summarizing", 90, ScanStatus.running),
    ]
    row = _reload(db, scan.id)
    assert row.status == ScanStatus.completed
    assert row.stage == "done"
    assert row.progress == 100


def test_missing_invalid_deleted_and_terminal_scans_are_skipped(
    db: Session, user_factory
) -> None:
    user = user_factory()
    tasks_module.process_scan("not-a-uuid")
    tasks_module.process_scan(str(uuid.uuid4()))

    done, _ = _make_scan(
        db, user, [("app.py", "python", "print('hi')\n")], status=ScanStatus.completed
    )
    before_summary = dict(done.summary)
    tasks_module.process_scan(str(done.id))
    row = _reload(db, done.id)
    assert row.status == ScanStatus.completed
    assert row.summary == before_summary


def test_temp_dir_cleaned_up_when_pipeline_errors(
    db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory()
    scan, _ = _make_scan(db, user, [("app.py", "python", "print('hi')\n")])
    holder: dict[str, Path] = {}
    real_mkdtemp = tasks_module.tempfile.mkdtemp

    def spy_mkdtemp(*args, **kwargs):
        created = Path(real_mkdtemp(*args, **kwargs))
        holder["path"] = created
        return str(created)

    def explode(files, workdir):
        assert Path(workdir).exists()
        raise RuntimeError("boom")

    monkeypatch.setattr(tasks_module.tempfile, "mkdtemp", spy_mkdtemp)
    monkeypatch.setattr(tasks_module, "run_sast", explode)

    tasks_module.process_scan(str(scan.id))

    assert "path" in holder
    assert not holder["path"].exists()
    row = _reload(db, scan.id)
    assert row.status == ScanStatus.failed
