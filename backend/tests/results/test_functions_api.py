"""Functions list and function graph API tests (W7)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.schemas import CagGraph, FunctionGraph, FunctionList
from tests.results.helpers import (
    FIXTURE_GRAPH_FUNCTION_ID,
    FIXTURE_SCAN_ID,
    load_fixture,
    seed_fixture_scan,
)

EXPECTED_ORDER = [
    ("c1000000-0000-4000-8000-000000000001", "buffer.c", "copy_name", 8),
    ("c1000000-0000-4000-8000-000000000002", "buffer.c", "format_path", 16),
    ("c1000000-0000-4000-8000-000000000004", "safe.c", "count_down", 27),
    ("c1000000-0000-4000-8000-000000000003", "buffer.c", "classify_buffer", 30),
    ("c1000000-0000-4000-8000-000000000005", "buffer.c", "cleanup_example", 59),
]


@pytest.fixture
def seeded_scan(db: Session, auth_user, make_scan):
    return seed_fixture_scan(db, make_scan, auth_user, with_graph=True)


def test_functions_list_order_and_no_graph_payload(
    auth_client: TestClient, seeded_scan
) -> None:
    response = auth_client.get(f"/api/v1/scans/{FIXTURE_SCAN_ID}/functions")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 5
    assert len(body["items"]) == 5
    assert "graph" not in body

    actual = [
        (item["id"], item["filename"], item["function_name"], item["start_line"])
        for item in body["items"]
    ]
    assert actual == EXPECTED_ORDER

    for item in body["items"]:
        assert "graph" not in item

    parsed = FunctionList.model_validate(body)
    assert parsed.total == 5
    fixture_items = {
        item["id"]: item
        for item in load_fixture("sample-functions.json")["items"]
    }
    for item in body["items"]:
        expected = fixture_items[item["id"]]
        for key, value in expected.items():
            assert item[key] == value, key
        assert "graph" not in item


def test_functions_list_ordered_tiebreak_by_filename_then_id(
    auth_client: TestClient, db: Session, auth_user, make_scan
) -> None:
    from tests.results.helpers import add_file, add_function

    scan = make_scan(auth_user, status="completed")
    z_file = add_file(db, scan, "z.py", "python")
    a_file = add_file(db, scan, "a.py", "python")
    add_function(
        db,
        scan,
        z_file,
        function_id="f1000000-0000-4000-8000-000000000001",
        function_name="zfn",
        start_line=5,
        commit=False,
    )
    add_function(
        db,
        scan,
        a_file,
        function_id="f1000000-0000-4000-8000-000000000003",
        function_name="afn_high_id",
        start_line=5,
        commit=False,
    )
    add_function(
        db,
        scan,
        a_file,
        function_id="f1000000-0000-4000-8000-000000000002",
        function_name="afn_low_id",
        start_line=5,
        commit=False,
    )
    db.commit()

    response = auth_client.get(f"/api/v1/scans/{scan.id}/functions")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [
        "f1000000-0000-4000-8000-000000000002",
        "f1000000-0000-4000-8000-000000000003",
        "f1000000-0000-4000-8000-000000000001",
    ]


def test_function_graph_returns_stored_graph(
    auth_client: TestClient, seeded_scan
) -> None:
    response = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/functions/"
        f"{FIXTURE_GRAPH_FUNCTION_ID}/graph"
    )
    assert response.status_code == 200, response.text
    body = response.json()
    parsed = FunctionGraph.model_validate(body)
    assert parsed.function.id == FIXTURE_GRAPH_FUNCTION_ID
    assert parsed.function.function_name == "classify_buffer"
    assert parsed.graph is not None
    assert parsed.graph.schema_version == "cag-json-1"
    assert parsed.graph.mode == "full"

    fixture_graph = load_fixture("sample-graph.json")["graph"]
    assert parsed.graph.model_dump(mode="json") == CagGraph.model_validate(
        fixture_graph
    ).model_dump(mode="json")


def test_function_graph_returns_null_when_not_stored(
    auth_client: TestClient, seeded_scan
) -> None:
    function_id = "c1000000-0000-4000-8000-000000000001"
    response = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/functions/{function_id}/graph"
    )
    assert response.status_code == 200
    body = response.json()
    parsed = FunctionGraph.model_validate(body)
    assert parsed.function.id == function_id
    assert parsed.function.filename == "buffer.c"
    assert parsed.graph is None
    assert body["graph"] is None


def test_function_graph_not_found_cases(
    db: Session,
    auth_user,
    auth_client: TestClient,
    other_auth_client: TestClient,
    seeded_scan,
    make_scan,
) -> None:
    # Function exists but belongs to a different scan of the same user.
    other_scan = make_scan(auth_user, status="completed")
    wrong_scan = auth_client.get(
        f"/api/v1/scans/{other_scan.id}/functions/"
        f"{FIXTURE_GRAPH_FUNCTION_ID}/graph"
    )
    assert wrong_scan.status_code == 404
    assert wrong_scan.json() == {
        "error": {
            "code": "NOT_FOUND",
            "message": "Function not found",
            "details": None,
        }
    }

    for function_id in ["not-a-uuid", str(uuid.uuid4())]:
        response = auth_client.get(
            f"/api/v1/scans/{FIXTURE_SCAN_ID}/functions/{function_id}/graph"
        )
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"
        assert response.json()["error"]["message"] == "Function not found"

    # Foreign scans hide behind the ownership 404 before function lookup.
    foreign_scan = make_scan(other_auth_client.user, status="completed")
    foreign = auth_client.get(
        f"/api/v1/scans/{foreign_scan.id}/functions/"
        f"{FIXTURE_GRAPH_FUNCTION_ID}/graph"
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["message"] == "Scan not found"


def test_functions_and_graph_ownership_errors(
    db: Session,
    auth_user,
    auth_client: TestClient,
    other_auth_client: TestClient,
    make_scan,
) -> None:
    foreign_scan = seed_fixture_scan(db, make_scan, other_auth_client.user)

    for path in [
        f"/api/v1/scans/{foreign_scan.id}/functions",
        f"/api/v1/scans/{foreign_scan.id}/functions/"
        f"{FIXTURE_GRAPH_FUNCTION_ID}/graph",
        "/api/v1/scans/not-a-uuid/functions",
    ]:
        response = auth_client.get(path)
        assert response.status_code == 404
        assert response.json() == {
            "error": {
                "code": "NOT_FOUND",
                "message": "Scan not found",
                "details": None,
            }
        }


def test_functions_requires_authentication(app, db: Session, auth_user, make_scan) -> None:
    scan = seed_fixture_scan(db, make_scan, auth_user)
    client = TestClient(app)
    listed = client.get(f"/api/v1/scans/{scan.id}/functions")
    graph = client.get(
        f"/api/v1/scans/{scan.id}/functions/"
        f"{FIXTURE_GRAPH_FUNCTION_ID}/graph"
    )
    assert listed.status_code == 401
    assert graph.status_code == 401


def test_functions_empty_scan(
    auth_client: TestClient, auth_user, make_scan
) -> None:
    scan = make_scan(auth_user, status="completed", summary={})
    response = auth_client.get(f"/api/v1/scans/{scan.id}/functions")
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}
