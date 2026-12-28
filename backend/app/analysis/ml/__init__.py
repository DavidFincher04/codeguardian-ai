"""ML inference facade (W0 placeholder; owner W6 replaces the internals).

Contract: docs/workstreams.md §2.5. Until W6 ships the artifact and scorer,
``load_scorer`` raises ``ModelUnavailable`` and ``artifact_status`` reports the
model as unavailable.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class ArtifactStatus:
    ok: bool
    model_version: str | None
    detail: str | None = None


@dataclass(frozen=True)
class GraphInput:
    key: str  # W3 uses the function_analyses.id
    graph: Mapping[str, Any]  # CagGraph


@dataclass(frozen=True)
class MlScore:
    key: str
    risk_probability: float
    risk_band: str  # "low" | "medium" | "high"
    attention: dict[str, float]  # node_id -> weight, sums to ~1.0
    model_version: str


class ModelUnavailable(RuntimeError):
    """Raised when the model artifact is missing, corrupt or unusable."""


@runtime_checkable
class Scorer(Protocol):
    model_version: str

    def score_graphs(self, inputs: Sequence[GraphInput]) -> list[MlScore]: ...


def load_scorer(artifact_dir: Path) -> Scorer:
    """Placeholder: the model artifact is never available until W6 lands."""
    del artifact_dir
    raise ModelUnavailable("model artifact not available")


def artifact_status(artifact_dir: Path) -> ArtifactStatus:
    """Placeholder: always reports the model as unavailable."""
    del artifact_dir
    return ArtifactStatus(ok=False, model_version=None, detail="not implemented")


__all__ = [
    "ArtifactStatus",
    "GraphInput",
    "MlScore",
    "ModelUnavailable",
    "Scorer",
    "artifact_status",
    "load_scorer",
]
