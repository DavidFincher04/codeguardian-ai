"""Multipart scan submission validation (owner W3).

Contract: ``docs/workstreams.md`` A2.3 and ``docs/contracts/api.md`` (Scans).

This module is intentionally independent of FastAPI so it can be tested
directly.  The API layer parses the multipart request into ``SubmittedFile``
objects and calls :func:`validate_submission`.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.core.config import settings
from app.core.errors import AppError
from app.models import SourceKind
from app.services.summary_service import make_diagnostic

EXTENSION_LANGUAGES: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
}

ALLOWED_EXTENSIONS: tuple[str, ...] = tuple(EXTENSION_LANGUAGES)


@dataclass(frozen=True)
class SubmittedFile:
    """One raw uploaded file part."""

    filename: str
    content: bytes


@dataclass(frozen=True)
class ValidatedFile:
    """An accepted text file ready to be persisted as a ``ScanFile``."""

    filename: str
    language: str
    content: str
    size_bytes: int
    sha256: str


@dataclass(frozen=True)
class SkippedFile:
    """A submitted file skipped during intake validation."""

    filename: str
    code: str
    message: str
    diagnostic: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ValidatedSubmission:
    """Result of validating a scan submission."""

    source_kind: SourceKind
    files: tuple[ValidatedFile, ...]
    skipped: tuple[SkippedFile, ...]
    diagnostics: tuple[dict[str, Any], ...]


def language_for_filename(filename: str) -> str | None:
    """Map a filename extension to a supported language (case-insensitive)."""
    _, extension = os.path.splitext(filename)
    return EXTENSION_LANGUAGES.get(extension.lower())


def _validation_error(message: str, details: dict[str, Any] | None = None) -> AppError:
    return AppError("VALIDATION_ERROR", message, 422, details)


def _check_filename(filename: Any, *, field_name: str = "filename") -> str:
    if not isinstance(filename, str) or not filename.strip():
        raise _validation_error(
            "A non-empty file name is required.",
            {"field": field_name},
        )
    if "\x00" in filename:
        raise _validation_error(
            "File names must not contain NUL characters.",
            {"field": field_name},
        )
    if (
        filename in (".", "..")
        or "/" in filename
        or "\\" in filename
        or ":" in filename
        or os.path.basename(filename) != filename
    ):
        raise _validation_error(
            "File names must be base names without path separators.",
            {"field": field_name},
        )
    return filename


def _too_large(total_bytes: int) -> AppError:
    return AppError(
        "PAYLOAD_TOO_LARGE",
        "The submitted scan exceeds the maximum allowed size.",
        413,
        {"total_bytes": total_bytes, "max_total_bytes": settings.max_total_bytes},
    )


def _make_validated(filename: str, language: str, content: str) -> ValidatedFile:
    encoded = content.encode("utf-8")
    return ValidatedFile(
        filename=filename,
        language=language,
        content=content,
        size_bytes=len(encoded),
        sha256=hashlib.sha256(encoded).hexdigest(),
    )


def _validate_paste(
    filename: Any, content: bytes | str | None
) -> ValidatedSubmission:
    resolved_name = _check_filename(filename)
    if content is None:
        raise AppError("EMPTY_SCAN", "Submitted content is empty.", 422)

    if isinstance(content, bytes):
        if len(content) > settings.max_total_bytes:
            raise _too_large(len(content))
        if b"\x00" in content:
            raise AppError(
                "BINARY_FILE",
                "The submitted content contains binary (NUL) bytes.",
                422,
            )
        text = content.decode("utf-8", errors="replace")
    elif isinstance(content, str):
        if "\x00" in content:
            raise AppError(
                "BINARY_FILE",
                "The submitted content contains binary (NUL) bytes.",
                422,
            )
        text = content
    else:
        raise _validation_error("content must be text.", {"field": "content"})

    encoded = text.encode("utf-8")
    if len(encoded) > settings.max_total_bytes:
        raise _too_large(len(encoded))
    if not text.strip():
        raise AppError("EMPTY_SCAN", "Submitted content is empty.", 422)

    language = language_for_filename(resolved_name)
    if language is None:
        raise AppError(
            "UNSUPPORTED_FILE",
            "This file type is not supported for scanning.",
            422,
            {"filename": resolved_name, "allowed_extensions": list(ALLOWED_EXTENSIONS)},
        )

    validated = _make_validated(resolved_name, language, text)
    return ValidatedSubmission(
        source_kind=SourceKind.paste,
        files=(validated,),
        skipped=(),
        diagnostics=(),
    )


def _validate_files(files: Sequence[SubmittedFile] | None) -> ValidatedSubmission:
    submitted = list(files or [])
    if not submitted:
        raise AppError("EMPTY_SCAN", "No files were submitted.", 422)
    if len(submitted) > settings.max_files:
        raise AppError(
            "TOO_MANY_FILES",
            f"Too many files submitted; the maximum is {settings.max_files}.",
            422,
            {"submitted": len(submitted), "max_files": settings.max_files},
        )

    names: list[str] = []
    for index, item in enumerate(submitted):
        if not isinstance(item, SubmittedFile):
            raise _validation_error("Invalid file part.", {"index": index})
        names.append(_check_filename(item.filename, field_name=f"files[{index}]"))

    seen: set[str] = set()
    for name in names:
        if name in seen:
            raise AppError(
                "DUPLICATE_FILENAME",
                "Duplicate file names are not allowed.",
                422,
                {"filename": name},
            )
        seen.add(name)

    raw_total = sum(len(item.content) for item in submitted)
    if raw_total > settings.max_total_bytes:
        raise _too_large(raw_total)

    accepted: list[ValidatedFile] = []
    skipped: list[SkippedFile] = []
    diagnostics: list[dict[str, Any]] = []
    decoded_total = 0
    for item in submitted:
        name = item.filename
        if b"\x00" in item.content:
            message = f"Skipped {name}: file contains binary (NUL) bytes."
            diagnostic = make_diagnostic(
                "BINARY_FILE",
                message,
                severity="warning",
                stage="detecting",
                filename=name,
                details={"size_bytes": len(item.content)},
            )
            skipped.append(SkippedFile(name, "BINARY_FILE", message, diagnostic))
            diagnostics.append(diagnostic)
            continue
        language = language_for_filename(name)
        if language is None:
            _, extension = os.path.splitext(name)
            message = f"Skipped {name}: unsupported file type."
            diagnostic = make_diagnostic(
                "UNSUPPORTED_FILE",
                message,
                severity="warning",
                stage="detecting",
                filename=name,
                details={"extension": extension.lower() or None},
            )
            skipped.append(SkippedFile(name, "UNSUPPORTED_FILE", message, diagnostic))
            diagnostics.append(diagnostic)
            continue
        text = item.content.decode("utf-8", errors="replace")
        validated = _make_validated(name, language, text)
        decoded_total += validated.size_bytes
        if decoded_total > settings.max_total_bytes:
            raise _too_large(decoded_total)
        accepted.append(validated)

    if not accepted:
        details = {"skipped": [dict(item) for item in diagnostics]}
        codes = {item.code for item in skipped}
        if "UNSUPPORTED_FILE" in codes:
            raise AppError(
                "UNSUPPORTED_FILE",
                "No supported files were submitted.",
                422,
                details,
            )
        raise AppError(
            "BINARY_FILE",
            "No scannable text files were submitted.",
            422,
            details,
        )

    return ValidatedSubmission(
        source_kind=SourceKind.files,
        files=tuple(accepted),
        skipped=tuple(skipped),
        diagnostics=tuple(diagnostics),
    )


def validate_submission(
    *,
    mode: str | None,
    filename: str | None = None,
    content: bytes | str | None = None,
    files: Sequence[SubmittedFile] | None = None,
) -> ValidatedSubmission:
    """Validate a multipart scan submission and return accepted/skipped files.

    Raises :class:`AppError` with the frozen error codes for invalid input.
    """
    if not isinstance(mode, str) or not mode.strip():
        raise _validation_error("mode is required.", {"field": "mode"})
    normalized_mode = mode.strip().lower()
    if normalized_mode == "zip":
        raise AppError(
            "ZIP_UNSUPPORTED",
            "ZIP uploads are not supported; paste code or submit individual files.",
            422,
        )
    if normalized_mode == "paste":
        return _validate_paste(filename, content)
    if normalized_mode == "files":
        return _validate_files(files)
    raise _validation_error("Unsupported scan mode.", {"field": "mode"})


__all__ = [
    "ALLOWED_EXTENSIONS",
    "EXTENSION_LANGUAGES",
    "SkippedFile",
    "SubmittedFile",
    "ValidatedFile",
    "ValidatedSubmission",
    "language_for_filename",
    "validate_submission",
]
