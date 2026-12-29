"""Scans router: intake, listing, detail, delete and files (owner W3).

Contract: ``docs/workstreams.md`` A2.3 (Scans) and the W3 section.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile as StarletteUploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.deps import (
    get_client_ip,
    get_current_user,
    get_db,
    get_owned_scan,
)
from app.core.config import settings
from app.core.errors import AppError
from app.core.rate_limit import check_rate_limit
from app.models import Scan, User
from app.schemas import (
    Language,
    Page,
    ScanAccepted,
    ScanDetail,
    ScanFileList,
    ScanListItem,
    ScanStatus,
)
from app.services import scan_service
from app.services.scan_validation import SubmittedFile, validate_submission

router = APIRouter(prefix="/scans", tags=["scans"])


def _too_many_files_error() -> AppError:
    return AppError(
        "TOO_MANY_FILES",
        f"Too many files submitted; the maximum is {settings.max_files}.",
        422,
        {"max_files": settings.max_files},
    )


def _too_large_error() -> AppError:
    return AppError(
        "PAYLOAD_TOO_LARGE",
        "The submitted scan exceeds the maximum allowed size.",
        413,
        {"max_total_bytes": settings.max_total_bytes},
    )


async def _parse_multipart(request: Request) -> Any:
    content_type = request.headers.get("content-type", "")
    if not content_type.lower().startswith("multipart/form-data"):
        raise AppError(
            "VALIDATION_ERROR",
            "Scans must be submitted as multipart/form-data.",
            422,
            {"field": "content-type"},
        )
    try:
        return await request.form(
            max_files=max(settings.max_files + 1, 1),
            max_fields=64,
            max_part_size=settings.max_total_bytes + 1,
        )
    except StarletteHTTPException as exc:
        detail = str(exc.detail)
        if "Too many files" in detail:
            raise _too_many_files_error() from exc
        if "exceeded maximum size" in detail:
            raise _too_large_error() from exc
        raise AppError(
            "VALIDATION_ERROR",
            "Invalid multipart form data.",
            422,
            {"detail": detail},
        ) from exc


async def _part_text(value: Any) -> Any:
    if isinstance(value, StarletteUploadFile):
        data = await value.read()
        return data.decode("utf-8", errors="replace")
    return value


async def _submission_from_form(form: Any) -> Any:
    mode = await _part_text(form.get("mode"))
    normalized = mode.strip().lower() if isinstance(mode, str) else None

    if normalized == "paste":
        filename = await _part_text(form.get("filename"))
        content_value = form.get("content")
        if isinstance(content_value, StarletteUploadFile):
            content: Any = await content_value.read()
        else:
            content = content_value
        return validate_submission(mode=mode, filename=filename, content=content)

    if normalized == "files":
        raw_files = form.getlist("files")
        submitted: list[SubmittedFile] = []
        for index, item in enumerate(raw_files):
            if not isinstance(item, StarletteUploadFile):
                raise AppError(
                    "VALIDATION_ERROR",
                    "Each files part must be a file upload.",
                    422,
                    {"field": f"files[{index}]"},
                )
            data = await item.read()
            submitted.append(
                SubmittedFile(filename=item.filename or "", content=data)
            )
        return validate_submission(mode=mode, files=submitted)

    # zip (unsupported), unknown or missing mode: let validation raise.
    return validate_submission(mode=mode)


@router.post("", status_code=202, response_model=ScanAccepted)
async def create_scan(
    request: Request,
    response: Response,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ScanAccepted:
    check_rate_limit("scans:create", get_client_ip(request))
    form = await _parse_multipart(request)
    submission = await _submission_from_form(form)
    scan = scan_service.create_scan(db, user, submission)
    response.headers["Location"] = f"/api/v1/scans/{scan.id}"
    return ScanAccepted(
        id=str(scan.id),
        status="queued",
        created_at=scan.created_at,
    )


@router.get("", response_model=Page[ScanListItem])
def list_scans(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    status: Annotated[ScanStatus | None, Query()] = None,
    language: Annotated[Language | None, Query()] = None,
    limit: Annotated[
        int, Query(ge=1, le=scan_service.MAX_LIMIT)
    ] = scan_service.DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ScanListItem]:
    scans, total = scan_service.list_scans(
        db,
        user,
        status=status,
        language=language,
        limit=limit,
        offset=offset,
    )
    return Page[ScanListItem](
        items=[scan_service.to_scan_list_item(row) for row in scans],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{scan_id}", response_model=ScanDetail)
def get_scan(
    scan: Annotated[Scan, Depends(get_owned_scan)],
    db: Annotated[Session, Depends(get_db)],
) -> ScanDetail:
    return scan_service.to_scan_detail(db, scan)


@router.delete("/{scan_id}", status_code=204)
def delete_scan(
    scan: Annotated[Scan, Depends(get_owned_scan)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    scan_service.delete_scan(db, scan)
    return Response(status_code=204)


@router.get("/{scan_id}/files", response_model=ScanFileList)
def list_scan_files(
    scan: Annotated[Scan, Depends(get_owned_scan)],
    db: Annotated[Session, Depends(get_db)],
) -> ScanFileList:
    rows = scan_service.list_scan_files(db, scan)
    return ScanFileList(items=scan_service.serialize_scan_files(rows))


__all__ = ["router"]
