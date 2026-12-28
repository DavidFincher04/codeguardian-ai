"""Rule metadata, fixtures, explanation coverage and generic fallback tests."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.analysis.sast.explanations import (
    Explanation,
    generic_explanation,
    load_explanations,
    resolve_explanation,
)
from tests.sast.helpers import (
    DOCS_RULES_PATH,
    EXPLANATIONS_DIR,
    bundled_rule_ids,
    bundled_rules,
    fixture_paths,
)

PLACEHOLDER_PATTERN = re.compile(
    r"\{[^{}]*\}|\{\{|\}\}|<[^<>]*>|\bTODO\b|\bTBD\b|\bFIXME\b|%\([a-z_]+\)s"
)
CWE_PATTERN = re.compile(r"^CWE-\d+$")
COMMON_BANDIT_IDS = {
    "B101",
    "B102",
    "B105",
    "B301",
    "B307",
    "B324",
    "B403",
    "B404",
    "B602",
    "B603",
    "B604",
    "B605",
    "B608",
    "B701",
}


def _rules_by_id() -> dict[str, dict]:
    return {str(rule["id"]): rule for _, rule in bundled_rules()}


def test_rule_count_and_language_mix() -> None:
    rules = _rules_by_id()
    ids = list(rules)
    assert len(ids) == len(set(ids))
    assert 12 <= len(ids) <= 20

    js_ts = [
        rule
        for rule in rules.values()
        if {"javascript", "typescript"} & set(rule.get("languages") or [])
    ]
    c_cpp = [
        rule
        for rule in rules.values()
        if {"c", "cpp"} & set(rule.get("languages") or [])
    ]
    assert len(js_ts) >= 6
    assert len(c_cpp) >= 4


def test_rule_metadata_is_complete_and_original() -> None:
    rules = _rules_by_id()
    assert all(rule_id.startswith("cg.") for rule_id in rules)

    for rule_id, rule in rules.items():
        metadata = rule.get("metadata") or {}
        assert metadata.get("category") == "security", rule_id
        cwe = metadata.get("cwe")
        assert isinstance(cwe, str) and CWE_PATTERN.match(cwe), rule_id
        assert metadata.get("confidence") in {"high", "medium", "low"}, rule_id
        assert isinstance(metadata.get("title"), str) and metadata["title"].strip(), rule_id
        references = metadata.get("references")
        assert isinstance(references, list) and references, rule_id
        assert all(isinstance(ref, str) and ref.startswith("http") for ref in references), rule_id
        assert rule.get("severity") in {"ERROR", "WARNING", "INFO"}, rule_id
        assert isinstance(rule.get("message"), str) and rule["message"].strip(), rule_id
        assert rule.get("id", "").startswith("cg."), rule_id
        assert rule.get("patterns") or rule.get("pattern-either") or rule.get(
            "pattern-regex"
        ) or rule.get("pattern"), rule_id


def test_every_rule_has_vulnerable_and_safe_fixture() -> None:
    for _, rule in bundled_rules():
        rule_id = str(rule["id"])
        vulnerable, safe = fixture_paths(rule_id)
        assert vulnerable is not None, f"missing vulnerable fixture for {rule_id}"
        assert safe is not None, f"missing safe fixture for {rule_id}"
        assert vulnerable.is_file() and safe.is_file()

        languages = set(rule.get("languages") or [])
        allowed_suffixes = {".c", ".h", ".cpp", ".cc", ".cxx", ".hpp"} if languages <= {
            "c",
            "cpp",
        } else {".js", ".jsx", ".ts", ".tsx"}
        assert vulnerable.suffix in allowed_suffixes, rule_id
        assert safe.suffix in allowed_suffixes, rule_id


def test_explanation_index_covers_all_rules_and_common_bandit_tests() -> None:
    entries = load_explanations(EXPLANATIONS_DIR)
    rules = _rules_by_id()

    for rule_id, rule in rules.items():
        assert rule_id in entries, f"missing explanation for {rule_id}"
        entry = entries[rule_id]
        assert entry.title.strip()
        assert entry.explanation.strip()
        assert entry.remediation.strip()
        assert entry.cwe == rule["metadata"]["cwe"], rule_id
        assert entry.references, rule_id

    missing_bandit = COMMON_BANDIT_IDS - set(entries)
    assert not missing_bandit, f"missing Bandit explanations: {sorted(missing_bandit)}"


def test_explanations_are_plain_deterministic_text_without_placeholders() -> None:
    entries = load_explanations(EXPLANATIONS_DIR)
    assert entries

    for rule_id, entry in entries.items():
        assert isinstance(entry, Explanation)
        for field_name in ("title", "explanation", "remediation"):
            text = getattr(entry, field_name)
            assert text and text == text.strip(), (rule_id, field_name)
            assert PLACEHOLDER_PATTERN.search(text) is None, (rule_id, field_name, text)
            assert "<" not in text and ">" not in text, (rule_id, field_name, text)
            assert "{{" not in text and "}}" not in text, (rule_id, field_name, text)
            assert "\n" not in text, (rule_id, field_name, text)
        if entry.cwe is not None:
            assert CWE_PATTERN.match(entry.cwe), (rule_id, entry.cwe)
        assert all(ref.startswith("http") for ref in entry.references), rule_id

    # Loading twice yields the same entries (deterministic).
    assert load_explanations(EXPLANATIONS_DIR) == entries


def test_explanation_loader_merges_files_and_ignores_malformed(
    tmp_path: Path,
) -> None:
    (tmp_path / "b.json").write_text(
        json.dumps(
            {
                "rules": {
                    "X2": {
                        "title": "Title two",
                        "cwe": None,
                        "explanation": "Explanation two.",
                        "remediation": "Remediation two.",
                        "references": [],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "a.json").write_text(
        json.dumps(
            {
                "X1": {
                    "title": "Title one",
                    "cwe": "CWE-1",
                    "explanation": "Explanation one.",
                    "remediation": "Remediation one.",
                    "references": ["https://example.test/one"],
                }
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "empty.json").write_text("[]", encoding="utf-8")
    (tmp_path / "incomplete.json").write_text(
        json.dumps({"rules": {"X3": {"title": "Only title"}}}), encoding="utf-8"
    )

    entries = load_explanations(tmp_path)

    assert set(entries) == {"X1", "X2"}
    assert entries["X1"].cwe == "CWE-1"
    assert entries["X1"].references == ("https://example.test/one",)
    assert entries["X2"].cwe is None
    assert entries["X2"].references == ()


def test_load_explanations_missing_directory_returns_empty(tmp_path: Path) -> None:
    assert load_explanations(tmp_path / "does-not-exist") == {}


def test_generic_explanation_uses_original_tool_message_plainly() -> None:
    message = "Uncatalogued check <script>alert(1)</script> & more"
    explanation = generic_explanation(
        "cg.unknown.rule", message, title_hint="Custom title", tool="semgrep"
    )

    assert explanation.title == "Custom title"
    assert explanation.cwe is None
    assert explanation.references == ()
    assert "cg.unknown.rule" in explanation.explanation
    assert message in explanation.explanation
    assert explanation.explanation.startswith("The scanner reported semgrep rule cg.unknown.rule:")
    assert explanation.remediation.strip()
    assert "<script>alert(1)</script>" in explanation.explanation


def test_generic_explanation_handles_empty_message_and_title() -> None:
    explanation = generic_explanation("B999", "   ")

    assert explanation.title == "Uncatalogued scanner finding (B999)"
    assert "No message was provided by the scanner." in explanation.explanation
    assert "rule B999" in explanation.explanation


def test_resolve_explanation_prefers_index_then_falls_back() -> None:
    entries = load_explanations(EXPLANATIONS_DIR)

    known = resolve_explanation(entries, "cg.js.eval", "tool message", tool="semgrep")
    assert known is entries["cg.js.eval"]
    assert known.title != "tool message"

    unknown = resolve_explanation(
        entries, "cg.unknown", "tool message", title_hint="Hint", tool="semgrep"
    )
    assert unknown.title == "Hint"
    assert "tool message" in unknown.explanation


def test_docs_sast_rules_lists_every_rule() -> None:
    assert DOCS_RULES_PATH.is_file(), "docs/sast-rules.md is missing"
    document = DOCS_RULES_PATH.read_text(encoding="utf-8")
    entries = load_explanations(EXPLANATIONS_DIR)

    for rule_id, rule in _rules_by_id().items():
        assert rule_id in document, f"{rule_id} missing from docs/sast-rules.md"
        assert rule["metadata"]["cwe"] in document
        assert rule["metadata"]["title"] in document
        assert rule_id in entries
