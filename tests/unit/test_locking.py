from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from filelock import FileLock

from agora.errors import AgoraError, LockTimeoutError
from agora.locking import acquire_lock


class TestAcquireLock:
    """Unit tests for acquire_lock context manager."""

    def test_acquire_and_release(self, tmp_path: Path) -> None:
        """U1: Lock acquired inside block; released after exit."""
        lock_path = tmp_path / "test.lock"
        with acquire_lock(lock_path, timeout=5):
            # Lock should be held — a second FileLock with 0 timeout should fail
            probe = FileLock(lock_path, timeout=0)
            with pytest.raises(Exception):  # noqa: B017
                probe.acquire(poll_interval=0.01)
            probe.release()

        # After exit, second acquire should succeed immediately
        probe = FileLock(lock_path, timeout=0)
        probe.acquire()
        probe.release()

    def test_lock_file_path(self, tmp_path: Path) -> None:
        """U2: Lock file created at exact specified path."""
        lock_path = tmp_path / "agora.lock"
        with acquire_lock(lock_path, timeout=5):
            assert lock_path.exists()

    def test_timeout_raises_lock_timeout_error(self, tmp_path: Path) -> None:
        """U3: LockTimeoutError raised when lock held by another."""
        lock_path = tmp_path / "test.lock"
        blocker = FileLock(lock_path, timeout=0)
        blocker.acquire()
        try:
            with (
                pytest.raises(LockTimeoutError, match="Could not acquire lock"),
                acquire_lock(lock_path, timeout=0.1),
            ):
                pass  # pragma: no cover
        finally:
            blocker.release()

    def test_lock_timeout_error_is_agora_error(self) -> None:
        """U4: isinstance(exc, AgoraError) is True."""
        exc = LockTimeoutError("test")
        assert isinstance(exc, AgoraError)

    def test_release_on_exception(self, tmp_path: Path) -> None:
        """U5: Lock released even when exception raised inside block."""
        lock_path = tmp_path / "test.lock"
        with pytest.raises(RuntimeError, match="boom"), acquire_lock(lock_path, timeout=5):
            raise RuntimeError("boom")

        # Lock should be released — acquire succeeds immediately
        probe = FileLock(lock_path, timeout=0)
        probe.acquire()
        probe.release()

    def test_default_timeout_used(self, tmp_path: Path) -> None:
        """U6: FileLock created with the caller-supplied timeout."""
        lock_path = tmp_path / "test.lock"
        instances: list[object] = []
        original_acquire = FileLock.acquire

        def spy_acquire(self: FileLock, *args: object, **kwargs: object) -> object:
            instances.append(self)
            return original_acquire(self, *args, **kwargs)  # type: ignore[arg-type]

        with patch.object(FileLock, "acquire", spy_acquire), acquire_lock(lock_path, timeout=42):
            pass

        assert len(instances) == 1
        lock = instances[0]
        assert isinstance(lock, FileLock)
        assert lock.timeout == 42

    def test_module_all_exports(self) -> None:
        """U7: __all__ contains 'acquire_lock'."""
        import agora.locking

        assert hasattr(agora.locking, "__all__")
        assert "acquire_lock" in agora.locking.__all__

    def test_no_lock_file_leaks_on_timeout(self, tmp_path: Path) -> None:
        """U8: Failed acquire doesn't leave lock held."""
        lock_path = tmp_path / "test.lock"
        blocker = FileLock(lock_path, timeout=0)
        blocker.acquire()
        try:
            with pytest.raises(LockTimeoutError), acquire_lock(lock_path, timeout=0.1):
                pass  # pragma: no cover
        finally:
            blocker.release()

        # After the failed acquire + blocker release, lock should be free
        probe = FileLock(lock_path, timeout=0)
        probe.acquire()
        probe.release()
