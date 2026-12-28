"""Functions service stub (W0 placeholder; owner W7 replaces it)."""

from __future__ import annotations

from typing import Any, NoReturn


def list_functions(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for function listing without graph JSON (owner W7)."""
    del args, kwargs
    raise NotImplementedError("functions_service is not implemented in the W0 foundation")


def get_function_graph(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for a single FunctionGraph lookup (owner W7)."""
    del args, kwargs
    raise NotImplementedError("functions_service is not implemented in the W0 foundation")


__all__ = ["get_function_graph", "list_functions"]
