"""Integration tests for agora.state concurrent access (S02)."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

import pytest

from agora.state import (
    get_connection,
    init_db,
    insert_file,
    transition_failed_to_pending,
    transition_pending_to_processing,
    transition_processing_to_done,
    transition_processing_to_failed,
    check_db_integrity,
    recover_stale_processing,
)


class TestConcurrentAccess:
    """I01: Concurrent reads during writes produce zero SQLITE_BUSY errors."""

    def test_concurrent_reads_during_write(
        self, state_db_wal: tuple[Path, sqlite3.Connection]
    ) -> None:
        db_path, writer = state_db_wal
        errors: list[str] = []
        barrier = threading.Barrier(6)  # 1 writer + 5 readers

        # Seed some data
        for i in range(20):
            insert_file(writer, f"raw/file{i}.txt", f"hash{i:04d}")

        def reader(tid: int) -> None:
            barrier.wait()
            try:
                with get_connection(db_path, read_only=True) as conn:
                    for _ in range(50):
                        conn.execute("SELECT * FROM files").fetchall()
                        conn.execute(
                            "SELECT COUNT(*) FROM files WHERE status = 'pending'"
                        ).fetchone()
            except sqlite3.OperationalError as exc:
                errors.append(f"reader-{tid}: {exc}")

        def writer_task() -> None:
            barrier.wait()
            try:
                for i in range(20, 70):
                    insert_file(writer, f"raw/write{i}.txt", f"whash{i:04d}")
            except sqlite3.OperationalError as exc:
                errors.append(f"writer: {exc}")

        threads = [threading.Thread(target=reader, args=(i,)) for i in range(5)]
        threads.append(threading.Thread(target=writer_task))
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        assert errors == [], f"SQLITE_BUSY or other errors: {errors}"


class TestFullStateMachineLifecycle:
    """I02: Complete state cycle through all transitions."""

    def test_full_lifecycle(self, state_db_wal: tuple[Path, sqlite3.Connection]) -> None:
        _, conn = state_db_wal
        fid = insert_file(conn, "raw/lifecycle.txt", "lchash")
        row = conn.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()
        assert row["status"] == "pending"

        transition_pending_to_processing(conn, fid)
        row = conn.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()
        assert row["status"] == "processing"

        transition_processing_to_done(conn, fid)
        row = conn.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()
        assert row["status"] == "done"

        # done -> pending (hash mismatch)
        from agora.state import transition_done_to_pending

        transition_done_to_pending(conn, fid, new_hash="newhash")
        row = conn.execute("SELECT status, sha256 FROM files WHERE id = ?", (fid,)).fetchone()
        assert row["status"] == "pending"
        assert row["sha256"] == "newhash"

        # pending -> processing -> failed
        transition_pending_to_processing(conn, fid)
        transition_processing_to_failed(conn, fid, "some error")
        row = conn.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()
        assert row["status"] == "failed"

        # failed -> pending
        transition_failed_to_pending(conn, fid)
        row = conn.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()
        assert row["status"] == "pending"


class TestWalFilesCreated:
    """I03: WAL ancillary files exist after first write."""

    def test_wal_files_exist(self, state_db_wal: tuple[Path, sqlite3.Connection]) -> None:
        db_path, conn = state_db_wal
        insert_file(conn, "raw/wal_test.txt", "walhash")
        assert db_path.exists()
        assert db_path.with_suffix(".db-wal").exists()
        assert db_path.with_suffix(".db-shm").exists()


class TestStartupRecoverySequence:
    """I04: Integrity check + stale processing recovery."""

    def test_startup_recovery(self, state_db_wal: tuple[Path, sqlite3.Connection]) -> None:
        _, conn = state_db_wal
        with conn:
            conn.execute(
                "INSERT INTO files (path, sha256, status) "
                "VALUES ('stale1.txt', 'h1', 'processing')"
            )
            conn.execute(
                "INSERT INTO files (path, sha256, status) "
                "VALUES ('stale2.txt', 'h2', 'processing')"
            )

        # Startup sequence
        check_db_integrity(conn)
        paths = recover_stale_processing(conn)
        assert sorted(paths) == ["stale1.txt", "stale2.txt"]
        count = conn.execute("SELECT COUNT(*) FROM files WHERE status = 'processing'").fetchone()[
            0
        ]
        assert count == 0


class TestForeignKeyCascadeIntegration:
    """I05: Cascade delete from files to metrics and file_articles."""

    def test_cascade_deletes_metrics_and_articles(
        self, state_db_wal: tuple[Path, sqlite3.Connection]
    ) -> None:
        _, conn = state_db_wal
        fid = insert_file(conn, "raw/cascade.txt", "chash")
        with conn:
            conn.execute(
                "INSERT INTO metrics (file_id, tokens_input) VALUES (?, 500)",
                (fid,),
            )
            conn.execute(
                "INSERT INTO file_articles (file_id, article_path) VALUES (?, ?)",
                (fid, "concepts/cascade.md"),
            )

        assert conn.execute("SELECT COUNT(*) FROM metrics").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM file_articles").fetchone()[0] == 1

        with conn:
            conn.execute("DELETE FROM files WHERE id = ?", (fid,))

        assert conn.execute("SELECT COUNT(*) FROM metrics").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM file_articles").fetchone()[0] == 0
