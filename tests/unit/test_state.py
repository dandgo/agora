"""Unit tests for agora.state (S02 — SQLite State Layer)."""

from __future__ import annotations

import ast
import hashlib
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from agora.errors import PermanentError
from agora.state import (
    check_db_integrity,
    compute_file_hash,
    get_connection,
    init_db,
    insert_file,
    query_fts,
    reconcile_done_without_articles,
    recover_stale_processing,
    transition_done_to_pending,
    transition_failed_to_pending,
    transition_pending_to_processing,
    transition_processing_to_done,
    transition_processing_to_failed,
)


# -----------------------------------------------------------------------
# Connection factory
# -----------------------------------------------------------------------


class TestGetConnection:
    """Tests for get_connection() context manager."""

    def test_yields_and_closes(self, tmp_path: Path) -> None:
        """U01: Connection usable inside block; closed after exit."""
        db = tmp_path / "test.db"
        with get_connection(db) as conn:
            conn.execute("SELECT 1")
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_closes_on_exception(self, tmp_path: Path) -> None:
        """U02: Connection closed even when exception raised inside block."""
        db = tmp_path / "test.db"
        with pytest.raises(RuntimeError), get_connection(db) as conn:
            raise RuntimeError("boom")
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_journal_mode_wal(self, state_db: sqlite3.Connection) -> None:
        """U03: journal_mode is WAL."""
        mode = state_db.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode == "wal"

    def test_pragma_synchronous(self, state_db: sqlite3.Connection) -> None:
        """U04: synchronous is NORMAL (1)."""
        val = state_db.execute("PRAGMA synchronous").fetchone()[0]
        assert val == 1

    def test_pragma_busy_timeout(self, state_db: sqlite3.Connection) -> None:
        """U05: busy_timeout is 5000."""
        val = state_db.execute("PRAGMA busy_timeout").fetchone()[0]
        assert val == 5000

    def test_pragma_foreign_keys(self, state_db: sqlite3.Connection) -> None:
        """U06: foreign_keys is ON (1)."""
        val = state_db.execute("PRAGMA foreign_keys").fetchone()[0]
        assert val == 1

    def test_pragma_temp_store(self, state_db: sqlite3.Connection) -> None:
        """U07: temp_store is MEMORY (2)."""
        val = state_db.execute("PRAGMA temp_store").fetchone()[0]
        assert val == 2

    def test_row_factory_is_sqlite_row(self, state_db: sqlite3.Connection) -> None:
        """U08: Row factory allows dict-like access."""
        with state_db:
            state_db.execute("INSERT INTO files (path, sha256) VALUES ('a.txt', 'abc')")
        row = state_db.execute("SELECT path FROM files WHERE path = 'a.txt'").fetchone()
        assert row["path"] == "a.txt"

    def test_read_only_rejects_writes(self, tmp_path: Path) -> None:
        """U09: Read-only connection rejects INSERT."""
        db = tmp_path / "ro.db"
        with get_connection(db) as conn:
            init_db(conn)
        with get_connection(db, read_only=True) as ro:
            with pytest.raises(sqlite3.OperationalError):
                ro.execute("INSERT INTO _meta (key, value) VALUES ('x', 'y')")


# -----------------------------------------------------------------------
# Schema initialisation
# -----------------------------------------------------------------------


class TestInitDb:
    """Tests for init_db()."""

    def test_creates_all_tables(self, state_db: sqlite3.Connection) -> None:
        """U10: All five regular tables exist."""
        rows = state_db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' AND name NOT LIKE 'search_fts%' "
            "ORDER BY name"
        ).fetchall()
        names = sorted(r["name"] for r in rows)
        assert names == ["_meta", "budgets", "file_articles", "files", "metrics"]

    def test_creates_fts_table(self, state_db: sqlite3.Connection) -> None:
        """U11: FTS5 virtual table exists."""
        rows = state_db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'search_fts'"
        ).fetchall()
        assert len(rows) == 1

    def test_creates_all_indexes(self, state_db: sqlite3.Connection) -> None:
        """U12: All four indexes present."""
        rows = state_db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' "
            "AND name LIKE 'idx_%' ORDER BY name"
        ).fetchall()
        names = sorted(r["name"] for r in rows)
        assert names == [
            "idx_budgets_scope_window",
            "idx_files_sha256",
            "idx_files_status",
            "idx_metrics_file_id",
        ]

    def test_sets_schema_version(self, state_db: sqlite3.Connection) -> None:
        """U13: _meta has schema_version='1'."""
        row = state_db.execute("SELECT value FROM _meta WHERE key = 'schema_version'").fetchone()
        assert row["value"] == "1"

    def test_idempotent(self, state_db: sqlite3.Connection) -> None:
        """U14: Double call doesn't raise; single schema_version row."""
        init_db(state_db)
        rows = state_db.execute(
            "SELECT COUNT(*) AS cnt FROM _meta WHERE key = 'schema_version'"
        ).fetchone()
        assert rows["cnt"] == 1

    def test_files_table_columns(self, state_db: sqlite3.Connection) -> None:
        """U15: Exact column names match spec."""
        info = state_db.execute("PRAGMA table_info(files)").fetchall()
        cols = [r["name"] for r in info]
        assert cols == [
            "id",
            "path",
            "sha256",
            "status",
            "error",
            "retries",
            "retry_after",
            "created_at",
            "updated_at",
        ]

    def test_files_status_default_pending(self, state_db: sqlite3.Connection) -> None:
        """U16: Insert without status defaults to 'pending'."""
        with state_db:
            state_db.execute("INSERT INTO files (path, sha256) VALUES ('x.txt', 'abc123')")
        row = state_db.execute("SELECT status FROM files WHERE path = 'x.txt'").fetchone()
        assert row["status"] == "pending"

    def test_foreign_key_cascade_delete(self, state_db: sqlite3.Connection) -> None:
        """U17: Deleting files row cascades to metrics."""
        with state_db:
            state_db.execute("INSERT INTO files (path, sha256) VALUES ('f.txt', 'aaa')")
        fid = state_db.execute("SELECT id FROM files WHERE path = 'f.txt'").fetchone()["id"]
        with state_db:
            state_db.execute("INSERT INTO metrics (file_id, tokens_input) VALUES (?, 100)", (fid,))
        assert state_db.execute("SELECT COUNT(*) FROM metrics").fetchone()[0] == 1
        with state_db:
            state_db.execute("DELETE FROM files WHERE id = ?", (fid,))
        assert state_db.execute("SELECT COUNT(*) FROM metrics").fetchone()[0] == 0

    def test_budgets_unique_constraint(self, state_db: sqlite3.Connection) -> None:
        """U18: Duplicate (scope, window_start) raises IntegrityError."""
        with state_db:
            state_db.execute(
                "INSERT INTO budgets (scope, window_start) VALUES ('daily', '2025-01-01')"
            )
        with pytest.raises(sqlite3.IntegrityError), state_db:
            state_db.execute(
                "INSERT INTO budgets (scope, window_start) VALUES ('daily', '2025-01-01')"
            )


# -----------------------------------------------------------------------
# File hash utility
# -----------------------------------------------------------------------


class TestComputeFileHash:
    """Tests for compute_file_hash()."""

    def test_returns_hex_digest(self, tmp_path: Path) -> None:
        """U19: Known hash of b'hello' matches."""
        f = tmp_path / "hello.txt"
        f.write_bytes(b"hello")
        expected = hashlib.sha256(b"hello").hexdigest()
        assert compute_file_hash(f) == expected

    def test_large_file(self, tmp_path: Path) -> None:
        """U20: 200 KB file hashes correctly across multiple chunks."""
        f = tmp_path / "large.bin"
        data = b"x" * 200_000
        f.write_bytes(data)
        expected = hashlib.sha256(data).hexdigest()
        assert compute_file_hash(f) == expected

    def test_empty_file(self, tmp_path: Path) -> None:
        """U21: Returns SHA-256 of empty string."""
        f = tmp_path / "empty"
        f.write_bytes(b"")
        expected = hashlib.sha256(b"").hexdigest()
        assert compute_file_hash(f) == expected

    def test_pathlib_path(self, tmp_path: Path) -> None:
        """U22: Accepts pathlib.Path without error."""
        f = tmp_path / "plib.txt"
        f.write_bytes(b"data")
        result = compute_file_hash(f)
        assert isinstance(result, str) and len(result) == 64


# -----------------------------------------------------------------------
# State transitions
# -----------------------------------------------------------------------


class TestStateTransitions:
    """Tests for state transition helpers."""

    @pytest.fixture()
    def _pending_file(self, state_db: sqlite3.Connection) -> int:
        with state_db:
            state_db.execute("INSERT INTO files (path, sha256) VALUES ('t.txt', 'hash1')")
        return state_db.execute("SELECT id FROM files").fetchone()["id"]

    def test_pending_to_processing(self, state_db: sqlite3.Connection, _pending_file: int) -> None:
        """U23: pending -> processing."""
        transition_pending_to_processing(state_db, _pending_file)
        row = state_db.execute(
            "SELECT status FROM files WHERE id = ?", (_pending_file,)
        ).fetchone()
        assert row["status"] == "processing"

    def test_processing_to_done(self, state_db: sqlite3.Connection, _pending_file: int) -> None:
        """U24: processing -> done."""
        transition_pending_to_processing(state_db, _pending_file)
        transition_processing_to_done(state_db, _pending_file)
        row = state_db.execute(
            "SELECT status FROM files WHERE id = ?", (_pending_file,)
        ).fetchone()
        assert row["status"] == "done"

    def test_processing_to_failed(self, state_db: sqlite3.Connection, _pending_file: int) -> None:
        """U25: processing -> failed with error message."""
        transition_pending_to_processing(state_db, _pending_file)
        transition_processing_to_failed(state_db, _pending_file, "bad format")
        row = state_db.execute(
            "SELECT status, error FROM files WHERE id = ?", (_pending_file,)
        ).fetchone()
        assert row["status"] == "failed"
        assert row["error"] == "bad format"

    def test_failed_to_pending(self, state_db: sqlite3.Connection, _pending_file: int) -> None:
        """U26: failed -> pending increments retries."""
        transition_pending_to_processing(state_db, _pending_file)
        transition_processing_to_failed(state_db, _pending_file, "oops")
        transition_failed_to_pending(state_db, _pending_file)
        row = state_db.execute(
            "SELECT status, retries, error FROM files WHERE id = ?",
            (_pending_file,),
        ).fetchone()
        assert row["status"] == "pending"
        assert row["retries"] == 1
        assert row["error"] is None

    def test_done_to_pending_hash_mismatch(
        self, state_db: sqlite3.Connection, _pending_file: int
    ) -> None:
        """U27: done -> pending updates sha256."""
        transition_pending_to_processing(state_db, _pending_file)
        transition_processing_to_done(state_db, _pending_file)
        transition_done_to_pending(state_db, _pending_file, new_hash="newhash")
        row = state_db.execute(
            "SELECT status, sha256 FROM files WHERE id = ?", (_pending_file,)
        ).fetchone()
        assert row["status"] == "pending"
        assert row["sha256"] == "newhash"

    def test_done_to_pending_forced(
        self, state_db: sqlite3.Connection, _pending_file: int
    ) -> None:
        """done -> pending with force=True."""
        transition_pending_to_processing(state_db, _pending_file)
        transition_processing_to_done(state_db, _pending_file)
        transition_done_to_pending(state_db, _pending_file, force=True)
        row = state_db.execute(
            "SELECT status FROM files WHERE id = ?", (_pending_file,)
        ).fetchone()
        assert row["status"] == "pending"

    def test_done_to_pending_requires_hash_or_force(
        self, state_db: sqlite3.Connection, _pending_file: int
    ) -> None:
        """ValueError when neither new_hash nor force provided."""
        transition_pending_to_processing(state_db, _pending_file)
        transition_processing_to_done(state_db, _pending_file)
        with pytest.raises(ValueError, match="new_hash is required"):
            transition_done_to_pending(state_db, _pending_file)

    def test_invalid_transition_raises(
        self, state_db: sqlite3.Connection, _pending_file: int
    ) -> None:
        """ValueError on invalid transition (e.g., pending -> done)."""
        with pytest.raises(ValueError, match="not in 'processing' state"):
            transition_processing_to_done(state_db, _pending_file)


# -----------------------------------------------------------------------
# Duplicate detection
# -----------------------------------------------------------------------


class TestDuplicateDetection:
    """Tests for insert_file() duplicate handling."""

    def test_duplicate_inserted_as_done(self, state_db: sqlite3.Connection) -> None:
        """U28: Duplicate file inserted with status='done' and error set."""
        insert_file(state_db, "a.txt", "samehash")
        insert_file(state_db, "b.txt", "samehash")
        row = state_db.execute("SELECT status, error FROM files WHERE path = 'b.txt'").fetchone()
        assert row["status"] == "done"
        assert row["error"] == "duplicate of a.txt"

    def test_duplicate_logs_info(
        self, state_db: sqlite3.Connection, caplog: pytest.LogCaptureFixture
    ) -> None:
        """U29: INFO log emitted on duplicate."""
        insert_file(state_db, "a.txt", "samehash")
        with caplog.at_level("INFO", logger="agora.state"):
            insert_file(state_db, "b.txt", "samehash")
        assert "Duplicate of a.txt" in caplog.text


# -----------------------------------------------------------------------
# Recovery
# -----------------------------------------------------------------------


class TestRecovery:
    """Tests for stale processing recovery."""

    def test_recover_stale_processing(self, state_db: sqlite3.Connection) -> None:
        """U30: processing rows reset to pending."""
        with state_db:
            state_db.execute(
                "INSERT INTO files (path, sha256, status) VALUES ('stale.txt', 'h', 'processing')"
            )
        paths = recover_stale_processing(state_db)
        assert paths == ["stale.txt"]
        row = state_db.execute("SELECT status FROM files WHERE path = 'stale.txt'").fetchone()
        assert row["status"] == "pending"

    def test_recover_empty_db(self, state_db: sqlite3.Connection) -> None:
        """U31: Empty DB returns []."""
        assert recover_stale_processing(state_db) == []


# -----------------------------------------------------------------------
# Integrity check
# -----------------------------------------------------------------------


class TestIntegrityCheck:
    """Tests for check_db_integrity()."""

    def test_healthy_db_passes(self, state_db: sqlite3.Connection) -> None:
        """U32: Healthy DB does not raise."""
        check_db_integrity(state_db)

    def test_corrupt_db_raises(self) -> None:
        """U33: Corrupt DB raises PermanentError."""
        mock_conn = MagicMock(spec=sqlite3.Connection)
        mock_row = MagicMock()
        mock_row.__getitem__ = lambda self, idx: "*** table files: row corruption"
        mock_conn.execute.return_value.fetchone.return_value = mock_row
        with pytest.raises(PermanentError, match="integrity check failed"):
            check_db_integrity(mock_conn)


# -----------------------------------------------------------------------
# Reconciliation
# -----------------------------------------------------------------------


class TestReconciliation:
    """Tests for reconcile_done_without_articles()."""

    def test_missing_articles_requeued(self, state_db: sqlite3.Connection, tmp_path: Path) -> None:
        """U34: Done file with no articles on disk is re-queued."""
        wiki = tmp_path / "wiki"
        wiki.mkdir(exist_ok=True)
        with state_db:
            state_db.execute(
                "INSERT INTO files (path, sha256, status) VALUES ('raw/a.pdf', 'h1', 'done')"
            )
        fid = state_db.execute("SELECT id FROM files").fetchone()["id"]
        with state_db:
            state_db.execute(
                "INSERT INTO file_articles (file_id, article_path) VALUES (?, ?)",
                (fid, "concepts/missing.md"),
            )
        requeued = reconcile_done_without_articles(state_db, wiki)
        assert "raw/a.pdf" in requeued

    def test_present_articles_skipped(self, state_db: sqlite3.Connection, tmp_path: Path) -> None:
        """U35: Done file with existing articles is not re-queued."""
        wiki = tmp_path / "wiki"
        wiki.mkdir(exist_ok=True)
        (wiki / "concepts").mkdir(exist_ok=True)
        (wiki / "concepts" / "present.md").write_text("content")
        with state_db:
            state_db.execute(
                "INSERT INTO files (path, sha256, status) VALUES ('raw/b.pdf', 'h2', 'done')"
            )
        fid = state_db.execute("SELECT id FROM files").fetchone()["id"]
        with state_db:
            state_db.execute(
                "INSERT INTO file_articles (file_id, article_path) VALUES (?, ?)",
                (fid, "concepts/present.md"),
            )
        requeued = reconcile_done_without_articles(state_db, wiki)
        assert requeued == []


# -----------------------------------------------------------------------
# FTS query
# -----------------------------------------------------------------------


class TestQueryFts:
    """Tests for query_fts()."""

    @pytest.fixture(autouse=True)
    def _populate_fts(self, state_db: sqlite3.Connection) -> None:
        with state_db:
            state_db.execute(
                "INSERT INTO search_fts (article_path, title, tags, categories, body) "
                "VALUES ('concepts/python.md', 'Python', 'programming', 'concepts', "
                "'Python is a programming language')"
            )
            state_db.execute(
                "INSERT INTO search_fts (article_path, title, tags, categories, body) "
                "VALUES ('concepts/rust.md', 'Rust', 'programming', 'concepts', "
                "'Rust is a systems programming language')"
            )

    def test_matching_rows_returned(self, state_db: sqlite3.Connection) -> None:
        """U36: FTS query returns matching rows."""
        results = query_fts(state_db, "Python")
        assert len(results) == 1
        assert results[0]["title"] == "Python"

    def test_limit_respected(self, state_db: sqlite3.Connection) -> None:
        """U37: Limit parameter caps results."""
        results = query_fts(state_db, "programming", limit=1)
        assert len(results) == 1

    def test_empty_result(self, state_db: sqlite3.Connection) -> None:
        """U38: No matches returns empty list."""
        results = query_fts(state_db, "nonexistent")
        assert results == []

    def test_dict_keys_correct(self, state_db: sqlite3.Connection) -> None:
        """U39: Result dicts have correct keys."""
        results = query_fts(state_db, "Python")
        assert set(results[0].keys()) == {
            "article_path",
            "title",
            "tags",
            "categories",
            "body",
        }


# -----------------------------------------------------------------------
# No direct sqlite3.connect() calls
# -----------------------------------------------------------------------


class TestNoDirectConnect:
    """Ensure no raw sqlite3.connect() calls in agora.*."""

    def test_no_direct_sqlite_connect_calls(self) -> None:
        """U40: AST parse finds zero raw sqlite3.connect() calls outside state.py."""
        agora_dir = Path(__file__).parent.parent / "agora"
        violations: list[str] = []
        for py_file in agora_dir.rglob("*.py"):
            if py_file.name == "state.py":
                continue
            source = py_file.read_text()
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "connect"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "sqlite3"
                ):
                    violations.append(f"{py_file}:{node.lineno}")
        assert violations == [], f"Direct sqlite3.connect() calls found: {violations}"
