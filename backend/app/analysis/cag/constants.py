"""Public contract constants and hard limits for the CAG builder."""

from __future__ import annotations

CAG_SCHEMA_VERSION = "cag-json-1"
CAG_BUILDER_VERSION = "1.0.0"
CAG_DEFAULT_MODE = "full"

MAX_NODES = 300
MAX_EDGES = 4000
MAX_TOKENS = 10

# Safety cap on intermediate construction work for pathological inputs.
MAX_CONSTRUCTION_WORK = 2_000_000

EDGE_TYPES: tuple[str, ...] = ("ast", "cfg", "control", "data", "dom", "postdom")
