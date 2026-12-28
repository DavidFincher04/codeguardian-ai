"""Internal exceptions for the CAG builder (never leak source text)."""

from __future__ import annotations


class CagError(Exception):
    """Base class for internal, expected CAG build failures."""


class UnsupportedConstruct(CagError):
    """The function uses a construct outside the supported C subset."""

    def __init__(self, construct: str, detail: str | None = None) -> None:
        super().__init__(construct)
        self.construct = construct
        self.detail = detail


class NodeLimitExceeded(CagError):
    """The function graph would contain more than 300 nodes."""


class EdgeLimitExceeded(CagError):
    """The function graph would contain more than 4000 edges."""


class ConstructionFailed(CagError):
    """The graph could not be constructed or failed validation."""
