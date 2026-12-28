"""Write submitted files into an isolated workdir and map paths back."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from app.analysis.sast.types import AnalysisDiagnostic, SourceFile

_UNSAFE_COMPONENT = re.compile(r"[^A-Za-z0-9._-]+")
_KNOWN_LANGUAGES = {
    "python": "python",
    "javascript": "javascript",
    "js": "javascript",
    "typescript": "typescript",
    "ts": "typescript",
    "c": "c",
    "cpp": "cpp",
    "c++": "cpp",
    "cxx": "cpp",
}


@dataclass(frozen=True)
class StagedFile:
    source: SourceFile
    path: Path
    language: str  # normalised language key


def sanitize_component(value: str, *, fallback: str) -> str:
    cleaned = _UNSAFE_COMPONENT.sub("_", (value or "").strip())
    cleaned = cleaned.strip("._")
    if not cleaned:
        cleaned = fallback
    if len(cleaned) > 120:
        cleaned = cleaned[:120]
    return cleaned


def basename_for(filename: str) -> str:
    # Treat both separators as separators regardless of host platform.
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    return sanitize_component(name, fallback="source.txt")


def normalise_language(language: str) -> str | None:
    return _KNOWN_LANGUAGES.get((language or "").strip().lower())


def path_key(path: Path | str, *, workdir: Path | None = None) -> str:
    candidate = Path(path)
    if not candidate.is_absolute() and workdir is not None:
        candidate = workdir / candidate
    try:
        resolved = candidate.resolve(strict=False)
    except OSError:
        resolved = candidate.absolute()
    return os.path.normcase(str(resolved))


def stage_files(
    files: Sequence[SourceFile], workdir: Path
) -> tuple[list[StagedFile], dict[str, StagedFile], list[AnalysisDiagnostic]]:
    """Write supported files to ``workdir/<file.id>/<basename>``.

    Returns the staged files, a lookup table keyed by normalised absolute path,
    and diagnostics for unsupported languages.
    """

    staged: list[StagedFile] = []
    by_path: dict[str, StagedFile] = {}
    diagnostics: list[AnalysisDiagnostic] = []

    for source in files:
        language = normalise_language(source.language)
        if language is None:
            diagnostics.append(
                AnalysisDiagnostic(
                    code="UNSUPPORTED_LANGUAGE",
                    severity="warning",
                    message=(
                        f"Unsupported language for SAST: {source.language!r} "
                        f"(file {source.filename!r})"
                    ),
                    file_id=source.id,
                    filename=source.filename,
                    details={"language": source.language},
                )
            )
            continue

        directory = workdir / sanitize_component(source.id, fallback="file")
        target = directory / basename_for(source.filename)
        directory.mkdir(parents=True, exist_ok=True)
        # newline="" preserves the submitted bytes/text line endings.
        with open(target, "w", encoding="utf-8", newline="") as handle:
            handle.write(source.content)

        item = StagedFile(source=source, path=target, language=language)
        staged.append(item)
        by_path[path_key(target)] = item

    return staged, by_path, diagnostics


def lookup_path(
    reported_path: str | Path,
    by_path: dict[str, StagedFile],
    *,
    workdir: Path,
) -> StagedFile | None:
    """Resolve a tool-reported path back to a staged file, or ``None``."""

    if not reported_path:
        return None
    candidate = Path(reported_path)
    if not candidate.is_absolute():
        candidate = workdir / candidate
    return by_path.get(path_key(candidate))


__all__ = [
    "StagedFile",
    "basename_for",
    "lookup_path",
    "normalise_language",
    "path_key",
    "sanitize_component",
    "stage_files",
]
