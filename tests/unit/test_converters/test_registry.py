"""Tests for converter registry."""

from __future__ import annotations

from agora.converters.base import ConversionResult
from agora.converters.registry import CONVERTER_REGISTRY, get_converter


class TestRegistry:
    def test_case_insensitive(self) -> None:
        """U25: .PDF and .pdf return same instance."""
        assert get_converter(".PDF") is get_converter(".pdf")

    def test_unknown_returns_none(self) -> None:
        """U26: Unknown extension returns None."""
        assert get_converter(".xyz") is None

    def test_all_converters_implement_protocol(self) -> None:
        """U31: All return non-empty set from supported_extensions()."""
        for ext, conv in CONVERTER_REGISTRY.items():
            exts = conv.supported_extensions()
            assert isinstance(exts, set)
            assert len(exts) > 0
            assert ext in exts

    def test_conversion_result_is_slots_dataclass(self) -> None:
        """U30: ConversionResult has __slots__."""
        assert hasattr(ConversionResult, "__slots__")
