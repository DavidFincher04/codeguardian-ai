"""ML inference facade: artifact-backed CAG GNN scoring (W6).

Contract: docs/workstreams.md §2.5 and docs/contracts/analyzers-and-ml.md.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from .artifact import (
    ArtifactStatus,
    LoadedArtifact,
    ModelUnavailable,
    load_artifact,
    verify_artifact_metadata,
)

if TYPE_CHECKING:
    from .model import EncodedGraph

DEFAULT_BATCH_SIZE = 32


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


@runtime_checkable
class Scorer(Protocol):
    model_version: str

    def score_graphs(self, inputs: Sequence[GraphInput]) -> list[MlScore]: ...


class TorchScorer:
    """CPU, eval-mode, inference_mode scorer backed by a verified artifact."""

    def __init__(
        self, artifact: LoadedArtifact, *, batch_size: int = DEFAULT_BATCH_SIZE
    ) -> None:
        self._artifact = artifact
        self._model = artifact.model
        self._token_to_id = artifact.token_to_id
        self._config = artifact.config
        self._max_tokens = int(artifact.config.get("max_tokens", 10))
        self._low_max = float(artifact.thresholds["low_max"])
        self._high_min = float(artifact.thresholds["high_min"])
        self._temperature = float(
            artifact.config["calibration"]["temperature"]
        )
        self._batch_size = max(1, int(batch_size))
        self.model_version = artifact.artifact_version
        # Keep CPU inference bounded on small containers (Render free tier).
        import torch

        try:
            torch.set_num_threads(1)
        except Exception:  # noqa: BLE001 - best-effort runtime tuning
            pass
        try:
            torch.set_num_interop_threads(1)
        except Exception:  # noqa: BLE001 - can only be set once per process
            pass

    def _band(self, probability: float) -> str:
        if probability < self._low_max:
            return "low"
        if probability < self._high_min:
            return "medium"
        return "high"

    def _score_chunk(self, chunk: Sequence[GraphInput]) -> list[MlScore]:
        import torch

        from .model import encode_graph, forward_encoded, split_attention

        encoded: list[EncodedGraph] = []
        for item in chunk:
            encoded.append(
                encode_graph(
                    item.graph,
                    self._token_to_id,
                    max_tokens=self._max_tokens,
                    node_kinds=self._config["node_kinds"],
                    edge_types=self._config["edge_types"],
                )
            )
        logits, attention, _batch = forward_encoded(self._model, encoded)
        calibrated_logits = logits / self._temperature
        probabilities = torch.sigmoid(calibrated_logits).detach().to("cpu").tolist()
        attention_lists = split_attention(attention, encoded)
        scores: list[MlScore] = []
        for item, probability, weights, graph_encoding in zip(
            chunk, probabilities, attention_lists, encoded
        ):
            probability = float(probability)
            attention_map = {
                node_id: float(weight)
                for node_id, weight in zip(graph_encoding.node_ids, weights)
            }
            scores.append(
                MlScore(
                    key=item.key,
                    risk_probability=probability,
                    risk_band=self._band(probability),
                    attention=attention_map,
                    model_version=self.model_version,
                )
            )
        return scores

    def score_graphs(self, inputs: Sequence[GraphInput]) -> list[MlScore]:
        if not inputs:
            return []
        for item in inputs:
            if not isinstance(item, GraphInput):
                raise TypeError("score_graphs expects GraphInput items")
        import torch

        results: list[MlScore] = []
        self._model.eval()
        with torch.inference_mode():
            for start in range(0, len(inputs), self._batch_size):
                chunk = inputs[start : start + self._batch_size]
                results.extend(self._score_chunk(chunk))
        return results


def load_scorer(artifact_dir: Path) -> Scorer:
    """Load and verify the model artifact; raise ModelUnavailable on failure."""
    try:
        artifact = load_artifact(Path(artifact_dir))
    except ModelUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 - normalized to safe error
        raise ModelUnavailable("model artifact could not be loaded") from exc
    return TorchScorer(artifact)


def artifact_status(artifact_dir: Path) -> ArtifactStatus:
    """Report artifact availability without raising or importing PyTorch."""
    try:
        metadata = verify_artifact_metadata(Path(artifact_dir))
    except ModelUnavailable as exc:
        return ArtifactStatus(ok=False, model_version=None, detail=str(exc))
    except Exception:  # noqa: BLE001 - status must never raise
        return ArtifactStatus(
            ok=False, model_version=None, detail="model artifact could not be loaded"
        )
    return ArtifactStatus(
        ok=True, model_version=metadata.artifact_version, detail=None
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
