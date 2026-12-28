"""Baselines for W6 evaluation.

The majority-class baseline is mandatory. The AST-only ablation is optional
per the W6 spec; when not run its model-card value is ``null``. This module
also provides a deterministic edge filter used when the ablation is requested.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from evaluate import binary_metrics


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
]
