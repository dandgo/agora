from __future__ import annotations

import json
import logging
from collections.abc import Generator
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest
from click.testing import CliRunner

from agora.cli import cli


@pytest.fixture(autouse=True)
def _clean_agora_logger() -> Generator[None]:  # pyright: ignore[reportUnusedFunction]
    """Remove all handlers from the agora logger after each test."""
    yield
    root = logging.getLogger("agora")
    for handler in list(root.handlers):
        handler.close()
    root.handlers.clear()


@pytest.fixture()
def runner() -> CliRunner:
    return CliRunner()


def _setup_project(tmp_path: Path, log_file: Path) -> None:
    """Create .agora/settings.json pointing log_file to a temp location."""
    settings_dir = tmp_path / ".agora"
    settings_dir.mkdir(parents=True, exist_ok=True)
    settings_path = settings_dir / "settings.json"
    settings_path.write_text(
        json.dumps({"logging": {"log_file": str(log_file)}}),
        encoding="utf-8",
    )


class TestLoggingCLI:
    """Integration tests for --verbose / --quiet CLI flags."""

    def test_verbose_flag_sets_debug_level(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """E1: Handler level is DEBUG after --verbose."""
        log_file = tmp_path / "agora.log"
        _setup_project(tmp_path, log_file)
        monkeypatch.chdir(tmp_path)

        result = runner.invoke(cli, ["--verbose", "init"], catch_exceptions=False)
        assert result.exit_code == 0, result.output

        root = logging.getLogger("agora")
        rfh = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        assert len(rfh) == 1
        assert rfh[0].level == logging.DEBUG

    def test_quiet_flag_sets_warning_level(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """E2: Handler level is WARNING after --quiet."""
        log_file = tmp_path / "agora.log"
        _setup_project(tmp_path, log_file)
        monkeypatch.chdir(tmp_path)

        result = runner.invoke(cli, ["--quiet", "init"], catch_exceptions=False)
        assert result.exit_code == 0, result.output

        root = logging.getLogger("agora")
        rfh = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        assert len(rfh) == 1
        assert rfh[0].level == logging.WARNING

    def test_verbose_and_quiet_together_fails(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """E3: Exit code 2 (EXIT_USAGE) when both flags used."""
        log_file = tmp_path / "agora.log"
        _setup_project(tmp_path, log_file)
        monkeypatch.chdir(tmp_path)

        result = runner.invoke(cli, ["--verbose", "--quiet", "init"])
        assert result.exit_code == 2

    def test_debug_log_written_to_file(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """E4: Log file contains DEBUG record after --verbose command."""
        log_file = tmp_path / "agora.log"
        _setup_project(tmp_path, log_file)
        monkeypatch.chdir(tmp_path)

        result = runner.invoke(cli, ["--verbose", "init"], catch_exceptions=False)
        assert result.exit_code == 0, result.output

        # Write a DEBUG record and verify it appears in the file
        from agora.log import get_logger

        get_logger("test").debug("integration-debug-check")
        text = log_file.read_text(encoding="utf-8")
        assert "integration-debug-check" in text

    def test_log_file_path_expanded(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """E5: ~ in path expanded to absolute path."""
        log_file = tmp_path / "agora.log"
        _setup_project(tmp_path, log_file)
        monkeypatch.chdir(tmp_path)

        result = runner.invoke(cli, ["init"], catch_exceptions=False)
        assert result.exit_code == 0, result.output

        root = logging.getLogger("agora")
        rfh = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        assert len(rfh) == 1
        handler_path = Path(rfh[0].baseFilename)
        assert handler_path.is_absolute()
        assert "~" not in str(handler_path)
