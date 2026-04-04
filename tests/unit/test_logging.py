from __future__ import annotations

import logging
import re
from collections.abc import Generator
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

import pytest

from agora.config import LoggingConfig
from agora.errors import ConfigError
from agora.log import configure_logging, get_logger


@pytest.fixture(autouse=True)
def _clean_agora_logger() -> Generator[None]:  # pyright: ignore[reportUnusedFunction]
    """Remove all handlers from the agora logger after each test."""
    yield
    root = logging.getLogger("agora")
    for handler in list(root.handlers):
        handler.close()
    root.handlers.clear()


def _make_config(tmp_path: Path, **overrides: object) -> LoggingConfig:
    defaults: dict[str, object] = {
        "level": "INFO",
        "max_size_mb": 50,
        "rotation_count": 3,
        "log_file": tmp_path / "agora.log",
    }
    defaults.update(overrides)
    return LoggingConfig(**defaults)  # type: ignore[arg-type]


class TestConfigureLogging:
    """Unit tests for configure_logging()."""

    def test_file_handler_created(self, tmp_path: Path) -> None:
        """U1: RotatingFileHandler attached; file exists."""
        cfg = _make_config(tmp_path)
        configure_logging(cfg)

        root = logging.getLogger("agora")
        rfh = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        assert len(rfh) == 1
        assert cfg.log_file.exists()

    def test_log_record_format_fields(self, tmp_path: Path) -> None:
        """U2: Log line matches expected format."""
        cfg = _make_config(tmp_path)
        configure_logging(cfg)

        logger = get_logger("test")
        logger.info("hello")

        text = cfg.log_file.read_text(encoding="utf-8")
        assert re.search(r"\d{4}-\d{2}-\d{2}.*INFO.*agora\.test.*hello", text)

    def test_level_filtering_info_drops_debug(self, tmp_path: Path) -> None:
        """U3: debug() not written when level=INFO."""
        cfg = _make_config(tmp_path, level="INFO")
        configure_logging(cfg)

        get_logger("test").debug("hidden")

        text = cfg.log_file.read_text(encoding="utf-8")
        assert "hidden" not in text

    def test_level_filtering_debug_passes(self, tmp_path: Path) -> None:
        """U4: debug() written when level=DEBUG."""
        cfg = _make_config(tmp_path, level="DEBUG")
        configure_logging(cfg)

        get_logger("test").debug("visible")

        text = cfg.log_file.read_text(encoding="utf-8")
        assert "visible" in text

    def test_invalid_level_raises_config_error(self, tmp_path: Path) -> None:
        """U5: ConfigError raised for unrecognised level."""
        cfg = _make_config(tmp_path, level="BANANA")
        with pytest.raises(ConfigError, match="BANANA"):
            configure_logging(cfg)

    def test_foreground_false_no_stream_handler(self, tmp_path: Path) -> None:
        """U6: No StreamHandler when foreground=False."""
        cfg = _make_config(tmp_path)
        configure_logging(cfg, foreground=False)

        root = logging.getLogger("agora")
        stream_handlers: list[logging.StreamHandler[Any]] = [
            h
            for h in root.handlers
            if isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler)
        ]
        assert len(stream_handlers) == 0

    def test_foreground_true_adds_stream_handler(self, tmp_path: Path) -> None:
        """U7: One StreamHandler and one RotatingFileHandler when foreground=True."""
        cfg = _make_config(tmp_path)
        configure_logging(cfg, foreground=True)

        root = logging.getLogger("agora")
        rfh = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        sh: list[logging.StreamHandler[Any]] = [
            h
            for h in root.handlers
            if isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler)
        ]
        assert len(rfh) == 1
        assert len(sh) == 1

    def test_foreground_true_emits_to_stdout(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """U8: capsys captures logged message on stdout."""
        cfg = _make_config(tmp_path)
        configure_logging(cfg, foreground=True)

        get_logger("test").info("stdout-check")

        captured = capsys.readouterr()
        assert "stdout-check" in captured.out

    def test_rotation_trigger(self, tmp_path: Path) -> None:
        """U9: Rotation backup .1 file exists after overflow."""
        # Use raw bytes limit to trigger rotation quickly
        cfg_small = LoggingConfig(
            level="INFO",
            max_size_mb=0,
            rotation_count=3,
            log_file=tmp_path / "agora.log",
        )
        # Manually configure with tiny maxBytes
        root = logging.getLogger("agora")
        root.handlers.clear()
        root.setLevel(logging.DEBUG)

        handler = RotatingFileHandler(
            cfg_small.log_file,
            maxBytes=100,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(message)s"))
        root.addHandler(handler)

        logger = get_logger("test")
        for i in range(50):
            logger.info("x" * 50 + str(i))

        backup = tmp_path / "agora.log.1"
        assert backup.exists()

    def test_idempotent_no_duplicate_handlers(self, tmp_path: Path) -> None:
        """U10: One RotatingFileHandler after two configure_logging() calls."""
        cfg = _make_config(tmp_path)
        configure_logging(cfg)
        configure_logging(cfg)

        root = logging.getLogger("agora")
        rfh = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        assert len(rfh) == 1

    def test_get_logger_name_prefix(self) -> None:
        """U11: get_logger("converters").name == "agora.converters"."""
        logger = get_logger("converters")
        assert logger.name == "agora.converters"

    def test_parent_dir_created(self, tmp_path: Path) -> None:
        """U12: configure_logging() creates missing parent directories."""
        log_file = tmp_path / "deep" / "nested" / "agora.log"
        cfg = _make_config(tmp_path, log_file=log_file)
        configure_logging(cfg)

        assert log_file.parent.exists()

    def test_max_bytes_computed(self, tmp_path: Path) -> None:
        """U13: Handler maxBytes == max_size_mb * 1024 * 1024."""
        cfg = _make_config(tmp_path, max_size_mb=10)
        configure_logging(cfg)

        root = logging.getLogger("agora")
        rfh = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        assert rfh[0].maxBytes == 10 * 1024 * 1024

    def test_backup_count(self, tmp_path: Path) -> None:
        """U14: Handler backupCount matches rotation_count."""
        cfg = _make_config(tmp_path, rotation_count=5)
        configure_logging(cfg)

        root = logging.getLogger("agora")
        rfh = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        assert rfh[0].backupCount == 5


class TestModuleExports:
    """Verify __all__ exports."""

    def test_module_all_exports(self) -> None:
        import agora.log

        assert "configure_logging" in agora.log.__all__
        assert "get_logger" in agora.log.__all__
