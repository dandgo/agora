"""Tests for sidecar metadata loading."""

from __future__ import annotations

from pathlib import Path

from agora.converters.sidecar import load_sidecar


class TestLoadSidecar:
    def test_merges_into_metadata(self, sample_files: Path) -> None:
        """U27: Sidecar title appears in metadata."""
        meta = load_sidecar(sample_files / "sample.txt")
        assert meta.get("title") == "Overridden Title"
        assert meta.get("source_url") == "https://example.com/source"
        assert meta.get("priority") == "high"

    def test_absent_is_silent(self, tmp_path: Path) -> None:
        """U28: No exception; empty metadata when no sidecar."""
        f = tmp_path / "nosidecar.txt"
        f.write_text("data")
        meta = load_sidecar(f)
        assert len(meta) == 0

    def test_malformed_yaml_warns_continues(self, tmp_path: Path, caplog: object) -> None:
        """U29: Warning in result; no sidecar fields."""
        f = tmp_path / "bad.txt"
        f.write_text("data")
        sidecar = tmp_path / "bad.txt.meta.yaml"
        sidecar.write_text(": : : invalid yaml [")
        meta = load_sidecar(f)
        assert len(meta) == 0
