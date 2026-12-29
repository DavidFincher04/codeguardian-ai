"""Slice 1: scan submission validation tests (owner W3)."""

from __future__ import annotations

import hashlib

import pytest

from app.core.config import settings
from app.core.errors import AppError
from app.models import SourceKind
from app.services.scan_validation import (
    EXTENSION_LANGUAGES,
    SubmittedFile,
    language_for_filename,
    validate_submission,
)


def _raise(exc_info: pytest.ExceptionInfo[AppError]) -> AppError:
    return exc_info.value


# ---------------------------------------------------------------------------
# Extension mapping
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("extension,language", sorted(EXTENSION_LANGUAGES.items()))
def test_extension_mapping(extension: str, language: str) -> None:
    assert language_for_filename(f"sample{extension}") == language
    assert language_for_filename(f"SAMPLE{extension.upper()}") == language


@pytest.mark.parametrize(
    "filename", ["README.md", "script.rb", "archive.zip", "noext", ".hidden", ""]
)
def test_unsupported_extension_maps_to_none(filename: str) -> None:
    assert language_for_filename(filename) is None


# ---------------------------------------------------------------------------
# Paste mode
# ---------------------------------------------------------------------------


def test_paste_valid_python_file() -> None:
    content = "print('hello')\n"
    result = validate_submission(mode="paste", filename="hello.py", content=content)

    assert result.source_kind is SourceKind.paste
    assert result.skipped == ()
    assert result.diagnostics == ()
    assert len(result.files) == 1
    file = result.files[0]
    assert file.filename == "hello.py"
    assert file.language == "python"
    assert file.content == content
    assert file.size_bytes == len(content.encode("utf-8"))
    assert file.sha256 == hashlib.sha256(content.encode("utf-8")).hexdigest()


def test_paste_invalid_utf8_is_replaced_after_nul_check() -> None:
    result = validate_submission(
        mode="paste", filename="x.js", content=b"const x = '\xff';\n"
    )
    assert result.files[0].content == "const x = '\ufffd';\n"


@pytest.mark.parametrize("content", ["", "   \n\t  "])
def test_paste_empty_content_raises_empty_scan(content: str) -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="paste", filename="x.py", content=content)
    error = _raise(exc_info)
    assert error.status_code == 422
    assert error.code == "EMPTY_SCAN"


def test_paste_missing_content_raises_empty_scan() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="paste", filename="x.py", content=None)
    assert exc_info.value.code == "EMPTY_SCAN"


def test_paste_nul_bytes_raise_binary_file() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="paste", filename="x.py", content=b"abc\x00def")
    error = exc_info.value
    assert error.status_code == 422
    assert error.code == "BINARY_FILE"


def test_paste_unsupported_extension_raises_unsupported_file() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="paste", filename="notes.txt", content="hello")
    error = exc_info.value
    assert error.status_code == 422
    assert error.code == "UNSUPPORTED_FILE"


@pytest.mark.parametrize("filename", ["", "   ", None, 123])
def test_paste_missing_filename_is_validation_error(filename) -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="paste", filename=filename, content="x = 1\n")
    error = exc_info.value
    assert error.status_code == 422
    assert error.code == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    "filename",
    ["dir/x.py", "dir\\x.py", "../x.py", "..", ".", "C:x.py", "a\x00.py"],
)
def test_paste_path_like_filename_is_rejected(filename: str) -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="paste", filename=filename, content="x = 1\n")
    assert exc_info.value.code == "VALIDATION_ERROR"


def test_paste_oversize_raises_payload_too_large(monkeypatch) -> None:
    monkeypatch.setattr(settings, "max_total_bytes", 10)
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="paste", filename="x.py", content="x = 123456789\n")
    error = exc_info.value
    assert error.status_code == 413
    assert error.code == "PAYLOAD_TOO_LARGE"


# ---------------------------------------------------------------------------
# Files mode
# ---------------------------------------------------------------------------


def test_files_mode_accepts_valid_files_and_skips_unsupported_and_binary() -> None:
    result = validate_submission(
        mode="files",
        files=[
            SubmittedFile("app.py", b"import os\n"),
            SubmittedFile("notes.txt", b"not code"),
            SubmittedFile("logo.png", b"PNG\x00data"),
            SubmittedFile("web.tsx", b"export const x = 1;\n"),
        ],
    )

    assert result.source_kind is SourceKind.files
    assert [f.filename for f in result.files] == ["app.py", "web.tsx"]
    assert [f.language for f in result.files] == ["python", "typescript"]
    assert [s.filename for s in result.skipped] == ["notes.txt", "logo.png"]
    assert [s.code for s in result.skipped] == ["UNSUPPORTED_FILE", "BINARY_FILE"]
    assert [d["code"] for d in result.diagnostics] == [
        "UNSUPPORTED_FILE",
        "BINARY_FILE",
    ]
    assert all(d["stage"] == "detecting" for d in result.diagnostics)
    assert all(d["severity"] == "warning" for d in result.diagnostics)
    assert result.diagnostics[0]["filename"] == "notes.txt"
    assert result.diagnostics[1]["filename"] == "logo.png"


def test_files_mode_empty_list_raises_empty_scan() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="files", files=[])
    assert exc_info.value.code == "EMPTY_SCAN"


def test_files_mode_none_raises_empty_scan() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="files", files=None)
    assert exc_info.value.code == "EMPTY_SCAN"


def test_files_mode_all_unsupported_raises_422() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(
            mode="files", files=[SubmittedFile("a.txt", b"x"), SubmittedFile("b.md", b"y")]
        )
    error = exc_info.value
    assert error.status_code == 422
    assert error.code == "UNSUPPORTED_FILE"


def test_files_mode_all_binary_raises_422() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(
            mode="files",
            files=[SubmittedFile("a.py", b"x\x00y"), SubmittedFile("b.js", b"\x00")],
        )
    error = exc_info.value
    assert error.status_code == 422
    assert error.code == "BINARY_FILE"


def test_files_mode_too_many_files_raises_422() -> None:
    files = [SubmittedFile(f"f{i}.py", b"x = 1\n") for i in range(settings.max_files + 1)]
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="files", files=files)
    error = exc_info.value
    assert error.status_code == 422
    assert error.code == "TOO_MANY_FILES"


def test_files_mode_duplicate_filename_raises_422() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(
            mode="files",
            files=[SubmittedFile("a.py", b"x=1\n"), SubmittedFile("a.py", b"y=2\n")],
        )
    error = exc_info.value
    assert error.status_code == 422
    assert error.code == "DUPLICATE_FILENAME"


def test_files_mode_total_size_over_limit_raises_413(monkeypatch) -> None:
    monkeypatch.setattr(settings, "max_total_bytes", 8)
    with pytest.raises(AppError) as exc_info:
        validate_submission(
            mode="files",
            files=[SubmittedFile("a.py", b"x = 1234"), SubmittedFile("b.py", b"y = 5678")],
        )
    error = exc_info.value
    assert error.status_code == 413
    assert error.code == "PAYLOAD_TOO_LARGE"


def test_files_mode_decoded_total_size_checked_with_invalid_utf8(monkeypatch) -> None:
    # 3 invalid bytes decode to one U+FFFD (3 bytes in UTF-8), same size; verify
    # the decoded size check still trips when multibyte replacement expands.
    monkeypatch.setattr(settings, "max_total_bytes", 10)
    content = b"\xff\xff\xff\xff"  # 4 bytes -> 4 replacement chars = 12 bytes
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="files", files=[SubmittedFile("a.py", content)])
    error = exc_info.value
    assert error.status_code == 413
    assert error.code == "PAYLOAD_TOO_LARGE"


def test_files_mode_path_like_filename_raises_validation_error() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(
            mode="files", files=[SubmittedFile("nested/a.py", b"x = 1\n")]
        )
    assert exc_info.value.code == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# Mode handling
# ---------------------------------------------------------------------------


def test_zip_mode_returns_zip_unsupported() -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode="zip")
    error = exc_info.value
    assert error.status_code == 422
    assert error.code == "ZIP_UNSUPPORTED"


@pytest.mark.parametrize("mode", [None, "", "unknown"])
def test_invalid_mode_returns_validation_error(mode) -> None:
    with pytest.raises(AppError) as exc_info:
        validate_submission(mode=mode)
    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "VALIDATION_ERROR"
