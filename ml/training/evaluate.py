"""Metric, threshold-selection and test-evaluation helpers for W6.

All metrics are implemented with NumPy only (no scikit-learn dependency):

- ``roc_auc``: rank-based Mann-Whitney U statistic with mid-ranks for ties.
- ``pr_auc``: average precision (step-wise) summing ``(R_n - R_{n-1}) * P_n``
  over descending distinct score thresholds.
- ``brier``: mean squared error of the predicted probabilities.

Thresholds are selected on the **validation** split only. The test split is
evaluated once, after training and threshold selection are frozen.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np

THRESHOLD_GRID: tuple[float, ...] = tuple(round(i / 100.0, 2) for i in range(1, 100))


@dataclass(frozen=True)
class BinaryMetrics:
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float
    pr_auc: float
    brier: float
    confusion_matrix: dict[str, int]
    support: dict[str, int]

    def as_model_card_metrics(self) -> dict[str, Any]:
        """Mapping matching the frozen ``EvaluationMetrics`` schema."""
        return {
            "accuracy": self.accuracy,
            "precision": self.precision,
            "recall": self.recall,
            "f1": self.f1,
            "roc_auc": self.roc_auc,
            "pr_auc": self.pr_auc,
            "brier": self.brier,
            "confusion_matrix": dict(self.confusion_matrix),
        }


def _as_arrays(
    labels: Sequence[int], probabilities: Sequence[float]
) -> tuple[np.ndarray, np.ndarray]:
    y = np.asarray(labels, dtype=np.int64)
    p = np.asarray(probabilities, dtype=np.float64)
    if y.ndim != 1 or p.ndim != 1 or len(y) != len(p):
        raise ValueError("labels and probabilities must be 1-D sequences of equal length")
    if len(y) == 0:
        raise ValueError("cannot compute metrics on an empty split")
    if not np.all((y == 0) | (y == 1)):
        raise ValueError("labels must be binary (0 or 1)")
    if not np.all(np.isfinite(p)):
        raise ValueError("probabilities must be finite")
    return y, p


def confusion_counts(
    labels: Sequence[int], probabilities: Sequence[float], threshold: float
) -> dict[str, int]:
    y, p = _as_arrays(labels, probabilities)
    predicted = p >= threshold
    tp = int(np.sum(predicted & (y == 1)))
    fp = int(np.sum(predicted & (y == 0)))
    fn = int(np.sum((~predicted) & (y == 1)))
    tn = int(np.sum((~predicted) & (y == 0)))
    return {"tn": tn, "fp": fp, "fn": fn, "tp": tp}


def f1_from_counts(tp: int, fp: int, fn: int) -> float:
    denominator = 2 * tp + fp + fn
    if denominator == 0:
        return 0.0
    return 2.0 * tp / denominator


def roc_auc_score(labels: Sequence[int], probabilities: Sequence[float]) -> float:
    y, p = _as_arrays(labels, probabilities)
    positives = int(np.sum(y == 1))
    negatives = int(np.sum(y == 0))
    if positives == 0 or negatives == 0:
        return 0.5
    order = np.argsort(p, kind="mergesort")
    sorted_p = p[order]
    ranks = np.empty(len(p), dtype=np.float64)
    index = 0
    while index < len(p):
        end = index + 1
        while end < len(p) and sorted_p[end] == sorted_p[index]:
            end += 1
        average_rank = (index + 1 + end) / 2.0  # 1-based mid-rank
        ranks[index:end] = average_rank
        index = end
    rank_sum_positives = float(np.sum(ranks[y[order] == 1]))
    statistic = rank_sum_positives - positives * (positives + 1) / 2.0
    return float(statistic / (positives * negatives))


def average_precision_score(
    labels: Sequence[int], probabilities: Sequence[float]
) -> float:
    y, p = _as_arrays(labels, probabilities)
    positives = int(np.sum(y == 1))
    if positives == 0:
        return 0.0
    order = np.argsort(-p, kind="mergesort")
    sorted_p = p[order]
    sorted_y = y[order]
    tp = 0
    fp = 0
    previous_recall = 0.0
    average_precision = 0.0
    index = 0
    while index < len(sorted_p):
        end = index + 1
        while end < len(sorted_p) and sorted_p[end] == sorted_p[index]:
            end += 1
        group = sorted_y[index:end]
        tp += int(np.sum(group == 1))
        fp += int(np.sum(group == 0))
        recall = tp / positives
        precision = tp / (tp + fp)
        average_precision += (recall - previous_recall) * precision
        previous_recall = recall
        index = end
    return float(average_precision)


def brier_score(labels: Sequence[int], probabilities: Sequence[float]) -> float:
    y, p = _as_arrays(labels, probabilities)
    return float(np.mean((p - y.astype(np.float64)) ** 2))


def binary_metrics(
    labels: Sequence[int],
    probabilities: Sequence[float],
    threshold: float,
    *,
    decimals: int = 4,
) -> BinaryMetrics:
    y, p = _as_arrays(labels, probabilities)
    counts = confusion_counts(y, p, threshold)
    tp, fp, fn, tn = counts["tp"], counts["fp"], counts["fn"], counts["tn"]
    total = tp + fp + fn + tn
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = f1_from_counts(tp, fp, fn)
    accuracy = (tp + tn) / total

    def rounded(value: float) -> float:
        return round(float(value), decimals)

    return BinaryMetrics(
        accuracy=rounded(accuracy),
        precision=rounded(precision),
        recall=rounded(recall),
        f1=rounded(f1),
        roc_auc=rounded(roc_auc_score(y, p)),
        pr_auc=rounded(average_precision_score(y, p)),
        brier=rounded(brier_score(y, p)),
        confusion_matrix={
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
        support={
            "positive": int(np.sum(y == 1)),
            "negative": int(np.sum(y == 0)),
            "total": int(total),
        },
    )


def select_thresholds(
    labels: Sequence[int],
    probabilities: Sequence[float],
    *,
    grid: Sequence[float] = THRESHOLD_GRID,
) -> dict[str, Any]:
    """Choose ``low_max`` and ``high_min`` on validation predictions only.

    - ``high_min`` maximizes positive-class F1 on the grid (ties resolved toward
      the higher threshold, i.e. the more conservative positive call).
    - ``low_max`` is the grid threshold below ``high_min`` that maximizes
      negative-class F1 (predicting "low" when ``p < t``, with ``y == 0`` treated
      as the positive class for this sub-decision), ties resolved toward larger
      negative coverage and then lower threshold.
    """
    y, p = _as_arrays(labels, probabilities)
    candidates = sorted({float(t) for t in grid if 0.0 < float(t) < 1.0})
    if not candidates:
        raise ValueError("threshold grid is empty")

    best_high = candidates[0]
    best_high_key: tuple[float, float] | None = None
    for threshold in candidates:
        predicted = p >= threshold
        tp = int(np.sum(predicted & (y == 1)))
        fp = int(np.sum(predicted & (y == 0)))
        fn = int(np.sum((~predicted) & (y == 1)))
        f1 = f1_from_counts(tp, fp, fn)
        key = (round(f1, 12), threshold)
        if best_high_key is None or key > best_high_key:
            best_high_key = key
            best_high = threshold

    lower_candidates = [t for t in candidates if t < best_high - 1e-12]
    if not lower_candidates:
        low_max = max(0.0, round(best_high / 2.0, 4))
        if low_max >= best_high:
            low_max = 0.0
    else:
        negatives = int(np.sum(y == 0))
        best_low = lower_candidates[0]
        best_low_key: tuple[float, float, float] | None = None
        for threshold in lower_candidates:
            low_call = p < threshold
            tn = int(np.sum(low_call & (y == 0)))
            fn_neg = int(np.sum(low_call & (y == 1)))
            neg_f1 = f1_from_counts(tn, fn_neg, negatives - tn)
            coverage = tn / negatives if negatives else 0.0
            key = (round(neg_f1, 12), round(coverage, 12), -threshold)
            if best_low_key is None or key > best_low_key:
                best_low_key = key
                best_low = threshold
        low_max = best_low

    if not (0.0 <= low_max < best_high <= 1.0):
        raise AssertionError("selected thresholds are not ordered")

    return {
        "low_max": round(float(low_max), 4),
        "high_min": round(float(best_high), 4),
        "selected_on": "validation",
    }


def evaluate_split(
    labels: Sequence[int],
    probabilities: Sequence[float],
    threshold: float,
) -> dict[str, Any]:
    """Return the serializable evaluation block for one split."""
    metrics = binary_metrics(labels, probabilities, threshold)
    return {
        "threshold": float(threshold),
        "metrics": metrics.as_model_card_metrics(),
        "support": dict(metrics.support),
    }


def band_for_thresholds(
    probabilities: Sequence[float],
    thresholds: Mapping[str, Any],
) -> list[str]:
    low_max = float(thresholds["low_max"])
    high_min = float(thresholds["high_min"])
    bands: list[str] = []
    for value in probabilities:
        probability = float(value)
        if probability < low_max:
            bands.append("low")
        elif probability < high_min:
            bands.append("medium")
        else:
            bands.append("high")
    return bands


__all__ = [
    "BinaryMetrics",
    "THRESHOLD_GRID",
    "average_precision_score",
    "band_for_thresholds",
    "binary_metrics",
    "brier_score",
    "confusion_counts",
    "evaluate_split",
    "f1_from_counts",
    "roc_auc_score",
    "select_thresholds",
]
