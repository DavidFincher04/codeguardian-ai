"""Baselines for W6 evaluation.

The majority-class baseline is mandatory. The AST-only ablation is optional
per the W6 spec; when not run its model-card value is ``null``. This module
also provides a deterministic edge filter used when the ablation is requested.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from evaluate import binary_metrics

SPECIAL_TOKENS = frozenset({"<PAD>", "<UNK>", "<STR>", "<NUM>"})


def majority_class(labels: Sequence[int]) -> int:
    positives = sum(1 for label in labels if int(label) == 1)
    negatives = len(labels) - positives
    if positives == negatives:
        return 0
    return 1 if positives > negatives else 0


def majority_baseline(
    train_labels: Sequence[int],
    eval_labels: Sequence[int],
    *,
    decimals: int = 4,
) -> dict[str, Any]:
    """Predict the majority training label for every evaluation example."""
    if not train_labels:
        raise ValueError("train_labels must not be empty")
    predicted_label = majority_class(train_labels)
    positives = sum(1 for label in eval_labels if int(label) == 1)
    negatives = len(eval_labels) - positives
    total = len(eval_labels)
    if total == 0:
        raise ValueError("eval_labels must not be empty")
    if predicted_label == 1:
        tp, fp, fn, tn = positives, negatives, 0, 0
    else:
        tp, fp, fn, tn = 0, 0, positives, negatives
    accuracy = (tp + tn) / total
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0
    return {
        "predicted_label": int(predicted_label),
        "accuracy": round(float(accuracy), decimals),
        "precision": round(float(precision), decimals),
        "recall": round(float(recall), decimals),
        "f1": round(float(f1), decimals),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "support": {"positive": positives, "negative": negatives, "total": total},
    }


def filter_graph_edges(
    graph: Mapping[str, Any], allowed_edge_types: Sequence[str]
) -> dict[str, Any]:
    """Return a copy of a CagGraph keeping only edges of the given types."""
    allowed = set(allowed_edge_types)
    edges = [
        dict(edge)
        for edge in graph.get("edges", [])
        if edge.get("type") in allowed
    ]
    copied = dict(graph)
    copied["edges"] = edges
    return copied


def ast_only_graphs(
    graphs: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Keep only ``ast`` edges (node kinds and tokens unchanged)."""
    return [filter_graph_edges(graph, ("ast",)) for graph in graphs]


def _bag_of_tokens_indices(
    records: Sequence[Mapping[str, Any]],
    token_to_id: Mapping[str, int],
) -> tuple[np.ndarray, np.ndarray]:
    """Build sparse binary bag-of-tokens indices (one row per function)."""
    rows: list[int] = []
    cols: list[int] = []
    for row, record in enumerate(records):
        graph = record.get("graph", {})
        if not isinstance(graph, Mapping):
            continue
        present: set[int] = set()
        for node in graph.get("nodes", []):
            if not isinstance(node, Mapping):
                continue
            for token in node.get("tokens", []):
                if not isinstance(token, str) or token in SPECIAL_TOKENS:
                    continue
                index = token_to_id.get(token)
                if isinstance(index, int):
                    present.add(int(index))
        for index in sorted(present):
            rows.append(row)
            cols.append(index)
    return (
        np.asarray(rows, dtype=np.int64),
        np.asarray(cols, dtype=np.int64),
    )


def _sigmoid(values: np.ndarray) -> np.ndarray:
    clipped = np.clip(values, -60.0, 60.0)
    return 1.0 / (1.0 + np.exp(-clipped))


def train_bag_of_tokens_logistic(
    records: Sequence[Mapping[str, Any]],
    labels: Sequence[int],
    token_to_id: Mapping[str, int],
    *,
    iterations: int = 400,
    learning_rate: float = 0.05,
    l2: float = 1e-4,
) -> dict[str, Any]:
    """Fit a deterministic L2 logistic regression on binary bag-of-tokens.

    This is the simple non-GNN baseline: one binary presence feature per
    training-vocabulary token (special tokens excluded), trained full-batch
    with Adam. No graph structure, edge type or node order is used.
    """
    if len(records) != len(labels) or not records:
        raise ValueError("records and labels must be non-empty and aligned")
    y = np.asarray([int(label) for label in labels], dtype=np.float64)
    if not np.all((y == 0) | (y == 1)):
        raise ValueError("labels must be binary (0 or 1)")
    rows, cols = _bag_of_tokens_indices(records, token_to_id)
    n = len(records)
    feature_dim = len(token_to_id)
    weights = np.zeros(feature_dim, dtype=np.float64)
    bias = 0.0
    beta1 = 0.9
    beta2 = 0.999
    epsilon = 1e-8
    m_w = np.zeros(feature_dim, dtype=np.float64)
    v_w = np.zeros(feature_dim, dtype=np.float64)
    m_b = 0.0
    v_b = 0.0
    for step in range(1, max(1, int(iterations)) + 1):
        linear = (
            bias
            + np.bincount(rows, weights=weights[cols], minlength=n)
            if len(rows)
            else np.full(n, bias, dtype=np.float64)
        )
        probabilities = _sigmoid(linear)
        error = probabilities - y
        grad_w = l2 * weights
        if len(rows):
            grad_w = grad_w + np.bincount(
                cols, weights=error[rows], minlength=feature_dim
            ) / n
        grad_b = float(np.mean(error))
        m_w = beta1 * m_w + (1.0 - beta1) * grad_w
        v_w = beta2 * v_w + (1.0 - beta2) * (grad_w * grad_w)
        m_b = beta1 * m_b + (1.0 - beta1) * grad_b
        v_b = beta2 * v_b + (1.0 - beta2) * (grad_b * grad_b)
        bias_correction1 = 1.0 - beta1**step
        bias_correction2 = 1.0 - beta2**step
        weights = weights - learning_rate * (
            m_w / bias_correction1
        ) / (np.sqrt(v_w / bias_correction2) + epsilon)
        bias = bias - learning_rate * (
            m_b / bias_correction1
        ) / (np.sqrt(v_b / bias_correction2) + epsilon)
    return {
        "weights": weights,
        "bias": float(bias),
        "feature_dim": feature_dim,
        "iterations": int(iterations),
        "learning_rate": float(learning_rate),
        "l2": float(l2),
        "optimizer": "Adam (full-batch)",
        "features": "binary bag of graph-node tokens from training vocabulary (specials excluded)",
    }


def predict_bag_of_tokens_logistic(
    model: Mapping[str, Any],
    records: Sequence[Mapping[str, Any]],
    token_to_id: Mapping[str, int],
) -> list[float]:
    """Score records with a fitted bag-of-tokens logistic baseline."""
    weights = np.asarray(model["weights"], dtype=np.float64)
    bias = float(model["bias"])
    rows, cols = _bag_of_tokens_indices(records, token_to_id)
    n = len(records)
    if n == 0:
        return []
    linear = (
        bias + np.bincount(rows, weights=weights[cols], minlength=n)
        if len(rows)
        else np.full(n, bias, dtype=np.float64)
    )
    return [float(value) for value in _sigmoid(linear)]


def ablation_placeholder() -> None:
    """Explicit marker returned when the optional AST-only ablation is not run."""
    return None


__all__ = [
    "ablation_placeholder",
    "ast_only_graphs",
    "binary_metrics",
    "filter_graph_edges",
    "majority_baseline",
    "majority_class",
    "predict_bag_of_tokens_logistic",
    "train_bag_of_tokens_logistic",
]
