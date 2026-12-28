"""Shared helpers for W4 SAST tests."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from app.analysis.sast.bandit_adapter import bandit_available
from app.analysis.sast.semgrep_adapter import resolve_semgrep_binary
from app.analysis.sast.types import SourceFile

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent
RULES_DIR = BACKEND_DIR / "rules" / "semgrep"
FIXTURES_DIR = BACKEND_DIR / "rules" / "fixtures"
EXPLANATIONS_DIR = BACKEND_DIR / "rules" / "explanations"
SAMPLE_PROJECT_DIR = REPO_DIR / "fixtures" / "sample-project"
DOCS_RULES_PATH = REPO_DIR / "docs" / "sast-rules.md"

LANGUAGE_BY_SUFFIX: dict[str, str] = {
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

logger = logging.getLogger(__name__)

BANDIT_AVAILABLE = bandit_available()
SEMGREP_BIN = resolve_semgrep_binary("semgrep")
SEMGREP_AVAILABLE = SEMGREP_BIN is not None

BANDIT_SKIP_REASON = "Bandit is not installed in the Python environment running tests"
SEMGREP_SKIP_REASON = (
    "Semgrep binary is not available (install backend/requirements-tools.txt or set SEMGREP_BIN)"
)

if not BANDIT_AVAILABLE:
    logger.warning(BANDIT_SKIP_REASON)
if not SEMGREP_AVAILABLE:
    logger.warning(SEMGREP_SKIP_REASON)


def bundled_rules() -> list[tuple[Path, dict[str, Any]]]:
    """Return ``(path, rule)`` for every bundled local Semgrep rule."""

    rules: list[tuple[Path, dict[str, Any]]] = []
    for path in sorted(RULES_DIR.rglob("*.yaml")):
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        for rule in payload.get("rules", []) or []:
            if isinstance(rule, dict):
                rules.append((path, rule))
    return rules


def bundled_rule_ids() -> list[str]:
    return [str(rule["id"]) for _, rule in bundled_rules()]


def fixture_paths(rule_id: str) -> tuple[Path | None, Path | None]:
    directory = FIXTURES_DIR / rule_id
    vulnerable = next(iter(sorted(directory.glob("vulnerable.*"))), None)
    safe = next(iter(sorted(directory.glob("safe.*"))), None)
    return vulnerable, safe


def source_file_from_path(
    file_id: str, path: Path, *, filename: str | None = None
) -> SourceFile:
    suffix = path.suffix.lower()
    language = LANGUAGE_BY_SUFFIX[suffix]
    return SourceFile(
        id=file_id,
        filename=filename or path.name,
        language=language,
        content=path.read_text(encoding="utf-8"),
    )


def sample_project_files() -> list[SourceFile]:
    files: list[SourceFile] = []
    for path in sorted(SAMPLE_PROJECT_DIR.iterdir()):
        if not path.is_file():
            continue
        files.append(
            source_file_from_path(f"file-{path.name}", path, filename=path.name)
        )
    return files


def staged_file_for(
    tmp_path: Path,
    *,
    file_id: str = "file-1",
    filename: str = "sample.js",
    language: str = "javascript",
    content: str,
) -> tuple[Any, dict[str, Any], list[Any]]:
    from app.analysis.sast.staging import stage_files

    source = SourceFile(
        id=file_id, filename=filename, language=language, content=content
    )
    staged, by_path, diagnostics = stage_files([source], tmp_path)
    return staged[0], by_path, diagnostics
