"""Converter registry — maps file extensions to converter instances."""

from __future__ import annotations

from agora.converters.base import Converter
from agora.converters.tier1 import HTMLConverter, MarkdownConverter, PlainTextConverter
from agora.converters.tier2 import (
    CSVConverter,
    DocxConverter,
    JSONConverter,
    NotebookConverter,
    PDFConverter,
)
from agora.converters.tier3 import VisionConverter

__all__ = ["CONVERTER_REGISTRY", "get_converter"]

_vision = VisionConverter()

CONVERTER_REGISTRY: dict[str, Converter] = {
    # Tier 1 — Native
    ".md": MarkdownConverter(),
    ".txt": PlainTextConverter(),
    ".html": HTMLConverter(),
    # Tier 2 — Conversion
    ".pdf": PDFConverter(),
    ".docx": DocxConverter(),
    ".csv": CSVConverter(),
    ".json": JSONConverter(),
    ".ipynb": NotebookConverter(),
    # Tier 3 — Vision (placeholder until S06a)
    ".png": _vision,
    ".jpg": _vision,
    ".jpeg": _vision,
    ".svg": _vision,
}


def get_converter(ext: str) -> Converter | None:
    """Look up a converter by extension (case-insensitive).

    Returns ``None`` for unregistered extensions.
    """
    return CONVERTER_REGISTRY.get(ext.lower())
