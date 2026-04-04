"""Tests for Tier 1 converters (native formats)."""

from __future__ import annotations

from pathlib import Path

from agora.converters.tier1 import HTMLConverter, MarkdownConverter, PlainTextConverter


class TestMarkdownConverter:
    def test_strips_frontmatter(self, sample_files: Path) -> None:
        """U1: Content is body only; metadata['title'] extracted."""
        result = MarkdownConverter().convert(sample_files / "sample.md")
        assert "---" not in result.content
        assert result.metadata.get("title") == "Sample Article"
        assert "# Sample Article" in result.content

    def test_no_frontmatter(self, tmp_path: Path) -> None:
        """U2: Content unchanged when no frontmatter."""
        f = tmp_path / "plain.md"
        f.write_text("# Just a heading\n\nSome text.")
        result = MarkdownConverter().convert(f)
        assert result.content == "# Just a heading\n\nSome text."


class TestPlainTextConverter:
    def test_wraps_in_section(self, sample_files: Path) -> None:
        """U3: Content wrapped in markdown heading."""
        result = PlainTextConverter().convert(sample_files / "sample.txt")
        assert result.content.startswith("# Sample")
        assert "plain text file" in result.content
        assert result.metadata.get("title") == "Sample"


class TestHTMLConverter:
    def test_strips_tags(self, sample_files: Path) -> None:
        """U4: No raw HTML tags in output."""
        result = HTMLConverter().convert(sample_files / "sample.html")
        assert "<h1>" not in result.content
        assert "<p>" not in result.content

    def test_preserves_heading_structure(self, sample_files: Path) -> None:
        """U5: h1 -> #, h2 -> ##."""
        result = HTMLConverter().convert(sample_files / "sample.html")
        assert "# Main Heading" in result.content
        assert "## Sub Heading" in result.content
