"""Meta API tests (W7): model card availability, rules summary, safe failures."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.schemas import ModelCard, ModelCardResponse
from app.services import meta_service
from tests.results.helpers import FIXTURES_DIR, load_fixture


def _write_card(directory: Path, payload) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "model-card.json"
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _configure_dirs(monkeypatch, artifact_dir: Path, rules_dir: Path) -> None:
    monkeypatch.setattr(settings, "model_artifact_dir", artifact_dir)
    monkeypatch.setattr(settings, "semgrep_rules_dir", rules_dir)


def test_meta_model_card_available_with_fixture_card(
    client: TestClient, monkeypatch, tmp_path: Path
) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir()
    shutil.copyfile(
        FIXTURES_DIR / "sample-model-card.json",
        artifact_dir / "model-card.json",
    )
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    _configure_dirs(monkeypatch, artifact_dir, rules_dir)
    monkeypatch.setattr(
        meta_service,
        "find_spec",
        lambda name: object() if name == "bandit" else None,
    )

    response = client.get("/api/v1/meta/model-card")
    assert response.status_code == 200, response.text
    body = response.json()
    parsed = ModelCardResponse.model_validate(body)
    assert parsed.available is True
    assert parsed.model_version == "cag-gnn-v1"
    assert parsed.graph_mode == "full"
    assert parsed.model_card is not None
    assert isinstance(parsed.model_card, ModelCard)
    assert parsed.model_card.model_version == "cag-gnn-v1"
    assert parsed.model_card.citation.paper.startswith("Devign")
    assert parsed.model_card.citation.doi == "10.48550/arXiv.1909.03496"
    assert parsed.model_card.evaluation.metrics.accuracy == pytest.approx(0.1234)
    assert parsed.model_card.limitations
    assert "fixture" not in body["model_card"]
    assert parsed.rules_summary.bandit_enabled is True
    assert parsed.rules_summary.semgrep_rule_count == 0
    assert str(tmp_path) not in response.text


def test_meta_model_card_is_public(client: TestClient, monkeypatch, tmp_path: Path) -> None:
    artifact_dir = tmp_path / "missing-artifacts"
    rules_dir = tmp_path / "missing-rules"
    _configure_dirs(monkeypatch, artifact_dir, rules_dir)

    response = client.get("/api/v1/meta/model-card")
    assert response.status_code == 200
    assert response.json()["available"] is False


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        "[]",
        json.dumps({"schema_version": "model-card-1"}),
        json.dumps({"schema_version": "model-card-1", "model_version": 123}),
    ],
)
def test_meta_model_card_invalid_or_missing_returns_unavailable(
    client: TestClient, monkeypatch, tmp_path: Path, payload: str
) -> None:
    artifact_dir = tmp_path / "artifacts"
    _write_card(artifact_dir, payload)
    rules_dir = tmp_path / "rules"
    _configure_dirs(monkeypatch, artifact_dir, rules_dir)
    monkeypatch.setattr(meta_service, "find_spec", lambda name: None)

    response = client.get("/api/v1/meta/model-card")
    assert response.status_code == 200, response.text
    body = response.json()
    parsed = ModelCardResponse.model_validate(body)
    assert parsed.available is False
    assert parsed.model_version is None
    assert parsed.model_card is None
    assert parsed.graph_mode is None
    assert parsed.rules_summary.bandit_enabled is False
    assert parsed.rules_summary.semgrep_rule_count == 0
    # No path or parser error detail leaks into the response.
    assert "model-card.json" not in response.text
    assert str(tmp_path) not in response.text
    assert "Traceback" not in response.text


def test_meta_model_card_missing_directory_returns_unavailable(
    client: TestClient, monkeypatch, tmp_path: Path
) -> None:
    _configure_dirs(
        monkeypatch, tmp_path / "no-such-artifacts", tmp_path / "no-such-rules"
    )
    response = client.get("/api/v1/meta/model-card")
    assert response.status_code == 200
    assert response.json() == {
        "available": False,
        "model_version": None,
        "model_card": None,
        "graph_mode": None,
        "rules_summary": {
            "bandit_enabled": meta_service.find_spec("bandit") is not None,
            "semgrep_rule_count": 0,
        },
    }


def test_meta_rules_summary_counts_valid_yaml_rules_only(tmp_path: Path) -> None:
    rules_dir = tmp_path / "rules"
    (rules_dir / "nested").mkdir(parents=True)
    (rules_dir / "nested" / "one.yaml").write_text(
        "rules:\n  - id: a\n  - id: b\n", encoding="utf-8"
    )
    (rules_dir / "two.yml").write_text(
        "rules:\n  - id: c\n  - id: d\n  - id: e\n", encoding="utf-8"
    )
    (rules_dir / "invalid.yaml").write_text("rules: [unterminated\n", encoding="utf-8")
    (rules_dir / "ignored.txt").write_text("rules:\n  - id: f\n", encoding="utf-8")
    (rules_dir / "no-rules.yaml").write_text("other: true\n", encoding="utf-8")
    (rules_dir / "rules-not-list.yaml").write_text(
        "rules:\n  id: single\n", encoding="utf-8"
    )
    (rules_dir / "scalar.yaml").write_text("- just\n- a\n- list\n", encoding="utf-8")

    summary = meta_service.load_rules_summary(rules_dir)
    assert summary.semgrep_rule_count == 5
    assert summary.bandit_enabled == (meta_service.find_spec("bandit") is not None)

    missing = meta_service.load_rules_summary(tmp_path / "absent")
    assert missing.semgrep_rule_count == 0


def test_meta_endpoint_serves_rules_summary_from_settings(
    client: TestClient, monkeypatch, tmp_path: Path
) -> None:
    artifact_dir = tmp_path / "artifacts"
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "rules.yaml").write_text(
        "rules:\n  - id: a\n  - id: b\n  - id: c\n  - id: d\n", encoding="utf-8"
    )
    _configure_dirs(monkeypatch, artifact_dir, rules_dir)
    monkeypatch.setattr(
        meta_service,
        "find_spec",
        lambda name: object() if name == "bandit" else None,
    )

    response = client.get("/api/v1/meta/model-card")
    assert response.status_code == 200
    assert response.json()["rules_summary"] == {
        "bandit_enabled": True,
        "semgrep_rule_count": 4,
    }


def test_meta_load_model_card_bundle_reports_fixture_flag(tmp_path: Path) -> None:
    fixture_payload = load_fixture("sample-model-card.json")
    fixture_dir = tmp_path / "fixture"
    _write_card(fixture_dir, fixture_payload)
    card, is_fixture = meta_service.load_model_card_bundle(fixture_dir)
    assert card is not None
    assert is_fixture is True
    assert card.model_version == "cag-gnn-v1"

    real_payload = dict(fixture_payload)
    real_payload.pop("fixture", None)
    real_payload["title"] = "CodeGuardian AI CAG-GNN v1"
    real_dir = tmp_path / "real"
    _write_card(real_dir, real_payload)
    card, is_fixture = meta_service.load_model_card_bundle(real_dir)
    assert card is not None
    assert is_fixture is False
    assert card.title == "CodeGuardian AI CAG-GNN v1"

    missing_dir = tmp_path / "missing"
    assert meta_service.load_model_card_bundle(missing_dir) == (None, False)
    assert meta_service.load_model_card(missing_dir) is None
