from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout

from agora.errors import LockTimeoutError

__all__ = ["acquire_lock"]


@contextmanager
def acquire_lock(lock_path: Path, timeout: float) -> Generator[None]:
    """Acquire an advisory file lock; release on exit.

    Uses ``filelock.FileLock`` for cross-platform advisory locking.
    On timeout, raises :class:`~agora.errors.LockTimeoutError` with a
    human-readable message.
    """
    lock = FileLock(lock_path, timeout=timeout)
    try:
        lock.acquire()
    except Timeout as exc:
        raise LockTimeoutError(
            f"Could not acquire lock at {lock_path} within {timeout}s. "
            "Another agora process may be running. Try 'agora stop' or wait."
        ) from exc
    try:
        yield
    finally:
        lock.release()
