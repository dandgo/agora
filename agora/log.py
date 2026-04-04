"""Unified logging subsystem for Agora.

Named ``log`` (not ``logging``) to avoid shadowing the stdlib module.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from agora.config import LoggingConfig
from agora.errors import ConfigError

__all__ = [
    "configure_logging",
    "get_logger",
]

_LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s — %(message)s"

_VALID_LEVELS: frozenset[str] = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


def configure_logging(config: LoggingConfig, *, foreground: bool = False) -> None:
    """Install handlers on the ``agora`` root logger.

    Idempotent — calling twice replaces handlers rather than duplicating them.
    """
    level_upper = config.level.upper()
    if level_upper not in _VALID_LEVELS:
        raise ConfigError(
            f"Invalid log level {config.level!r}; expected one of {sorted(_VALID_LEVELS)}"
        )

    numeric_level: int = getattr(logging, level_upper)

    log_path = config.log_file.expanduser()
    log_path.parent.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger("agora")
    root.handlers.clear()
    root.setLevel(logging.DEBUG)

    formatter = logging.Formatter(_LOG_FORMAT)

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=config.max_size_mb * 1024 * 1024,
        backupCount=config.rotation_count,
        encoding="utf-8",
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    if foreground:
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setLevel(numeric_level)
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the ``agora`` hierarchy."""
    return logging.getLogger(f"agora.{name}")
