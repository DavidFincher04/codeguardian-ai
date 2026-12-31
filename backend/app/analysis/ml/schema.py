"""Torch-free contract constants shared by model, artifact verification and health.

Keeping these constants in a lightweight module lets ``artifact_status`` verify
an artifact without importing PyTorch (important on memory-constrained hosts).
"""

from __future__ import annotations

from typing import Any

NODE_KINDS: tuple[str, ...] = (
    "entry",
    "exit",
    "declaration",
    "assignment",
    "call",
    "if",
    "loop",
    "switch",
    "return",
    "jump",
    "block-other",
    "expression-other",
)

EDGE_TYPES: tuple[str, ...] = ("ast", "cfg", "control", "data", "dom", "postdom")

SPECIAL_TOKENS: tuple[str, ...] = ("<PAD>", "<UNK>", "<STR>", "<NUM>")

PAD_ID = 0
UNK_ID = 1

DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": 1,
    "model_version": "cag-gnn-v1",
    "model_class": "CagGnn",
    "node_kinds": list(NODE_KINDS),
    "edge_types": list(EDGE_TYPES),
    "max_tokens": 10,
    "token_embedding_dim": 32,
    "node_kind_embedding_dim": 16,
    "hidden_dim": 64,
    "num_layers": 2,
    "dropout": 0.2,
    "classifier_hidden_dim": 64,
}

__all__ = [
    "DEFAULT_CONFIG",
    "EDGE_TYPES",
    "NODE_KINDS",
    "PAD_ID",
    "SPECIAL_TOKENS",
    "UNK_ID",
]
