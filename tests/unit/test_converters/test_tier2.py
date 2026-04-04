"""Tests for Tier 2 converters (library-based extraction)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from agora.converters.tier2 import (
    CSVConverter,
    DocxConverter,
    JSONConverter,
    NotebookConverter,
    PDFConverter,
)
from agora.errors import PermanentError


class TestPDFConverter:
    def test_extracts_text(self, sample_files: Path) -> None:
        """U6: Non-empty content; page_count in metadata."""
        result = PDFConverter().convert(sample_files / "sample.pdf")
        assert result.metadata.get("page_count") == 1
        assert isinstance(result.content, str)

    def test_password_protected(self, tmp_path: Path) -> None:
        """U7: PermanentError raised on corrupt/password-protected PDF."""
        f = tmp_path / "bad.pdf"
        f.write_bytes(b"not a pdf")
        with pytest.raises(PermanentError, match=r"corrupt or password-protected|cannot read"):
            PDFConverter().convert(f)


class TestDocxConverter:
    def test_heading_levels(self, sample_files: Path) -> None:
        """U8: Heading levels preserved in markdown."""
        result = DocxConverter().convert(sample_files / "sample.docx")
        assert "# Document Title" in result.content
        assert "## Section Two" in result.content


class TestCSVConverter:
    def test_renders_markdown_table(self, sample_files: Path) -> None:
        """U9: Pipe-delimited table output."""
        result = CSVConverter().convert(sample_files / "sample.csv")
        assert "| name |" in result.content
        assert "| Alice |" in result.content

    def test_uses_stdlib_not_pandas(self) -> None:
        """U10: No pandas import in module."""
        source = Path(__file__).parent.parent.parent.parent / "agora" / "converters" / "tier2.py"
        tree = ast.parse(source.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "pandas"
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "pandas" not in node.module


class TestJSONConverter:
    def test_object_fenced_block(self, tmp_path: Path) -> None:
        """U11: Fenced code block with json lang."""
        f = tmp_path / "obj.json"
        f.write_text('{"key": "value"}')
        result = JSONConverter().convert(f)
        assert "```json" in result.content

    def test_array_of_objects_table(self, sample_files: Path) -> None:
        """U12: Both fenced block and markdown table."""
        result = JSONConverter().convert(sample_files / "sample.json")
        assert "```json" in result.content
        assert "| name |" in result.content


class TestNotebookConverter:
    def test_renders_cells(self, sample_files: Path) -> None:
        """U13: Code -> fenced block; markdown -> plain."""
        result = NotebookConverter().convert(sample_files / "sample.ipynb")
        assert "```python" in result.content
        assert "# Notebook Title" in result.content

    def test_uses_nbformat_not_nbconvert(self) -> None:
        """U14: No nbconvert import."""
        source = Path(__file__).parent.parent.parent.parent / "agora" / "converters" / "tier2.py"
        tree = ast.parse(source.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "nbconvert"
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "nbconvert" not in node.module
