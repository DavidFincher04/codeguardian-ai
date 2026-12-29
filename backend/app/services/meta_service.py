"""Meta service: model card and rules summary (owner W7)."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from app.core.config import settings
from app.schemas import ModelCard, ModelCardResponse, RulesSummary

logger = logging.getLogger("app.meta")

_MODEL_CARD_FILENAME = "model-card.json"


def load_model_card_bundle(
    artifact_dir: str | Path | None = None,
) -> tuple[ModelCard | None, bool]:
    """Load ``model-card.json`` and return ``(card, is_fixture)``.

    Missing, unreadable or invalid cards return ``(None, False)`` without
    raising or leaking path/error details to callers.
    """
    base = Path(artifact_dir) if artifact_dir is not None else settings.model_artifact_dir
    path = base / _MODEL_CARD_FILENAME
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        logger.warning("model_card_unavailable reason=unreadable_or_missing")
        return None, False
    if not isinstance(raw, Mapping):
        logger.warning("model_card_unavailable reason=invalid_shape")
        return None, False
    is_fixture = raw.get("fixture") is True
    try:
        card = ModelCard.model_validate(raw)
    except ValidationError:
        logger.warning("model_card_unavailable reason=validation_failed")
        return None, False
    return card, is_fixture


def load_model_card(artifact_dir: str | Path | None = None) -> ModelCard | None:
    """Return the validated model card or ``None`` when unavailable."""
    card, _ = load_model_card_bundle(artifact_dir)
    return card


def load_rules_summary(rules_dir: str | Path | None = None) -> RulesSummary:
    """Count Semgrep rules in YAML files and detect whether Bandit imports."""
    base = Path(rules_dir) if rules_dir is not None else settings.semgrep_rules_dir
    rule_count = 0
    try:
        if base.is_dir():
            paths = sorted(
                path
                for path in base.rglob("*")
                if path.is_file() and path.suffix.lower() in {".yaml", ".yml"}
            )
            for path in paths:
                try:
                    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
                except (OSError, UnicodeError, yaml.YAMLError):
                    continue
                if isinstance(loaded, Mapping):
                    rules = loaded.get("rules")
                    if isinstance(rules, list):
                        rule_count += len(rules)
    except OSError:
        rule_count = 0

    try:
        bandit_enabled = find_spec("bandit") is not None
    except (ImportError, ValueError):
        bandit_enabled = False

    return RulesSummary(
        bandit_enabled=bandit_enabled,
        semgrep_rule_count=rule_count,
    )


def get_model_card_response(
    *,
    artifact_dir: str | Path | None = None,
    rules_dir: str | Path | None = None,
) -> ModelCardResponse:
    """Build the public ``GET /meta/model-card`` response."""
    card, _ = load_model_card_bundle(artifact_dir)
    rules_summary = load_rules_summary(rules_dir)
    if card is None:
        return ModelCardResponse(
            available=False,
            model_version=None,
            model_card=None,
            graph_mode=None,
            rules_summary=rules_summary,
        )
    return ModelCardResponse(
        available=True,
        model_version=card.model_version,
        model_card=card,
        graph_mode=card.graph.mode,
        rules_summary=rules_summary,
    )


__all__ = [
    "get_model_card_response",
    "load_model_card",
    "load_model_card_bundle",
    "load_rules_summary",
]
