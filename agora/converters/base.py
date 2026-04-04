"""Converter protocol, result dataclass, and metadata type."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, TypedDict


class ConversionMetadata(TypedDict, total=False):
    """Typed metadata fields that converters may populate.

    All fields are optional because availability depends on the converter.
    Consumers must use ``.get()`` or ``in`` checks, not direct indexing.
    """

    title: str
    author: str
    page_count: int
    word_count: int
    dimensions: tuple[int, int]
    language: str
    # Sidecar fields (merged from .meta.yaml)
    source_url: str
    source_type: str
    priority: str
    relates_to: list[str]
    notes: str


@dataclass(slots=True)
class ConversionResult:
    """Output of a format converter."""

    content: str
    metadata: ConversionMetadata
    warnings: list[str] = field(default_factory=lambda: list[str]())


class Converter(Protocol):
    """Interface that all format converters implement."""

    def convert(self, path: Path) -> ConversionResult: ...

    def supported_extensions(self) -> set[str]: ...
