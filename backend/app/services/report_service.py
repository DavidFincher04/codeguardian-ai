"""JSON and printable HTML report service (owner W7)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Scan, ScanStatus
from app.reports.builder import build_report_model
from app.schemas import ScanReport

_TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "reports" / "templates"
_TEMPLATE_NAME = "report.html.j2"

# Autoescape is always on for the report template: every stored string
# (filenames, findings, evidence, model card text) is untrusted.
_ENV = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=True,
    trim_blocks=True,
    lstrip_blocks=True,
)


def _format_utc(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return (
        value.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


_ENV.filters["utc"] = _format_utc


def ensure_report_ready(scan: Scan) -> None:
    """Raise ``409 SCAN_NOT_READY`` while the scan is queued or running."""
    status = ScanStatus(scan.status.value)
    if status in (ScanStatus.queued, ScanStatus.running):
        raise AppError("SCAN_NOT_READY", "Scan is not ready yet", 409)


def build_report(db: Session, scan: Scan) -> ScanReport:
    """Build the canonical report for a terminal scan."""
    ensure_report_ready(scan)
    return build_report_model(db, scan)


def render_report_json(report: ScanReport) -> str:
    """Serialise a ``ScanReport`` to JSON using the frozen schemas."""
    return report.model_dump_json()


def render_report_html(report: ScanReport) -> str:
    """Render the self-contained printable HTML report."""
    template = _ENV.get_template(_TEMPLATE_NAME)
    return template.render(report=report)


__all__: list[str] = [
    "build_report",
    "ensure_report_ready",
    "render_report_html",
    "render_report_json",
]
