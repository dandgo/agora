"""Encoding detection: UTF-8 first, charset-normalizer fallback."""

from __future__ import annotations

from pathlib import Path

from charset_normalizer import from_bytes

from agora.errors import PermanentError

__all__ = ["read_text"]


def read_text(path: Path) -> str:
    """Read a text file, trying UTF-8 then charset-normalizer fallback.

    Raises:
        PermanentError: If the encoding cannot be detected.
    """
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass

    result = from_bytes(raw).best()
    if result is None:
        msg = f"rejected: undetectable encoding for {path}"
        raise PermanentError(msg)
    return str(result)
