"""File validation and allowlist enforcement (NFR-12)."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from agora.converters.registry import CONVERTER_REGISTRY
from agora.errors import PermanentError

__all__ = ["validate_file"]

log = logging.getLogger(__name__)

_EXECUTABLE_EXTENSIONS = frozenset({".exe", ".bat", ".cmd", ".ps1", ".sh", ".com", ".msi", ".scr"})


def validate_file(path: Path, *, max_file_size_mb: int = 50) -> None:
    """Validate a file before conversion.

    Checks are applied in order:
    1. Empty file
    2. Oversized file
    3. Unsupported extension
    4. Executable bit / dangerous extension
    5. Double extension hiding executables

    Raises:
        PermanentError: If the file fails any check.
    """
    # 1. Empty file
    size = path.stat().st_size
    if size == 0:
        log.warning("Rejected empty file: %s", path)
        msg = "rejected: empty file"
        raise PermanentError(msg)

    # 2. Oversized file
    max_bytes = max_file_size_mb * 1024 * 1024
    if size > max_bytes:
        log.warning("Rejected oversized file (%d bytes): %s", size, path)
        msg = "rejected: exceeds size limit"
        raise PermanentError(msg)

    # 3. Double extension (e.g., file.pdf.exe) — check before extension lookup
    suffixes = [s.lower() for s in Path(path.name).suffixes]
    if len(suffixes) > 1 and any(s in _EXECUTABLE_EXTENSIONS for s in suffixes):
        log.warning("Rejected double extension: %s", path)
        msg = "rejected: double extension"
        raise PermanentError(msg)

    # 4. Unsupported extension
    ext = path.suffix.lower()
    if ext not in CONVERTER_REGISTRY:
        log.warning("Rejected unsupported extension '%s': %s", ext, path)
        msg = "rejected: unsupported extension"
        raise PermanentError(msg)

    # 5. Executable check
    if sys.platform == "win32":
        if ext in _EXECUTABLE_EXTENSIONS:
            log.warning("Rejected Windows executable extension: %s", path)
            msg = "rejected: executable"
            raise PermanentError(msg)
    elif os.access(path, os.X_OK):
        log.warning("Rejected file with executable bit: %s", path)
        msg = "rejected: executable"
        raise PermanentError(msg)
