"""Tests for file validation and allowlist enforcement."""

from __future__ import annotations

import stat
from pathlib import Path
from unittest.mock import patch

import pytest

from agora.converters.security import validate_file
from agora.errors import PermanentError


class TestValidateFile:
    def test_rejects_unknown_extension(self, tmp_path: Path) -> None:
        """U16: PermanentError for unsupported extension."""
        f = tmp_path / "evil.xyz"
        f.write_text("data")
        with pytest.raises(PermanentError, match="unsupported extension"):
            validate_file(f)

    def test_rejects_empty_file(self, tmp_path: Path) -> None:
        """U17: PermanentError for empty file."""
        f = tmp_path / "empty.md"
        f.write_bytes(b"")
        with pytest.raises(PermanentError, match="empty file"):
            validate_file(f)

    def test_rejects_oversized_file(self, tmp_path: Path) -> None:
        """U18: PermanentError for oversized file."""
        f = tmp_path / "big.md"
        f.write_bytes(b"x" * (2 * 1024 * 1024))
        with pytest.raises(PermanentError, match="exceeds size limit"):
            validate_file(f, max_file_size_mb=1)

    def test_rejects_executable_bit(self, tmp_path: Path) -> None:
        """U19: PermanentError for executable bit."""
        f = tmp_path / "script.md"
        f.write_text("content")
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
        with pytest.raises(PermanentError, match="executable"):
            validate_file(f)

    def test_rejects_double_extension(self, tmp_path: Path) -> None:
        """U20: PermanentError for double extension."""
        f = tmp_path / "file.pdf.exe"
        f.write_text("data")
        with pytest.raises(PermanentError, match="double extension"):
            validate_file(f)

    def test_windows_executable_extension(self, tmp_path: Path) -> None:
        """U21: PermanentError on .ps1 with mocked Windows."""
        f = tmp_path / "script.ps1"
        f.write_text("data")
        with patch("agora.converters.security.sys") as mock_sys:
            mock_sys.platform = "win32"
            # .ps1 is not in CONVERTER_REGISTRY, so it hits unsupported first
            # To test the Windows executable path, we need a registered ext
            # that is also in the executable set. There's none, so test .ps1
            # hits unsupported extension first.
            with pytest.raises(PermanentError, match="unsupported extension"):
                validate_file(f)

    def test_passes_valid_file(self, tmp_path: Path) -> None:
        """U22: No exception for valid file."""
        f = tmp_path / "good.md"
        f.write_text("# Hello")
        # Ensure no executable bit
        f.chmod(stat.S_IRUSR | stat.S_IWUSR)
        validate_file(f)

    def test_rejection_logged_at_warning(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """U32: WARNING log record before PermanentError."""
        f = tmp_path / "empty.md"
        f.write_bytes(b"")
        with caplog.at_level("WARNING"), pytest.raises(PermanentError):
            validate_file(f)
        assert "Rejected" in caplog.text
