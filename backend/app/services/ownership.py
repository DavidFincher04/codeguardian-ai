"""Single ownership implementation (owner W2).

``get_owned_scan(db, scan_id, user) -> Scan`` is the only ownership lookup;
missing, malformed and foreign scans all raise ``404 NOT_FOUND`` so callers
never reveal whether a scan id exists for another user.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Scan, User


def get_owned_scan(db: Session, scan_id: str | uuid.UUID, user: User) -> Scan:
    """Return the scan owned by ``user`` or raise ``404 NOT_FOUND``."""
    if isinstance(scan_id, uuid.UUID):
        parsed_id = scan_id
    else:
        try:
            parsed_id = uuid.UUID(str(scan_id))
        except (ValueError, AttributeError, TypeError) as exc:
            raise AppError("NOT_FOUND", "Scan not found", 404) from exc

    scan = db.execute(
        select(Scan).where(Scan.id == parsed_id, Scan.user_id == user.id)
    ).scalar_one_or_none()
    if scan is None:
        raise AppError("NOT_FOUND", "Scan not found", 404)
    return scan


__all__ = ["get_owned_scan"]
