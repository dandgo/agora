"""Tests for Tier 3 (Vision) converter."""

from __future__ import annotations

from pathlib import Path

from agora.converters.tier3 import VisionConverter


class TestVisionConverter:
    def test_placeholder(self, tmp_path: Path) -> None:
        """U15: Placeholder content; warning; no LLM call."""
        f = tmp_path / "image.png"
        f.write_bytes(b"\x89PNG\r\n\x1a\n")  # minimal PNG header
        result = VisionConverter().convert(f)
        assert "deferred" in result.content.lower()
        assert len(result.warnings) == 1
        assert "Phase 2" in result.warnings[0]
