"""Tests for W6 evaluation helpers: thresholds, calibration, bootstrap, baselines."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
ML_TRAINING_DIR = REPO_ROOT / "ml" / "training"
if str(ML_TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(ML_TRAINING_DIR))

from baselines import (  # noqa: E402
    majority_baseline,
    predict_bag_of_tokens_logistic,
    train_bag_of_tokens_logistic,
)
from evaluate import (  # noqa: E402
    band_counts,
    band_for_thresholds,
    bootstrap_metric_cis,
    calibrated_probabilities,
    fit_temperature,
    per_project_metrics,
    select_thresholds,
)


def _separable_split() -> tuple[list[int], list[float]]:
    labels = [0, 0, 0, 0, 0, 1, 1, 1, 1, 1]
    probabilities = [0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99]
    return labels, probabilities


def test_select_thresholds_uses_balanced_accuracy_and_orders_low_max() -> None:
    labels, probabilities = _separable_split()
    selected = select_thresholds(labels, probabilities)
    # At t=0.7: TP=5, FP=0, FN=0, TN=5 -> balanced accuracy 1.0 and F1 1.0.
    # Lower thresholds call the 0.6 negative positive; higher ones lose positives.
    assert selected["high_min"] == pytest.approx(0.7)
    # Below 0.7, the highest negative-class F1 is 1.0 for t in (0.6, 0.7];
    # ties resolve to the lower threshold.
    assert selected["low_max"] == pytest.approx(0.61)
    assert selected["low_max"] < selected["high_min"]
    assert selected["selected_on"] == "validation"


def test_select_thresholds_avoids_degenerate_all_positive_threshold() -> None:
    # Ranking is pure noise: positives and negatives overlap on the same scores.
    labels = [1, 0] * 50
    probabilities = [0.45 if index % 2 == 0 else 0.55 for index in range(100)]
    selected = select_thresholds(labels, probabilities)
    assert selected["low_max"] < selected["high_min"]
    # A plain-F1 objective would pick the lowest grid point; balanced accuracy
    # picks a threshold in the interior that calls both classes.
    assert selected["high_min"] > 0.01
    assert selected["selected_on"] == "validation"


def test_select_thresholds_handles_minimum_grid_point() -> None:
    labels = [1, 1, 0, 0]
    probabilities = [0.99, 0.98, 0.97, 0.96]
    selected = select_thresholds(labels, probabilities)
    assert 0.0 <= selected["low_max"] < selected["high_min"] <= 1.0


def test_fit_temperature_identity_for_zero_logits() -> None:
    assert fit_temperature([0.0, 0.0, 0.0], [0, 1, 0]) == 1.0


def test_fit_temperature_clamps_to_bounded_optimum() -> None:
    # All-negative labels with positive logits push w to the lower bound 1e-3.
    assert fit_temperature([1.0, 2.0, 3.0], [0, 0, 0]) == 1000.0


def test_fit_temperature_reduces_validation_nll_and_calibrates_probabilities() -> None:
    logits = [0.4, -0.4] * 100
    labels = [1, 0] * 100
    temperature = fit_temperature(logits, labels)
    assert 0.0 < temperature < 1.0
    z = np.asarray(logits, dtype=np.float64)
    y = np.asarray(labels, dtype=np.float64)

    def nll(scale: float) -> float:
        u = z / scale
        return float(np.mean(np.logaddexp(0.0, u) - y * u))

    assert nll(temperature) <= nll(1.0) + 1e-12
    calibrated = calibrated_probabilities(logits, temperature)
    expected = 1.0 / (1.0 + np.exp(-z / temperature))
    assert np.allclose(calibrated, expected, atol=1e-12)


def test_fit_temperature_validates_inputs() -> None:
    with pytest.raises(ValueError):
        fit_temperature([], [])
    with pytest.raises(ValueError):
        fit_temperature([1.0, float("nan")], [0, 1])
    with pytest.raises(ValueError):
        fit_temperature([1.0, 2.0], [0, 2])
    with pytest.raises(ValueError):
        calibrated_probabilities([0.5], 0.0)
    with pytest.raises(ValueError):
        calibrated_probabilities([0.5], -1.0)
    with pytest.raises(ValueError):
        calibrated_probabilities([0.5], float("inf"))


def test_band_counts_boundaries_are_half_open() -> None:
    thresholds = {"low_max": 0.4, "high_min": 0.6}
    probabilities = [0.0, 0.3999, 0.4, 0.5999, 0.6, 1.0]
    assert band_for_thresholds(probabilities, thresholds) == [
        "low",
        "low",
        "medium",
        "medium",
        "high",
        "high",
    ]
    assert band_counts(probabilities, thresholds) == {
        "low": 2,
        "medium": 2,
        "high": 2,
    }


def test_per_project_metrics_breakdown_and_band_counts() -> None:
    records = [
        {"project": "FFmpeg"},
        {"project": "FFmpeg"},
        {"project": "qemu"},
        {"project": "qemu"},
    ]
    labels = [1, 0, 1, 0]
    probabilities = [0.8, 0.2, 0.3, 0.7]
    thresholds = {"low_max": 0.4, "high_min": 0.6}
    breakdown = per_project_metrics(
        records, labels, probabilities, 0.5, thresholds
    )
    assert set(breakdown) == {"FFmpeg", "qemu"}
    ffmpeg = breakdown["FFmpeg"]
    assert ffmpeg["metrics"]["accuracy"] == 1.0
    assert ffmpeg["metrics"]["confusion_matrix"] == {
        "tn": 1,
        "fp": 0,
        "fn": 0,
        "tp": 1,
    }
    assert ffmpeg["band_counts"] == {"low": 1, "medium": 0, "high": 1}
    qemu = breakdown["qemu"]
    assert qemu["metrics"]["accuracy"] == 0.0
    assert qemu["metrics"]["f1"] == 0.0
    assert qemu["band_counts"] == {"low": 1, "medium": 0, "high": 1}


def test_per_project_metrics_requires_alignment() -> None:
    with pytest.raises(ValueError):
        per_project_metrics(
            [{"project": "FFmpeg"}], [0, 1], [0.2, 0.8], 0.5
        )


def test_bootstrap_metric_cis_is_deterministic_and_records_provenance() -> None:
    labels = [0, 1, 0, 1, 0, 1, 0, 1, 0, 1]
    probabilities = [0.1, 0.9, 0.2, 0.8, 0.4, 0.6, 0.3, 0.7, 0.55, 0.45]
    first = bootstrap_metric_cis(
        labels, probabilities, 0.5, n_resamples=100, seed=42
    )
    second = bootstrap_metric_cis(
        labels, probabilities, 0.5, n_resamples=100, seed=42
    )
    assert first == second
    assert first["n_resamples"] == 100
    assert first["seed"] == 42
    assert first["confidence_level"] == 0.95
    assert first["method"] == "percentile bootstrap"
    assert "held-out test function" in first["unit"]
    assert set(first["metrics"]) == {"accuracy", "f1", "roc_auc", "pr_auc"}
    for interval in first["metrics"].values():
        assert 0.0 <= interval["lower"] <= interval["upper"] <= 1.0
    different_seed = bootstrap_metric_cis(
        labels, probabilities, 0.5, n_resamples=100, seed=7
    )
    assert different_seed["metrics"] != first["metrics"]


def test_bootstrap_metric_cis_rejects_invalid_arguments() -> None:
    with pytest.raises(ValueError):
        bootstrap_metric_cis([0, 1], [0.2, 0.8], 0.5, n_resamples=0)
    with pytest.raises(ValueError):
        bootstrap_metric_cis([0, 1], [0.2, 0.8], 0.5, confidence=1.0)


def _bag_records() -> list[dict[str, object]]:
    def record(tokens: list[str]) -> dict[str, object]:
        return {
            "graph": {
                "nodes": [
                    {"id": "n0", "kind": "entry", "tokens": tokens},
                    {"id": "n1", "kind": "return", "tokens": []},
                ],
                "edges": [],
            }
        }

    return [
        record(["unsafe", "strcpy"]),
        record(["unsafe", "gets"]),
        record(["safe", "memcpy"]),
        record(["safe", "memset"]),
    ]


def test_bag_of_tokens_logistic_is_deterministic_and_learns_signal() -> None:
    records = _bag_records()
    labels = [1, 1, 0, 0]
    token_to_id = {
        "<PAD>": 0,
        "<UNK>": 1,
        "<STR>": 2,
        "<NUM>": 3,
        "unsafe": 4,
        "strcpy": 5,
        "gets": 6,
        "safe": 7,
        "memcpy": 8,
        "memset": 9,
    }
    first = train_bag_of_tokens_logistic(
        records, labels, token_to_id, iterations=50
    )
    second = train_bag_of_tokens_logistic(
        records, labels, token_to_id, iterations=50
    )
    assert np.array_equal(first["weights"], second["weights"])
    assert first["bias"] == second["bias"]
    first_scores = predict_bag_of_tokens_logistic(first, records, token_to_id)
    second_scores = predict_bag_of_tokens_logistic(second, records, token_to_id)
    assert first_scores == second_scores
    assert first_scores[0] > first_scores[2]
    assert first_scores[1] > first_scores[3]


def test_bag_of_tokens_ignores_special_tokens() -> None:
    records = _bag_records()
    labels = [1, 1, 0, 0]
    token_to_id = {
        "<PAD>": 0,
        "<UNK>": 1,
        "<STR>": 2,
        "<NUM>": 3,
        "unsafe": 4,
        "strcpy": 5,
        "gets": 6,
        "safe": 7,
        "memcpy": 8,
        "memset": 9,
    }
    baseline = predict_bag_of_tokens_logistic(
        train_bag_of_tokens_logistic(records, labels, token_to_id, iterations=20),
        records,
        token_to_id,
    )
    for record in records:
        record["graph"]["nodes"][0]["tokens"] = [  # type: ignore[index]
            "<PAD>", "<UNK>", "<STR>", "<NUM>"
        ] + list(record["graph"]["nodes"][0]["tokens"])  # type: ignore[index]
    with_specials = predict_bag_of_tokens_logistic(
        train_bag_of_tokens_logistic(records, labels, token_to_id, iterations=20),
        records,
        token_to_id,
    )
    assert with_specials == baseline


def test_bag_of_tokens_validates_inputs() -> None:
    with pytest.raises(ValueError):
        train_bag_of_tokens_logistic([], [], {"<PAD>": 0})
    with pytest.raises(ValueError):
        train_bag_of_tokens_logistic(
            _bag_records(), [0, 1], {"<PAD>": 0, "unsafe": 1}
        )


def test_majority_baseline_predicts_majority_training_label() -> None:
    result = majority_baseline([1, 1, 1, 0, 0], [1, 0, 0, 0, 0])
    assert result["predicted_label"] == 1
    assert result["confusion_matrix"] == {"tn": 0, "fp": 4, "fn": 0, "tp": 1}
    assert result["accuracy"] == 0.2
    negative = majority_baseline([0, 0, 1], [0, 0, 0, 1])
    assert negative["predicted_label"] == 0
    assert negative["accuracy"] == 0.75
    tie = majority_baseline([1, 0], [1, 0])
    assert tie["predicted_label"] == 0
