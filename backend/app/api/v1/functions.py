"""Functions and graph router (owner W7)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_owned_scan
from app.models import Scan
from app.schemas import FunctionGraph, FunctionList
from app.services.functions_service import (
    get_function_graph as get_function_graph_service,
)
from app.services.functions_service import list_functions as list_functions_service

router = APIRouter(prefix="/scans", tags=["results"])


@router.get("/{scan_id}/functions", response_model=FunctionList)
def list_functions(
    scan: Annotated[Scan, Depends(get_owned_scan)],
    db: Annotated[Session, Depends(get_db)],
) -> FunctionList:
    return list_functions_service(db, scan)


@router.get(
    "/{scan_id}/functions/{function_id}/graph", response_model=FunctionGraph
)
def get_function_graph(
    function_id: str,
    scan: Annotated[Scan, Depends(get_owned_scan)],
    db: Annotated[Session, Depends(get_db)],
) -> FunctionGraph:
    return get_function_graph_service(db, scan, function_id)


__all__ = ["router"]
