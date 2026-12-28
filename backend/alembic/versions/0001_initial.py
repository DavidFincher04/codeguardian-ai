"""Initial CodeGuardian AI schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, values: Sequence[str]) -> postgresql.ENUM:
    """Reference an already-created native enum type (no implicit CREATE TYPE)."""
    return postgresql.ENUM(*values, name=name, create_type=False)


SEVERITY = _enum("severity", ("critical", "high", "medium", "low", "info"))
CONFIDENCE = _enum("confidence", ("high", "medium", "low"))
SCAN_STATUS = _enum("scan_status", ("queued", "running", "completed", "partial", "failed"))
SOURCE_KIND = _enum("source_kind", ("paste", "files", "zip"))
FINDING_SOURCE = _enum("finding_source", ("bandit", "semgrep"))
FUNCTION_STATUS = _enum("function_status", ("scored", "skipped", "failed"))
RISK_BAND = _enum("risk_band", ("low", "medium", "high"))

ENUM_TYPES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("severity", ("critical", "high", "medium", "low", "info")),
    ("confidence", ("high", "medium", "low")),
    ("scan_status", ("queued", "running", "completed", "partial", "failed")),
    ("source_kind", ("paste", "files", "zip")),
    ("finding_source", ("bandit", "semgrep")),
    ("function_status", ("scored", "skipped", "failed")),
    ("risk_band", ("low", "medium", "high")),
)


def upgrade() -> None:
    # Native PostgreSQL enums are created explicitly so offline --sql output is complete.
    for name, values in ENUM_TYPES:
        quoted = ", ".join(f"'{value}'" for value in values)
        op.execute(f"CREATE TYPE {name} AS ENUM ({quoted})")

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "scans",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", SCAN_STATUS, nullable=False),
        sa.Column("stage", sa.Text(), nullable=True),
        sa.Column("progress", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("source_kind", SOURCE_KIND, nullable=False),
        sa.Column("engine_version", sa.Text(), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=True),
        sa.Column(
            "summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_scans_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_scans"),
    )

    op.create_table(
        "scan_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sha256", sa.CHAR(length=64), nullable=False),
        sa.Column(
            "diagnostics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scans.id"],
            name="fk_scan_files_scan_id_scans",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_scan_files"),
        sa.UniqueConstraint("scan_id", "filename", name="uq_scan_files_scan_id_filename"),
    )

    op.create_table(
        "findings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source", FINDING_SOURCE, nullable=False),
        sa.Column("rule_id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("remediation", sa.Text(), nullable=False),
        sa.Column("cwe", sa.Text(), nullable=True),
        sa.Column("severity", SEVERITY, nullable=False),
        sa.Column("confidence", CONFIDENCE, nullable=True),
        sa.Column("start_line", sa.Integer(), nullable=True),
        sa.Column("end_line", sa.Integer(), nullable=True),
        sa.Column("start_col", sa.Integer(), nullable=True),
        sa.Column("end_col", sa.Integer(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scans.id"],
            name="fk_findings_scan_id_scans",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["scan_files.id"],
            name="fk_findings_file_id_scan_files",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_findings"),
    )

    op.create_table(
        "function_analyses",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("function_name", sa.Text(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("status", FUNCTION_STATUS, nullable=False),
        sa.Column("risk_probability", postgresql.DOUBLE_PRECISION(), nullable=True),
        sa.Column("risk_band", RISK_BAND, nullable=True),
        sa.Column("graph", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "top_nodes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "diagnostics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("model_version", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scans.id"],
            name="fk_function_analyses_scan_id_scans",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["scan_files.id"],
            name="fk_function_analyses_file_id_scan_files",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_function_analyses"),
    )

    op.create_index(
        "ix_scans_user_id_created_at",
        "scans",
        ["user_id", sa.text("created_at DESC")],
        unique=False,
    )
    op.create_index("ix_scan_files_scan_id", "scan_files", ["scan_id"], unique=False)
    op.create_index(
        "ix_findings_scan_id_severity_source",
        "findings",
        ["scan_id", "severity", "source"],
        unique=False,
    )
    op.create_index(
        "ix_function_analyses_scan_id_status",
        "function_analyses",
        ["scan_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_function_analyses_scan_id_status", table_name="function_analyses")
    op.drop_index("ix_findings_scan_id_severity_source", table_name="findings")
    op.drop_index("ix_scan_files_scan_id", table_name="scan_files")
    op.drop_index("ix_scans_user_id_created_at", table_name="scans")

    op.drop_table("function_analyses")
    op.drop_table("findings")
    op.drop_table("scan_files")
    op.drop_table("scans")
    op.drop_table("users")

    for name, _values in reversed(ENUM_TYPES):
        op.execute(f"DROP TYPE {name}")
