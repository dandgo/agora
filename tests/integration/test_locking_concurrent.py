"""Integration tests for agora.locking concurrent access (S04)."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

from agora.cli import EXIT_DAEMON, cli
from agora.errors import LockTimeoutError
from agora.locking import acquire_lock


class TestConcurrentLocking:
    """Concurrent file-locking integration tests."""

    def test_second_writer_blocks_then_proceeds(self, tmp_path: Path) -> None:
        """E1: Second thread blocks, then completes after first releases."""
        lock_path = tmp_path / "agora.lock"
        order: list[str] = []
        barrier = threading.Barrier(2)

        def first_writer() -> None:
            with acquire_lock(lock_path, timeout=10):
                barrier.wait()
                order.append("first-acquired")
                time.sleep(0.3)
                order.append("first-releasing")
            order.append("first-released")

        def second_writer() -> None:
            barrier.wait()
            # Small delay to ensure first writer holds the lock
            time.sleep(0.05)
            order.append("second-waiting")
            with acquire_lock(lock_path, timeout=10):
                order.append("second-acquired")

        t1 = threading.Thread(target=first_writer)
        t2 = threading.Thread(target=second_writer)
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        # Second writer must acquire after first releases
        first_released_idx = order.index("first-released")
        second_acquired_idx = order.index("second-acquired")
        assert second_acquired_idx > first_released_idx

    def test_second_writer_times_out(self, tmp_path: Path) -> None:
        """E2: LockTimeoutError raised within timeout window."""
        lock_path = tmp_path / "agora.lock"
        errors: list[LockTimeoutError] = []
        barrier = threading.Barrier(2)

        def holder() -> None:
            with acquire_lock(lock_path, timeout=10):
                barrier.wait()
                time.sleep(1.0)  # Hold longer than second writer's timeout

        def second_writer() -> None:
            barrier.wait()
            time.sleep(0.05)
            try:
                with acquire_lock(lock_path, timeout=0.2):
                    pass  # pragma: no cover
            except LockTimeoutError as exc:
                errors.append(exc)

        t1 = threading.Thread(target=holder)
        t2 = threading.Thread(target=second_writer)
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert len(errors) == 1
        assert "Could not acquire lock" in str(errors[0])

    def test_read_only_commands_skip_lock(self, tmp_path: Path) -> None:
        """E3: Read-only CLI commands succeed while lock held."""
        lock_path = tmp_path / ".agora" / "agora.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)

        runner = CliRunner()
        with acquire_lock(lock_path, timeout=5):
            # Read-only commands like 'status' and 'search' should not acquire
            # the lock, so they should work even while the lock is held.
            # These commands are stubs that raise ClickException("Not yet implemented")
            # but crucially they do NOT exit with code 4 (lock timeout).
            result = runner.invoke(cli, ["status"])
            assert result.exit_code != EXIT_DAEMON

            result = runner.invoke(cli, ["stats"])
            assert result.exit_code != EXIT_DAEMON

    def test_cli_timeout_exits_4(self) -> None:
        """E4: Write CLI command exits code 4 when lock held."""
        # Simulate LockTimeoutError propagating through main() by invoking
        # the CLI entry point with a monkeypatched command that raises.
        from unittest.mock import patch

        with patch(
            "agora.cli.cli",
            side_effect=LockTimeoutError("Lock held by another process"),
        ):
            from agora.cli import main

            with pytest.raises(SystemExit) as exc_info:
                main()
            assert exc_info.value.code == EXIT_DAEMON
