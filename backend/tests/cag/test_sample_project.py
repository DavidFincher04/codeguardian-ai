"""Sample-project golden tests for CAG on fixtures/sample-project C files."""

from __future__ import annotations

from pathlib import Path

from app.analysis.cag import CagFile, analyze_cpp_files
from tests.cag.invariants import assert_graph_invariants
from tests.cag.util import warning_codes

SAMPLE_PROJECT = Path(__file__).resolve().parents[3] / "fixtures" / "sample-project"

EXPECTED_BUFFER = [
    ("copy_name", 8, 10, "ok", []),
    ("read_line", 12, 14, "ok", []),
    ("format_path", 16, 18, "ok", []),
    ("weight", 20, 28, "ok", []),
    ("classify_buffer", 30, 57, "ok", []),
    ("cleanup_example", 59, 66, "skipped", ["UNSUPPORTED_CONSTRUCT"]),
]

EXPECTED_SAFE = [
    ("clamp_int", 6, 14, "ok", []),
    ("bounded_copy", 16, 25, "ok", []),
    ("count_down", 27, 34, "ok", []),
]


def _sample_files() -> list[CagFile]:
    files: list[CagFile] = []
    for path in sorted(SAMPLE_PROJECT.iterdir()):
        if path.suffix not in {".c", ".h", ".cpp", ".hpp", ".cc", ".cxx"}:
            continue
        files.append(
            CagFile(
                file_id=path.name,
                filename=path.name,
                language="cpp" if path.suffix in {".cpp", ".hpp", ".cc", ".cxx"} else "c",
                content=path.read_text(encoding="utf-8"),
            )
        )
    return files


def test_sample_project_c_files_produce_valid_graphs_or_documented_skips() -> None:
    files = _sample_files()
    assert {f.filename for f in files} == {"buffer.c", "safe.c"}
    results = analyze_cpp_files(files)
    assert results

    by_file: dict[str, list[tuple[str, int, int, str, list[str]]]] = {}
    for result in results:
        by_file.setdefault(result.filename, []).append(
            (
                result.function_name,
                result.start_line,
                result.end_line,
                result.status,
                [w.code for w in result.warnings],
            )
        )

    assert by_file["buffer.c"] == EXPECTED_BUFFER
    assert by_file["safe.c"] == EXPECTED_SAFE

    for result in results:
        if result.status == "ok":
            assert result.graph is not None
            assert result.warnings == []
            assert result.graph["mode"] == "full"
            assert result.graph["warnings"] == []
            assert_graph_invariants(result.graph)
            # Every ok sample function schema-validates via the invariant
            # checker, including plain-primitive/no-attention rules.
            assert result.graph["stats"]["node_count"] == len(result.graph["nodes"])
            assert result.graph["stats"]["total_edges"] == len(result.graph["edges"])
            assert set(result.graph["stats"]["edge_counts"]) == {
                "ast",
                "cfg",
                "control",
                "data",
                "dom",
                "postdom",
            }
        else:
            assert result.status == "skipped"
            assert result.graph is None
            assert [w.code for w in result.warnings] == ["UNSUPPORTED_CONSTRUCT"]

    cleanup = next(r for r in results if r.function_name == "cleanup_example")
    assert cleanup.warnings[0].message == "Unsupported construct: goto"
    # No nondeterminism across repeated runs.
    again = analyze_cpp_files(files)
    assert [
        (r.file_id, r.filename, r.function_name, r.start_line, r.end_line, r.status, r.graph, [w.code for w in r.warnings])
        for r in results
    ] == [
        (r.file_id, r.filename, r.function_name, r.start_line, r.end_line, r.status, r.graph, [w.code for w in r.warnings])
        for r in again
    ]


def test_sample_project_lite_mode_is_valid_and_drops_data_edges() -> None:
    results = analyze_cpp_files(_sample_files(), mode="lite")
    assert len(results) == len(EXPECTED_BUFFER) + len(EXPECTED_SAFE)
    for result in results:
        if result.status != "ok":
            assert result.function_name == "cleanup_example"
            assert warning_codes(result) == ["UNSUPPORTED_CONSTRUCT"]
            continue
        assert result.graph is not None
        assert result.graph["mode"] == "lite"
        assert result.graph["stats"]["edge_counts"]["data"] == 0
        assert all(e["type"] != "data" for e in result.graph["edges"])
        assert_graph_invariants(result.graph)
