from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from agora.util import atomic_write


class TestAtomicWrite:
    def test_creates_target(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"
        atomic_write(target, "hello")
        assert target.read_text() == "hello"

    def test_no_temp_left_on_success(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"
        atomic_write(target, "hello")
        temps = list(tmp_path.glob("*.tmp"))
        assert temps == []

    def test_overwrites_existing(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"
        target.write_text("v1")
        atomic_write(target, "v2")
        assert target.read_text() == "v2"

    def test_cleans_up_on_failure(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"
        target.write_text("original")

        with (
            patch("agora.util.os.fsync", side_effect=OSError("disk full")),
            pytest.raises(OSError, match="disk full"),
        ):
            atomic_write(target, "new content")

        # Original is untouched
        assert target.read_text() == "original"
        # No temp files left
        assert list(tmp_path.glob("*.tmp")) == []

    def test_temp_in_same_dir(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"

        def fake_replace(src: str, dst: str) -> None:
            Path(src).rename(dst)

        with patch("agora.util.os.replace") as mock_replace:
            mock_replace.side_effect = fake_replace
            atomic_write(target, "hello")
            args = mock_replace.call_args[0]
            assert Path(args[0]).parent == tmp_path

    def test_utf8_roundtrip(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"
        content = "Hello \u00e9\u00e8\u00ea \u4e16\u754c \U0001f30d"
        atomic_write(target, content)
        assert target.read_text(encoding="utf-8") == content

    def test_temp_file_naming(self, tmp_path: Path) -> None:
        target = tmp_path / "myfile.md"

        created_temps: list[str] = []
        original_mkstemp = __import__("tempfile").mkstemp

        def capture_mkstemp(**kwargs):  # type: ignore[no-untyped-def]
            fd, path = original_mkstemp(**kwargs)
            created_temps.append(path)
            return fd, path

        with patch("agora.util.tempfile.mkstemp", side_effect=capture_mkstemp):
            atomic_write(target, "test")

        assert len(created_temps) == 1
        name = Path(created_temps[0]).name
        assert name.startswith(".myfile.md.")
        assert name.endswith(".tmp")
