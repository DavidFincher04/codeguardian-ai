"""Metric, calibration, threshold-selection and test-evaluation helpers for W6.

All metrics are implemented with NumPy only (no scikit-learn dependency):

- ``roc_auc``: rank-based Mann-Whitney U statistic with mid-ranks for ties.
- ``pr_auc``: average precision (step-wise) summing ``(R_n - R_{n-1}) * P_n``
  over descending distinct score thresholds.
- ``brier``: mean squared error of the predicted probabilities.
- ``fit_temperature``: scalar temperature scaling fitted by minimising
  validation negative log-likelihood on raw model logits.

Thresholds are selected on the **validation** split only, using balanced
accuracy (the unweighted mean of sensitivity and specificity) for ``high_min``
so that a near-random model is not pushed to a degenerate all-positive
threshold by plain F1. The test split is evaluated once, after model selection,
calibration and threshold selection are frozen.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np

THRESHOLD_GRID: tuple[float, ...] = tuple(round(i / 100.0, 2) for i in range(1, 100))
DEFAULT_BOOTSTRAP_RESAMPLES = 1000
DEFAULT_BOOTSTRAP_SEED = 42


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


def _sigmoid(values: np.ndarray) -> np.ndarray:
    """Numerically stable logistic function for a float64 array."""
    clipped = np.clip(values, -60.0, 60.0)
    return 1.0 / (1.0 + np.exp(-clipped))


def fit_temperature(
    logits: Sequence[float],
    labels: Sequence[int],
    *,
    max_iter: int = 100,
    tol: float = 1e-10,
) -> float:
    """Fit scalar temperature scaling on validation logits only.

    Minimises mean binary cross-entropy of ``sigmoid(logit / temperature)``.
    The optimisation is Newton's method on ``w = 1 / temperature`` (the NLL is
    convex in ``w``) with backtracking line search and deterministic bounds
    ``w in [1e-3, 1e3]``. If the objective is flat (for example all logits are
    zero) the identity temperature ``1.0`` is returned.
    """
    z = np.asarray(logits, dtype=np.float64)
    y = np.asarray(labels, dtype=np.float64)
    if z.ndim != 1 or y.ndim != 1 or len(z) != len(y):
        raise ValueError("logits and labels must be 1-D sequences of equal length")
    if len(z) == 0:
        raise ValueError("cannot fit temperature on an empty split")
    if not np.all(np.isfinite(z)):
        raise ValueError("logits must be finite")
    if not np.all((y == 0) | (y == 1)):
        raise ValueError("labels must be binary (0 or 1)")
    if float(np.max(np.abs(z))) == 0.0:
        return 1.0

    def objective(w: float) -> float:
        u = z * w
        return float(np.mean(np.logaddexp(0.0, u) - y * u))

    lower, upper = 1e-3, 1e3
    w = 1.0
    for _ in range(max_iter):
        u = z * w
        q = _sigmoid(u)
        grad = float(np.mean((q - y) * z))
        hess = float(np.mean(q * (1.0 - q) * z * z))
        if hess <= 1e-12:
            break
        step = grad / hess
        if abs(step) <= tol:
            break
        current = objective(w)
        alpha = 1.0
        candidate = w
        while alpha > 1e-8:
            candidate = float(np.clip(w - alpha * step, lower, upper))
            if objective(candidate) <= current:
                break
            alpha *= 0.5
        if abs(candidate - w) <= tol:
            w = candidate
            break
        w = candidate

    if not np.isfinite(w) or w <= 0.0:
        return 1.0
    temperature = float(np.clip(1.0 / w, 1.0 / upper, 1.0 / lower))
    if not np.isfinite(temperature) or temperature <= 0.0:
        return 1.0
    return round(temperature, 6)


def calibrated_probabilities(
    logits: Sequence[float], temperature: float
) -> list[float]:
    """Apply ``sigmoid(logit / temperature)`` to raw model logits."""
    if not np.isfinite(temperature) or temperature <= 0.0:
        raise ValueError("temperature must be a positive finite number")
    z = np.asarray(logits, dtype=np.float64)
    if z.ndim != 1:
        raise ValueError("logits must be a 1-D sequence")
    return [float(value) for value in _sigmoid(z / float(temperature))]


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


def balanced_accuracy_from_counts(tp: int, fp: int, fn: int, tn: int) -> float:
    sensitivity = tp / (tp + fn) if (tp + fn) else 0.0
    specificity = tn / (tn + fp) if (tn + fp) else 0.0
    return 0.5 * (sensitivity + specificity)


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

    - ``high_min`` maximizes balanced accuracy ``(TPR + TNR) / 2`` for the
      positive call ``p >= t`` on the validation grid 0.01..0.99; ties are
      resolved toward higher positive-class F1 and then the higher threshold.
      Balanced accuracy avoids the degenerate all-positive threshold that
      plain F1 selects when ranking is near random.
    - ``low_max`` is the grid threshold strictly below ``high_min`` that
      maximizes negative-class F1 (predicting "low" when ``p < t``, with
      ``y == 0`` treated as the positive class for this sub-decision), ties
      resolved toward larger negative coverage and then the lower threshold.
    """
    y, p = _as_arrays(labels, probabilities)
    candidates = sorted({float(t) for t in grid if 0.0 < float(t) < 1.0})
    if not candidates:
        raise ValueError("threshold grid is empty")

    best_high = candidates[0]
    best_high_key: tuple[float, float, float] | None = None
    for threshold in candidates:
        counts = confusion_counts(y, p, threshold)
        tp, fp, fn, tn = (
            counts["tp"],
            counts["fp"],
            counts["fn"],
            counts["tn"],
        )
        balanced = balanced_accuracy_from_counts(tp, fp, fn, tn)
        f1 = f1_from_counts(tp, fp, fn)
        key = (round(balanced, 12), round(f1, 12), threshold)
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


def band_counts(
    probabilities: Sequence[float], thresholds: Mapping[str, Any]
) -> dict[str, int]:
    """Count functions per risk band for one split."""
    counts = {"low": 0, "medium": 0, "high": 0}
    for band in band_for_thresholds(probabilities, thresholds):
        counts[band] += 1
    return counts


def per_project_metrics(
    records: Sequence[Mapping[str, Any]],
    labels: Sequence[int],
    probabilities: Sequence[float],
    threshold: float,
    thresholds: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Break a split down by the dataset ``project`` field (FFmpeg vs QEMU)."""
    if not (len(records) == len(labels) == len(probabilities)):
        raise ValueError("records, labels and probabilities must be aligned")
    projects = sorted({str(record.get("project", "unknown")) for record in records})
    breakdown: dict[str, Any] = {}
    for project in projects:
        indices = [
            index
            for index, record in enumerate(records)
            if str(record.get("project", "unknown")) == project
        ]
        if not indices:
            continue
        project_labels = [int(labels[index]) for index in indices]
        project_probabilities = [float(probabilities[index]) for index in indices]
        metrics = binary_metrics(project_labels, project_probabilities, threshold)
        entry: dict[str, Any] = {
            "threshold": float(threshold),
            "metrics": metrics.as_model_card_metrics(),
            "support": dict(metrics.support),
        }
        if thresholds is not None:
            entry["band_counts"] = band_counts(project_probabilities, thresholds)
        breakdown[project] = entry
    return breakdown


def bootstrap_metric_cis(
    labels: Sequence[int],
    probabilities: Sequence[float],
    threshold: float,
    *,
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    confidence: float = 0.95,
    decimals: int = 4,
) -> dict[str, Any]:
    """Percentile bootstrap confidence intervals on test predictions.

    The resampling unit is a single held-out test function, sampled with
    replacement to form a bootstrap split of the same size as the test split
    (``n = len(labels)``). The RNG seed and the unit are recorded in the
    returned payload so the interval can be reproduced.
    """
    y, p = _as_arrays(labels, probabilities)
    if n_resamples <= 0:
        raise ValueError("n_resamples must be positive")
    if not (0.0 < confidence < 1.0):
        raise ValueError("confidence must be between 0 and 1")
    rng = np.random.default_rng(int(seed))
    total = len(y)
    accuracy_values: list[float] = []
    f1_values: list[float] = []
    roc_auc_values: list[float] = []
    pr_auc_values: list[float] = []
    for _ in range(n_resamples):
        indices = rng.integers(0, total, size=total)
        y_sample = y[indices]
        p_sample = p[indices]
        counts = confusion_counts(y_sample, p_sample, threshold)
        tp, fp, fn, tn = (
            counts["tp"],
            counts["fp"],
            counts["fn"],
            counts["tn"],
        )
        accuracy_values.append((tp + tn) / total)
        f1_values.append(f1_from_counts(tp, fp, fn))
        roc_auc_values.append(roc_auc_score(y_sample, p_sample))
        pr_auc_values.append(average_precision_score(y_sample, p_sample))

    alpha = (1.0 - confidence) / 2.0
    percentile_points = [100.0 * alpha, 100.0 * (1.0 - alpha)]

    def interval(values: list[float]) -> dict[str, float]:
        lower, upper = np.percentile(np.asarray(values, dtype=np.float64), percentile_points)
        return {
            "lower": round(float(lower), decimals),
            "upper": round(float(upper), decimals),
        }

    return {
        "confidence_level": float(confidence),
        "n_resamples": int(n_resamples),
        "seed": int(seed),
        "unit": "held-out test function (resampled with replacement)",
        "method": "percentile bootstrap",
        "metrics": {
            "accuracy": interval(accuracy_values),
            "f1": interval(f1_values),
            "roc_auc": interval(roc_auc_values),
            "pr_auc": interval(pr_auc_values),
        },
    }


__all__ = [
    "BinaryMetrics",
    "DEFAULT_BOOTSTRAP_RESAMPLES",
    "DEFAULT_BOOTSTRAP_SEED",
    "THRESHOLD_GRID",
    "average_precision_score",
    "balanced_accuracy_from_counts",
    "band_counts",
    "band_for_thresholds",
    "binary_metrics",
    "brier_score",
    "bootstrap_metric_cis",
    "calibrated_probabilities",
    "confusion_counts",
    "evaluate_split",
    "f1_from_counts",
    "fit_temperature",
    "per_project_metrics",
    "roc_auc_score",
    "select_thresholds",
]
