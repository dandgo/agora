"""Sidecar metadata hook — loads .meta.yaml alongside raw files."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from agora.converters.base import ConversionMetadata

__all__ = ["load_sidecar"]

log = logging.getLogger(__name__)


def load_sidecar(path: Path) -> ConversionMetadata:
    """Load sidecar metadata from ``<path>.meta.yaml`` if it exists.

    Returns an empty dict if the sidecar file is absent.  Malformed YAML
    logs a warning and returns an empty dict (never raises).
    """
    sidecar_path = path.parent / f"{path.name}.meta.yaml"
    if not sidecar_path.exists():
        return ConversionMetadata()

    try:
        raw = sidecar_path.read_text(encoding="utf-8")
        data: Any = yaml.safe_load(raw)
    except Exception:
        log.warning("Malformed sidecar YAML, ignoring: %s", sidecar_path)
        return ConversionMetadata()

    if not isinstance(data, dict):
        log.warning("Sidecar YAML is not a mapping, ignoring: %s", sidecar_path)
        return ConversionMetadata()

    # Merge known fields into ConversionMetadata
    result = ConversionMetadata()
    _KNOWN_KEYS = {
        "title",
        "author",
        "source_url",
        "source_type",
        "priority",
        "relates_to",
        "notes",
        "language",
    }
    for key in _KNOWN_KEYS:
        if key in data:
            result[key] = data[key]  # type: ignore[literal-required]
    return result
