"""ML inference facade (W6).

Contract: docs/workstreams.md §2.5 and docs/contracts/analyzers-and-ml.md.
"""

from __future__ import annotations

from .predict import (
    ArtifactStatus,
    GraphInput,
    MlScore,
    ModelUnavailable,
    Scorer,
    TorchScorer,
    artifact_status,
    load_scorer,
)

__all__ = [
    "ArtifactStatus",
    "GraphInput",
    "MlScore",
    "ModelUnavailable",
    "Scorer",
    "TorchScorer",
    "artifact_status",
    "load_scorer",
]
