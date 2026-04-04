"""Golden-file comparison tests for format converters."""

from __future__ import annotations

from pathlib import Path

import pytest

from agora.converters.registry import get_converter

FIXTURES = Path(__file__).parent.parent / "fixtures"

_GOLDEN_CASES = [
    ("sample.md", ".md"),
    ("sample.txt", ".txt"),
]


@pytest.mark.parametrize("filename,ext", _GOLDEN_CASES)
def test_golden_output(filename: str, ext: str) -> None:
    """Compare converter output against expected markdown files."""
    source = FIXTURES / filename
    expected_path = FIXTURES / f"{filename}.expected.md"
    assert expected_path.exists(), f"Missing golden file: {expected_path}"

    converter = get_converter(ext)
    assert converter is not None

    result = converter.convert(source)
    expected = expected_path.read_text().strip()
    assert result.content.strip() == expected
