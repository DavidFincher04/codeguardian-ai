"""W6 inference and artifact contract tests."""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import torch

from app.analysis.ml import (
    GraphInput,
    ModelUnavailable,
    artifact_status,
    load_scorer,
)
from app.analysis.ml.artifact import load_artifact
from app.analysis.ml.model import (
    EDGE_TYPES,
    NODE_KINDS,
    GraphEncodingError,
    encode_graph,
    forward_encoded,
)
from app.analysis.ml.predict import TorchScorer
from app.schemas.results import ModelCard

REPO_ROOT = Path(__file__).resolve().parents[3]
ARTIFACT_DIR = REPO_ROOT / "ml" / "artifacts" / "cag-gnn-v1"
SAMPLE_GRAPH_PATH = REPO_ROOT / "fixtures" / "sample-graph.json"
REQUIRED_FILES = ("model.pt", "vocab.json", "config.json", "thresholds.json")


def _sample_graph() -> dict[str, Any]:
    return json.loads(SAMPLE_GRAPH_PATH.read_text(encoding="utf-8"))["graph"]


def _thresholds() -> dict[str, Any]:
    return json.loads((ARTIFACT_DIR / "thresholds.json").read_text(encoding="utf-8"))


def _copy_artifact(tmp_path: Path) -> Path:
    target = tmp_path / "artifact"
    shutil.copytree(ARTIFACT_DIR, target)
    return target


def test_artifact_contains_all_seven_files() -> None:
    names = {path.name for path in ARTIFACT_DIR.iterdir() if path.is_file()}
    expected = {
        "model.pt",
        "vocab.json",
        "config.json",
        "thresholds.json",
        "metrics.json",
        "model-card.json",
        "manifest.json",
    }
    assert expected <= names


def test_manifest_hashes_match_required_files() -> None:
    manifest = json.loads((ARTIFACT_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["artifact_version"] == "cag-gnn-v1"
    assert set(manifest["files"]) == set(REQUIRED_FILES)
    for name in REQUIRED_FILES:
        digest = hashlib.sha256((ARTIFACT_DIR / name).read_bytes()).hexdigest()
        assert manifest["files"][name] == digest


def test_model_card_validates_against_schema() -> None:
    payload = json.loads(
        (ARTIFACT_DIR / "model-card.json").read_text(encoding="utf-8")
    )
    card = ModelCard.model_validate(payload)
    assert card.model_version == "cag-gnn-v1"
    assert card.evaluation.split == "test"


def test_model_pt_is_weights_only_state_dict() -> None:
    state = torch.load(
        ARTIFACT_DIR / "model.pt", map_location="cpu", weights_only=True
    )
    assert isinstance(state, dict) and state
    assert all(isinstance(value, torch.Tensor) for value in state.values())


def test_load_scorer_ok_and_artifact_status_truthful() -> None:
    scorer = load_scorer(ARTIFACT_DIR)
    assert scorer.model_version == "cag-gnn-v1"
    status = artifact_status(ARTIFACT_DIR)
    assert status.ok is True
    assert status.model_version == "cag-gnn-v1"
    assert status.detail is None


def test_missing_artifact_dir_raises_and_status_reports_failure(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist"
    with pytest.raises(ModelUnavailable):
        load_scorer(missing)
    status = artifact_status(missing)
    assert status.ok is False
    assert status.model_version is None
    assert status.detail


def test_missing_required_file_raises_model_unavailable(tmp_path: Path) -> None:
    artifact = _copy_artifact(tmp_path)
    (artifact / "model.pt").unlink()
    with pytest.raises(ModelUnavailable):
        load_scorer(artifact)
    status = artifact_status(artifact)
    assert status.ok is False
    assert status.model_version is None
    assert "model.pt" in (status.detail or "")


def test_tampered_file_checksum_mismatch(tmp_path: Path) -> None:
    artifact = _copy_artifact(tmp_path)
    thresholds_path = artifact / "thresholds.json"
    thresholds_path.write_text(
        thresholds_path.read_text(encoding="utf-8") + "\n", encoding="utf-8"
    )
    with pytest.raises(ModelUnavailable):
        load_scorer(artifact)
    status = artifact_status(artifact)
    assert status.ok is False
    assert status.model_version is None
    assert "thresholds.json" in (status.detail or "")


def test_invalid_manifest_raises_model_unavailable(tmp_path: Path) -> None:
    artifact = _copy_artifact(tmp_path)
    (artifact / "manifest.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ModelUnavailable):
        load_scorer(artifact)
    assert artifact_status(artifact).ok is False


def test_score_sample_graph_contract() -> None:
    scorer = load_scorer(ARTIFACT_DIR)
    graph = _sample_graph()
    scores = scorer.score_graphs([GraphInput(key="fn-1", graph=graph)])
    assert len(scores) == 1
    score = scores[0]
    assert score.key == "fn-1"
    assert 0.0 <= score.risk_probability <= 1.0
    assert score.risk_band in {"low", "medium", "high"}
    thresholds = _thresholds()
    probability = score.risk_probability
    if probability < thresholds["low_max"]:
        expected_band = "low"
    elif probability < thresholds["high_min"]:
        expected_band = "medium"
    else:
        expected_band = "high"
    assert score.risk_band == expected_band
    assert score.model_version == "cag-gnn-v1"
    node_ids = [node["id"] for node in graph["nodes"]]
    assert list(score.attention.keys()) == node_ids
    assert all(0.0 <= weight <= 1.0 for weight in score.attention.values())
    assert sum(score.attention.values()) == pytest.approx(1.0, abs=1e-5)


def test_scoring_is_deterministic() -> None:
    scorer = load_scorer(ARTIFACT_DIR)
    graph = _sample_graph()
    first = scorer.score_graphs([GraphInput(key="a", graph=graph)])[0]
    second = scorer.score_graphs([GraphInput(key="a", graph=graph)])[0]
    assert first == second


def test_attention_matches_original_graph_node_order_for_subsets() -> None:
    graph = _sample_graph()
    subset = copy.deepcopy(graph)
    # Keep only a few node kinds and ast/cfg edges, plus one isolated node.
    subset["nodes"] = subset["nodes"][:5]
    node_ids = {node["id"] for node in subset["nodes"]}
    subset["edges"] = [
        edge
        for edge in subset["edges"]
        if edge["source"] in node_ids
        and edge["target"] in node_ids
        and edge["type"] in {"ast", "cfg"}
    ]
    scorer = load_scorer(ARTIFACT_DIR)
    scores = scorer.score_graphs(
        [
            GraphInput(key="full", graph=graph),
            GraphInput(key="subset", graph=subset),
        ]
    )
    assert [score.key for score in scores] == ["full", "subset"]
    assert list(scores[1].attention) == [node["id"] for node in subset["nodes"]]
    assert sum(scores[1].attention.values()) == pytest.approx(1.0, abs=1e-5)
    assert 0.0 <= scores[1].risk_probability <= 1.0


def test_zero_edge_and_lite_graphs_score() -> None:
    graph = _sample_graph()
    graph["mode"] = "lite"
    graph["edges"] = []
    scorer = load_scorer(ARTIFACT_DIR)
    score = scorer.score_graphs([GraphInput(key="lite", graph=graph)])[0]
    assert 0.0 <= score.risk_probability <= 1.0
    assert set(score.attention) == {node["id"] for node in graph["nodes"]}


def test_batching_and_input_order_are_preserved() -> None:
    from app.analysis.ml.predict import TorchScorer
    from app.analysis.ml.artifact import load_artifact

    artifact = load_artifact(ARTIFACT_DIR)
    batched = TorchScorer(artifact, batch_size=3)
    single = TorchScorer(artifact, batch_size=1)

    base = _sample_graph()
    graphs = [copy.deepcopy(base) for _ in range(4)]
    graphs[1]["nodes"] = graphs[1]["nodes"][::2]
    kept = {node["id"] for node in graphs[1]["nodes"]}
    graphs[1]["edges"] = [
        edge
        for edge in graphs[1]["edges"]
        if edge["source"] in kept and edge["target"] in kept
    ]
    graphs[2]["edges"] = [edge for edge in graphs[2]["edges"] if edge["type"] == "ast"]
    inputs = [GraphInput(key=f"k{i}", graph=graph) for i, graph in enumerate(graphs)]

    batched_scores = batched.score_graphs(inputs)
    reversed_scores = batched.score_graphs(list(reversed(inputs)))
    single_scores = single.score_graphs(inputs)

    assert [score.key for score in batched_scores] == ["k0", "k1", "k2", "k3"]
    assert [score.key for score in reversed_scores] == ["k3", "k2", "k1", "k0"]
    for left, right, reference in zip(batched_scores, reversed_scores[::-1], single_scores):
        assert left.key == right.key == reference.key
        assert left.risk_probability == pytest.approx(
            right.risk_probability, abs=1e-6
        )
        assert left.risk_probability == pytest.approx(
            reference.risk_probability, abs=1e-6
        )
        assert left.attention.keys() == right.attention.keys()
        for node_id in left.attention:
            assert left.attention[node_id] == pytest.approx(
                reference.attention[node_id], abs=1e-6
            )


def test_empty_input_returns_empty_list() -> None:
    scorer = load_scorer(ARTIFACT_DIR)
    assert scorer.score_graphs([]) == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda g: g.update({"nodes": []}),
        lambda g: g.update({"nodes": "nope"}),
        lambda g: g.update({"edges": "nope"}),
        lambda g: g["nodes"][0].update({"kind": "not-a-kind"}),
        lambda g: g["nodes"][1].update({"id": g["nodes"][0]["id"]}),
        lambda g: g["nodes"][0].update({"tokens": "nope"}),
        lambda g: g["edges"][0].update({"type": "not-a-type"}),
        lambda g: g["edges"][0].update({"source": "missing-node"}),
        lambda g: g.update({"nodes": ["not-a-mapping"]}),
    ],
)
def test_invalid_graph_raises_graph_encoding_error(mutate: Any) -> None:
    graph = copy.deepcopy(_sample_graph())
    mutate(graph)
    scorer = load_scorer(ARTIFACT_DIR)
    with pytest.raises(GraphEncodingError):
        scorer.score_graphs([GraphInput(key="bad", graph=graph)])


def test_encode_accepts_any_subset_of_kinds_and_edge_types() -> None:
    vocab = json.loads((ARTIFACT_DIR / "vocab.json").read_text(encoding="utf-8"))
    graph = {
        "nodes": [
            {"id": "a", "kind": NODE_KINDS[0], "tokens": []},
            {"id": "b", "kind": NODE_KINDS[-1], "tokens": ["x", "y", "z"]},
        ],
        "edges": [{"source": "a", "target": "b", "type": EDGE_TYPES[-1]}],
    }
    encoded = encode_graph(graph, vocab["token_to_id"], max_tokens=10)
    assert encoded.node_ids == ["a", "b"]
    assert encoded.node_kind_ids.tolist() == [0, len(NODE_KINDS) - 1]
    assert encoded.edge_type.tolist() == [len(EDGE_TYPES) - 1]


def test_config_records_validation_fitted_temperature_calibration() -> None:
    config = json.loads((ARTIFACT_DIR / "config.json").read_text(encoding="utf-8"))
    calibration = config["calibration"]
    assert calibration["method"] == "temperature_scaling"
    assert calibration["fitted_on"] == "validation"
    assert isinstance(calibration["temperature"], float)
    assert calibration["temperature"] > 0.0


def test_thresholds_file_has_exact_contract_keys() -> None:
    thresholds = _thresholds()
    assert set(thresholds) == {"low_max", "high_min", "selected_on"}
    assert thresholds["selected_on"] == "validation"
    assert thresholds["low_max"] < thresholds["high_min"]


def _mutate_config_and_rehash(artifact: Path, mutate: Any) -> None:
    config_path = artifact / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    mutate(config)
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    manifest_path = artifact / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["config.json"] = hashlib.sha256(
        config_path.read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: c.pop("calibration", None),
        lambda c: c.update({"calibration": "nope"}),
        lambda c: c["calibration"].update({"method": "platt"}),
        lambda c: c["calibration"].update({"fitted_on": "test"}),
        lambda c: c["calibration"].update({"temperature": 0.0}),
        lambda c: c["calibration"].update({"temperature": -1.5}),
        lambda c: c["calibration"].update({"temperature": "3.0"}),
        lambda c: c["calibration"].update({"temperature": True}),
        lambda c: c["calibration"].update({"temperature": float("inf")}),
        lambda c: c["calibration"].pop("temperature", None),
    ],
)
def test_invalid_calibration_metadata_rejected(
    tmp_path: Path, mutate: Any
) -> None:
    artifact = _copy_artifact(tmp_path)
    _mutate_config_and_rehash(artifact, mutate)
    with pytest.raises(ModelUnavailable):
        load_scorer(artifact)
    status = artifact_status(artifact)
    assert status.ok is False
    assert status.model_version is None


def test_scorer_applies_temperature_scaling_to_logits() -> None:
    artifact = load_artifact(ARTIFACT_DIR)
    temperature = float(artifact.config["calibration"]["temperature"])
    graph = _sample_graph()
    encoded = [
        encode_graph(
            graph,
            artifact.token_to_id,
            max_tokens=int(artifact.config["max_tokens"]),
            node_kinds=artifact.config["node_kinds"],
            edge_types=artifact.config["edge_types"],
        )
    ]
    with torch.inference_mode():
        raw_logits, _attention, _batch = forward_encoded(artifact.model, encoded)
    raw_logit = float(raw_logits[0])

    calibrated = TorchScorer(artifact).score_graphs(
        [GraphInput(key="fn", graph=graph)]
    )[0]
    assert calibrated.risk_probability == pytest.approx(
        float(torch.sigmoid(torch.tensor(raw_logit / temperature))), abs=1e-6
    )

    identity_config = copy.deepcopy(artifact.config)
    identity_config["calibration"]["temperature"] = 1.0
    uncalibrated_artifact = dataclasses.replace(artifact, config=identity_config)
    uncalibrated = TorchScorer(uncalibrated_artifact).score_graphs(
        [GraphInput(key="fn", graph=graph)]
    )[0]
    assert uncalibrated.risk_probability == pytest.approx(
        float(torch.sigmoid(torch.tensor(raw_logit))), abs=1e-6
    )
    if abs(raw_logit) > 1e-3:
        assert calibrated.risk_probability != pytest.approx(
            uncalibrated.risk_probability, abs=1e-6
        )
