"""SQLAlchemy 2.x ORM models for CodeGuardian AI.

Frozen by W0 — mirrors ``docs/workstreams.md`` §2.4 and ``docs/contracts/database.md``.

The PostgreSQL enum types are declared natively with ``create_type=False`` so the
migration (``alembic/versions/0001_initial.py``) owns their explicit creation and
dropping. ``scans.stage`` and ``scan_files.language`` are plain TEXT columns.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CHAR,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    desc,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative base for all CodeGuardian AI tables."""


# ---------------------------------------------------------------------------
# Enums (identical values to Pydantic / TypeScript, §2.2)
# ---------------------------------------------------------------------------


class Severity(str, enum.Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


class Confidence(str, enum.Enum):
    high = "high"
    medium = "medium"
    low = "low"


class ScanStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    completed = "completed"
    partial = "partial"
    failed = "failed"


class SourceKind(str, enum.Enum):
    paste = "paste"
    files = "files"
    zip = "zip"


class FindingSource(str, enum.Enum):
    bandit = "bandit"
    semgrep = "semgrep"


class FunctionStatus(str, enum.Enum):
    scored = "scored"
    skipped = "skipped"
    failed = "failed"


class RiskBand(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"


def _pg_enum(enum_cls: type[enum.Enum], name: str) -> PgEnum:
    """Build a native PostgreSQL enum bound to ``enum_cls``'s values."""
    return PgEnum(
        enum_cls,
        name=name,
        create_type=False,
        values_callable=lambda cls: [member.value for member in cls],
    )


# Native PostgreSQL enum types: severity, confidence, scan_status, source_kind,
# finding_source, function_status, risk_band (§2.4).
SEVERITY_ENUM = _pg_enum(Severity, "severity")
CONFIDENCE_ENUM = _pg_enum(Confidence, "confidence")
SCAN_STATUS_ENUM = _pg_enum(ScanStatus, "scan_status")
SOURCE_KIND_ENUM = _pg_enum(SourceKind, "source_kind")
FINDING_SOURCE_ENUM = _pg_enum(FindingSource, "finding_source")
FUNCTION_STATUS_ENUM = _pg_enum(FunctionStatus, "function_status")
RISK_BAND_ENUM = _pg_enum(RiskBand, "risk_band")


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    scans: Mapped[list[Scan]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class Scan(Base):
    __tablename__ = "scans"
    __table_args__ = (
        Index("ix_scans_user_id_created_at", "user_id", desc("created_at")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[ScanStatus] = mapped_column(SCAN_STATUS_ENUM, nullable=False)
    stage: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )
    source_kind: Mapped[SourceKind] = mapped_column(SOURCE_KIND_ENUM, nullable=False)
    engine_version: Mapped[str] = mapped_column(Text, nullable=False)
    model_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped[User] = relationship(back_populates="scans")
    files: Mapped[list[ScanFile]] = relationship(
        back_populates="scan", cascade="all, delete-orphan", passive_deletes=True
    )
    findings: Mapped[list[Finding]] = relationship(
        back_populates="scan", cascade="all, delete-orphan", passive_deletes=True
    )
    function_analyses: Mapped[list[FunctionAnalysis]] = relationship(
        back_populates="scan", cascade="all, delete-orphan", passive_deletes=True
    )


class ScanFile(Base):
    __tablename__ = "scan_files"
    __table_args__ = (
        UniqueConstraint("scan_id", "filename", name="uq_scan_files_scan_id_filename"),
        Index("ix_scan_files_scan_id", "scan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    scan_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    diagnostics: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )

    scan: Mapped[Scan] = relationship(back_populates="files")
    findings: Mapped[list[Finding]] = relationship(
        back_populates="file", cascade="all, delete-orphan", passive_deletes=True
    )
    function_analyses: Mapped[list[FunctionAnalysis]] = relationship(
        back_populates="file", cascade="all, delete-orphan", passive_deletes=True
    )


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (
        Index("ix_findings_scan_id_severity_source", "scan_id", "severity", "source"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    scan_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("scan_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    source: Mapped[FindingSource] = mapped_column(FINDING_SOURCE_ENUM, nullable=False)
    rule_id: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    remediation: Mapped[str] = mapped_column(Text, nullable=False)
    cwe: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[Severity] = mapped_column(SEVERITY_ENUM, nullable=False)
    confidence: Mapped[Confidence | None] = mapped_column(CONFIDENCE_ENUM, nullable=True)
    start_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_col: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_col: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    # SQLAlchemy's declarative base reserves the attribute name ``metadata``;
    # the database column is still named exactly ``metadata`` (§2.4, DECISIONS D-05).
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    scan: Mapped[Scan] = relationship(back_populates="findings")
    file: Mapped[ScanFile] = relationship(back_populates="findings")


class FunctionAnalysis(Base):
    __tablename__ = "function_analyses"
    __table_args__ = (
        Index("ix_function_analyses_scan_id_status", "scan_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    scan_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("scan_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    function_name: Mapped[str] = mapped_column(Text, nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[FunctionStatus] = mapped_column(
        FUNCTION_STATUS_ENUM, nullable=False
    )
    risk_probability: Mapped[float | None] = mapped_column(Double, nullable=True)
    risk_band: Mapped[RiskBand | None] = mapped_column(RISK_BAND_ENUM, nullable=True)
    graph: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    top_nodes: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    diagnostics: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    model_version: Mapped[str | None] = mapped_column(Text, nullable=True)

    scan: Mapped[Scan] = relationship(back_populates="function_analyses")
    file: Mapped[ScanFile] = relationship(back_populates="function_analyses")


__all__ = [
    "Base",
    "User",
    "Scan",
    "ScanFile",
    "Finding",
    "FunctionAnalysis",
    "Severity",
    "Confidence",
    "ScanStatus",
    "SourceKind",
    "FindingSource",
    "FunctionStatus",
    "RiskBand",
]
