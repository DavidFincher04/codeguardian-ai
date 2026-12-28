"""Deterministic explanation index loader and generic fallback."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Explanation:
    title: str
    cwe: str | None
    explanation: str
    remediation: str
    references: tuple[str, ...] = ()


def _entry_from_mapping(rule_id: str, raw: Any) -> Explanation | None:
    if not isinstance(raw, dict):
        return None

    def text(key: str, default: str = "") -> str:
        value = raw.get(key)
        return value.strip() if isinstance(value, str) else default

    title = text("title")
    explanation = text("explanation")
    remediation = text("remediation")
    if not title or not explanation or not remediation:
        return None
    cwe_raw = raw.get("cwe")
    cwe = cwe_raw.strip() if isinstance(cwe_raw, str) and cwe_raw.strip() else None
    refs_raw = raw.get("references")
    refs: list[str] = []
    if isinstance(refs_raw, list):
        for item in refs_raw:
            if isinstance(item, str) and item.strip():
                refs.append(item.strip())
    elif isinstance(refs_raw, str) and refs_raw.strip():
        refs.append(refs_raw.strip())
    return Explanation(
        title=title,
        cwe=cwe,
        explanation=explanation,
        remediation=remediation,
        references=tuple(refs),
    )


def load_explanations(directory: Path) -> dict[str, Explanation]:
    """Load explanation entries from JSON files in ``directory``.

    ``index.json`` is the primary file. Additional ``*.json`` files are merged
    deterministically by filename, supporting either a top-level ``rules``
    object or a direct ``rule_id -> entry`` mapping. Malformed files are
    ignored so missing/corrupt explanations never fail a scan.
    """

    entries: dict[str, Explanation] = {}
    try:
        candidates = sorted(Path(directory).glob("*.json"))
    except OSError:
        return entries

    for path in candidates:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                payload = json.load(handle)
        except (OSError, ValueError, TypeError):
            continue
        if not isinstance(payload, dict):
            continue
        mapping = payload.get("rules") if isinstance(payload.get("rules"), dict) else payload
        if not isinstance(mapping, dict):
            continue
        for rule_id, raw in mapping.items():
            if not isinstance(rule_id, str):
                continue
            parsed = _entry_from_mapping(rule_id, raw)
            if parsed is not None:
                entries[rule_id] = parsed
    return entries


def generic_explanation(
    rule_id: str,
    tool_message: str,
    *,
    title_hint: str | None = None,
    tool: str = "",
) -> Explanation:
    """Build a deterministic generic explanation using the tool's message."""

    safe_message = (tool_message or "").strip() or "No message was provided by the scanner."
    title = (title_hint or "").strip() or f"Uncatalogued scanner finding ({rule_id})"
    source_phrase = f"{tool} rule" if tool else "rule"
    explanation = (
        f"The scanner reported {source_phrase} {rule_id}: {safe_message} "
        "Review the flagged code and determine whether untrusted input reaches it."
    )
    remediation = (
        "Replace the risky construct with a safer API, validate or encode untrusted "
        "input, and confirm the fix with a follow-up scan."
    )
    return Explanation(
        title=title,
        cwe=None,
        explanation=explanation,
        remediation=remediation,
        references=(),
    )


def resolve_explanation(
    index: dict[str, Explanation],
    rule_id: str,
    tool_message: str,
    *,
    title_hint: str | None = None,
    tool: str = "",
) -> Explanation:
    entry = index.get(rule_id)
    if entry is not None:
        return entry
    return generic_explanation(rule_id, tool_message, title_hint=title_hint, tool=tool)


__all__ = [
    "Explanation",
    "generic_explanation",
    "load_explanations",
    "resolve_explanation",
]
