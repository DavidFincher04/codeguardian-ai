"""Model artifact verification and loading (W6).

Verifies ``manifest.json`` SHA-256 digests for the four required artifact files
(``model.pt``, ``vocab.json``, ``config.json``, ``thresholds.json``) and loads
the PyTorch state dict with ``weights_only=True`` on CPU.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .schema import (
    DEFAULT_CONFIG,
    EDGE_TYPES,
    NODE_KINDS,
    SPECIAL_TOKENS,
)

if TYPE_CHECKING:
    from .model import CagGnn

ARTIFACT_VERSION = "cag-gnn-v1"
REQUIRED_FILES: tuple[str, ...] = (
    "model.pt",
    "vocab.json",
    "config.json",
    "thresholds.json",
)
CHUNK_SIZE = 1024 * 1024


class ModelUnavailable(RuntimeError):
    """Raised when the model artifact is missing, corrupt or unusable."""


@dataclass(frozen=True)
class ArtifactStatus:
    ok: bool
    model_version: str | None
    detail: str | None = None


@dataclass(frozen=True)
class ArtifactMetadata:
    artifact_dir: Path
    artifact_version: str
    config: dict[str, Any]
    vocab: dict[str, Any]
    token_to_id: dict[str, int]
    thresholds: dict[str, Any]


@dataclass
class LoadedArtifact:
    artifact_dir: Path
    artifact_version: str
    config: dict[str, Any]
    vocab: dict[str, Any]
    token_to_id: dict[str, int]
    thresholds: dict[str, Any]
    model: CagGnn


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_json(path: Path, *, label: str) -> Any:
    if not path.is_file():
        raise ModelUnavailable(f"artifact file missing: {label}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ModelUnavailable(f"artifact file is not valid JSON: {label}") from exc


def _verify_manifest(artifact_dir: Path) -> dict[str, Any]:
    manifest_path = artifact_dir / "manifest.json"
    manifest = _read_json(manifest_path, label="manifest.json")
    if not isinstance(manifest, dict):
        raise ModelUnavailable("artifact manifest is invalid")
    version = manifest.get("artifact_version")
    if version != ARTIFACT_VERSION:
        raise ModelUnavailable("artifact version is not supported")
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise ModelUnavailable("artifact manifest files list is invalid")
    for name in REQUIRED_FILES:
        expected = files.get(name)
        if not isinstance(expected, str) or len(expected) != 64:
            raise ModelUnavailable(f"artifact manifest entry missing: {name}")
        path = artifact_dir / name
        if not path.is_file():
            raise ModelUnavailable(f"artifact file missing: {name}")
        try:
            actual = sha256_file(path)
        except OSError as exc:
            raise ModelUnavailable(f"artifact file unreadable: {name}") from exc
        if actual.lower() != expected.lower():
            raise ModelUnavailable(f"artifact file checksum mismatch: {name}")
    return manifest


def _validate_vocab(vocab: Any) -> dict[str, int]:
    if not isinstance(vocab, dict):
        raise ModelUnavailable("model vocabulary is invalid")
    if vocab.get("schema_version") != 1:
        raise ModelUnavailable("model vocabulary schema is not supported")
    if vocab.get("specials") != list(SPECIAL_TOKENS):
        raise ModelUnavailable("model vocabulary specials do not match the contract")
    token_to_id = vocab.get("token_to_id")
    if not isinstance(token_to_id, dict) or not token_to_id:
        raise ModelUnavailable("model vocabulary token map is invalid")
    seen_ids: set[int] = set()
    for token, index in token_to_id.items():
        if not isinstance(token, str) or not isinstance(index, int) or isinstance(index, bool):
            raise ModelUnavailable("model vocabulary token map is invalid")
        if index < 0 or index in seen_ids:
            raise ModelUnavailable("model vocabulary token ids are invalid")
        seen_ids.add(index)
    if len(seen_ids) != len(token_to_id):
        raise ModelUnavailable("model vocabulary token ids are not unique")
    for special_id, special in enumerate(SPECIAL_TOKENS):
        if token_to_id.get(special) != special_id:
            raise ModelUnavailable("model vocabulary special ids do not match the contract")
    return token_to_id


def _validate_config(config: Any, vocab_size: int) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise ModelUnavailable("model config is invalid")
    if config.get("schema_version") != 1:
        raise ModelUnavailable("model config schema is not supported")
    if config.get("model_class", DEFAULT_CONFIG["model_class"]) != "CagGnn":
        raise ModelUnavailable("model config class is not supported")
    if not isinstance(config.get("model_version"), str) or not config["model_version"]:
        raise ModelUnavailable("model config version is missing")
    if list(config.get("node_kinds", [])) != list(NODE_KINDS):
        raise ModelUnavailable("model config node kinds do not match the contract")
    if list(config.get("edge_types", [])) != list(EDGE_TYPES):
        raise ModelUnavailable("model config edge types do not match the contract")
    int_fields = (
        "max_tokens",
        "token_embedding_dim",
        "node_kind_embedding_dim",
        "hidden_dim",
        "num_layers",
        "classifier_hidden_dim",
    )
    for field in int_fields:
        value = config.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ModelUnavailable(f"model config field is invalid: {field}")
    dropout = config.get("dropout")
    if (
        not isinstance(dropout, (int, float))
        or isinstance(dropout, bool)
        or not (0.0 <= float(dropout) < 1.0)
    ):
        raise ModelUnavailable("model config field is invalid: dropout")
    if "vocab_size" in config and config["vocab_size"] != vocab_size:
        raise ModelUnavailable("model config vocabulary size does not match vocab.json")
    calibration = config.get("calibration")
    if not isinstance(calibration, dict):
        raise ModelUnavailable("model config calibration metadata is missing")
    if calibration.get("method") != "temperature_scaling":
        raise ModelUnavailable("model config calibration method is not supported")
    if calibration.get("fitted_on") != "validation":
        raise ModelUnavailable("model config calibration must be fitted on validation")
    temperature = calibration.get("temperature")
    if (
        not isinstance(temperature, (int, float))
        or isinstance(temperature, bool)
        or not math.isfinite(float(temperature))
        or float(temperature) <= 0.0
    ):
        raise ModelUnavailable("model config calibration temperature is invalid")
    return config


def _validate_thresholds(thresholds: Any) -> dict[str, Any]:
    if not isinstance(thresholds, dict):
        raise ModelUnavailable("model thresholds are invalid")
    if thresholds.get("selected_on") != "validation":
        raise ModelUnavailable("model thresholds must be selected on validation")
    low_max = thresholds.get("low_max")
    high_min = thresholds.get("high_min")
    for value in (low_max, high_min):
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(float(value))
            or not (0.0 <= float(value) <= 1.0)
        ):
            raise ModelUnavailable("model threshold values are invalid")
    if not (float(low_max) < float(high_min)):
        raise ModelUnavailable("model threshold ordering is invalid")
    return thresholds


def verify_artifact_metadata(artifact_dir: Path) -> ArtifactMetadata:
    """Verify artifact files and JSON metadata without importing PyTorch."""
    directory = Path(artifact_dir)
    if not directory.is_dir():
        raise ModelUnavailable("model artifact directory not found")

    manifest = _verify_manifest(directory)
    vocab = _read_json(directory / "vocab.json", label="vocab.json")
    token_to_id = _validate_vocab(vocab)
    config = _read_json(directory / "config.json", label="config.json")
    config = _validate_config(config, len(token_to_id))
    if config["model_version"] != str(manifest["artifact_version"]):
        raise ModelUnavailable("model version does not match the artifact manifest")
    thresholds = _read_json(directory / "thresholds.json", label="thresholds.json")
    thresholds = _validate_thresholds(thresholds)
    return ArtifactMetadata(
        artifact_dir=directory,
        artifact_version=str(manifest["artifact_version"]),
        config=dict(config),
        vocab=dict(vocab),
        token_to_id=token_to_id,
        thresholds=dict(thresholds),
    )


def load_artifact(artifact_dir: Path) -> LoadedArtifact:
    """Verify and load the artifact, or raise :class:`ModelUnavailable`."""
    metadata = verify_artifact_metadata(artifact_dir)
    directory = metadata.artifact_dir

    # Import PyTorch lazily so metadata-only checks (health) stay lightweight.
    import torch

    from .model import CagGnn

    try:
        state_dict = torch.load(
            directory / "model.pt", map_location="cpu", weights_only=True
        )
    except Exception as exc:  # noqa: BLE001 - normalized to safe error
        raise ModelUnavailable("model weights could not be loaded") from exc
    if not isinstance(state_dict, dict) or not all(
        isinstance(key, str) and isinstance(value, torch.Tensor)
        for key, value in state_dict.items()
    ):
        raise ModelUnavailable("model weights are not a valid state_dict")

    try:
        model = CagGnn(metadata.config, len(metadata.token_to_id))
        model.load_state_dict(state_dict, strict=True)
        model.to("cpu")
        model.eval()
    except Exception as exc:  # noqa: BLE001 - normalized to safe error
        raise ModelUnavailable("model weights are incompatible with the model") from exc

    return LoadedArtifact(
        artifact_dir=directory,
        artifact_version=metadata.artifact_version,
        config=dict(metadata.config),
        vocab=dict(metadata.vocab),
        token_to_id=metadata.token_to_id,
        thresholds=dict(metadata.thresholds),
        model=model,
    )
