"""SQLite state layer for Agora.

Provides the persistence backbone: file processing state, SHA-256
deduplication, per-file metrics, token/cost budgets, FTS5 full-text
search, and provenance mapping between raw files and wiki articles.

All database connections must go through ``get_connection()`` — never
use ``sqlite3.connect()`` directly anywhere in ``agora.*``.
"""

from __future__ import annotations

import contextlib
import hashlib
import logging
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from agora.errors import PermanentError

__all__ = [
    "check_db_integrity",
    "compute_file_hash",
    "get_connection",
    "init_db",
    "insert_file",
    "query_fts",
    "reconcile_done_without_articles",
    "recover_stale_processing",
    "transition_done_to_pending",
    "transition_failed_to_pending",
    "transition_pending_to_processing",
    "transition_processing_to_done",
    "transition_processing_to_failed",
]

log = logging.getLogger(__name__)

_SCHEMA_VERSION = "1"

_SCHEMA_SQL = """\
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL UNIQUE,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    error TEXT,
    retries INTEGER DEFAULT 0,
    retry_after TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_files_sha256 ON files(sha256);
CREATE INDEX IF NOT EXISTS idx_files_status ON files(status);

CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id INTEGER NOT NULL,
    tokens_input INTEGER,
    tokens_output INTEGER,
    estimated_cost_usd REAL,
    processing_time_ms INTEGER,
    articles_created INTEGER,
    articles_updated INTEGER,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_metrics_file_id ON metrics(file_id);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope TEXT NOT NULL,
    window_start DATETIME NOT NULL,
    tokens_used INTEGER DEFAULT 0,
    cost_usd REAL DEFAULT 0.0,
    UNIQUE(scope, window_start)
);
CREATE INDEX IF NOT EXISTS idx_budgets_scope_window ON budgets(scope, window_start);

CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(
    article_path UNINDEXED,
    title,
    tags,
    categories,
    body,
    tokenize = 'porter unicode61'
);

CREATE TABLE IF NOT EXISTS file_articles (
    file_id INTEGER NOT NULL,
    article_path TEXT NOT NULL,
    FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE,
    PRIMARY KEY (file_id, article_path)
);

CREATE TABLE IF NOT EXISTS _meta (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""


# ---------------------------------------------------------------------------
# Connection factory
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def get_connection(path: Path, *, read_only: bool = False) -> Iterator[sqlite3.Connection]:
    """Create a database connection with all pragmas applied.

    Context manager that guarantees ``conn.close()`` on exit.
    Uses ``isolation_level=""`` for Python 3.11 compatibility.

    Args:
        path: Path to the SQLite database file.
        read_only: If True, open with ``PRAGMA query_only`` (FTS5-safe).

    Yields:
        Connection with WAL, synchronous, busy_timeout, foreign_keys,
        temp_store pragmas applied and ``row_factory`` set to
        ``sqlite3.Row``.
    """
    if read_only:
        uri = f"file:{path}?mode=ro"
        conn = sqlite3.connect(
            uri,
            uri=True,
            check_same_thread=False,
            isolation_level="",  # pyright: ignore[reportArgumentType]
        )
        conn.execute("PRAGMA query_only=ON")
    else:
        conn = sqlite3.connect(
            str(path),
            check_same_thread=False,
            isolation_level="",  # pyright: ignore[reportArgumentType]
        )
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA temp_store=MEMORY")
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Schema initialisation
# ---------------------------------------------------------------------------


def init_db(conn: sqlite3.Connection) -> None:
    """Create all tables, indexes, and seed ``_meta`` if needed.

    Safe to call multiple times (idempotent).
    """
    conn.executescript(_SCHEMA_SQL)
    row = conn.execute("SELECT value FROM _meta WHERE key = 'schema_version'").fetchone()
    if row is None:
        with conn:
            conn.execute(
                "INSERT INTO _meta (key, value) VALUES ('schema_version', ?)",
                (_SCHEMA_VERSION,),
            )
    else:
        current = row["value"] if isinstance(row, sqlite3.Row) else row[0]
        if current != _SCHEMA_VERSION:
            log.warning(
                "Schema version mismatch: expected %s, got %s",
                _SCHEMA_VERSION,
                current,
            )


# ---------------------------------------------------------------------------
# File hash utility
# ---------------------------------------------------------------------------


def compute_file_hash(path: Path) -> str:
    """Return lowercase hex SHA-256 digest of *path*, read in 64 KB chunks."""
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65_536):
            hasher.update(chunk)
    return hasher.hexdigest()


# ---------------------------------------------------------------------------
# File insertion with duplicate detection
# ---------------------------------------------------------------------------


def insert_file(conn: sqlite3.Connection, path: str, sha256: str) -> int:
    """Insert a new file record, handling duplicates.

    If a file with the same SHA-256 already exists, the new record is
    inserted as ``done`` with ``error='duplicate of {existing}'``.

    Returns:
        The ``id`` of the inserted row.
    """
    existing = conn.execute("SELECT path FROM files WHERE sha256 = ?", (sha256,)).fetchone()

    if existing is not None:
        existing_path: str = existing["path"]
        log.info("Duplicate of %s, skipping: %s", existing_path, path)
        with conn:
            cursor = conn.execute(
                "INSERT INTO files (path, sha256, status, error) VALUES (?, ?, 'done', ?)",
                (path, sha256, f"duplicate of {existing_path}"),
            )
            return cursor.lastrowid  # type: ignore[return-value]
    with conn:
        cursor = conn.execute(
            "INSERT INTO files (path, sha256) VALUES (?, ?)",
            (path, sha256),
        )
        return cursor.lastrowid  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# State transitions
# ---------------------------------------------------------------------------


def transition_pending_to_processing(conn: sqlite3.Connection, file_id: int) -> None:
    """Move a file from ``pending`` to ``processing``."""
    with conn:
        rows = conn.execute(
            "UPDATE files SET status = 'processing', "
            "updated_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND status = 'pending'",
            (file_id,),
        ).rowcount
    if rows == 0:
        msg = f"Cannot transition file {file_id}: not in 'pending' state"
        raise ValueError(msg)


def transition_processing_to_done(conn: sqlite3.Connection, file_id: int) -> None:
    """Move a file from ``processing`` to ``done``."""
    with conn:
        rows = conn.execute(
            "UPDATE files SET status = 'done', error = NULL, "
            "updated_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND status = 'processing'",
            (file_id,),
        ).rowcount
    if rows == 0:
        msg = f"Cannot transition file {file_id}: not in 'processing' state"
        raise ValueError(msg)


def transition_processing_to_failed(conn: sqlite3.Connection, file_id: int, error: str) -> None:
    """Move a file from ``processing`` to ``failed``."""
    with conn:
        rows = conn.execute(
            "UPDATE files SET status = 'failed', error = ?, "
            "updated_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND status = 'processing'",
            (error, file_id),
        ).rowcount
    if rows == 0:
        msg = f"Cannot transition file {file_id}: not in 'processing' state"
        raise ValueError(msg)


def transition_failed_to_pending(conn: sqlite3.Connection, file_id: int) -> None:
    """Re-queue a failed file for processing."""
    with conn:
        rows = conn.execute(
            "UPDATE files SET status = 'pending', error = NULL, "
            "retries = retries + 1, updated_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND status = 'failed'",
            (file_id,),
        ).rowcount
    if rows == 0:
        msg = f"Cannot transition file {file_id}: not in 'failed' state"
        raise ValueError(msg)


def transition_done_to_pending(
    conn: sqlite3.Connection,
    file_id: int,
    *,
    new_hash: str | None = None,
    force: bool = False,
) -> None:
    """Re-queue a done file for processing.

    Args:
        file_id: Row id of the file.
        new_hash: Updated SHA-256 hash (hash-mismatch case). Required
            unless *force* is ``True``.
        force: If ``True``, bypass hash check (``agora process --all``).
    """
    if not force and new_hash is None:
        msg = "new_hash is required when force is False"
        raise ValueError(msg)

    if force:
        with conn:
            rows = conn.execute(
                "UPDATE files SET status = 'pending', error = NULL, "
                "updated_at = CURRENT_TIMESTAMP "
                "WHERE id = ? AND status = 'done'",
                (file_id,),
            ).rowcount
    else:
        with conn:
            rows = conn.execute(
                "UPDATE files SET status = 'pending', sha256 = ?, "
                "error = NULL, updated_at = CURRENT_TIMESTAMP "
                "WHERE id = ? AND status = 'done'",
                (new_hash, file_id),
            ).rowcount
    if rows == 0:
        msg = f"Cannot transition file {file_id}: not in 'done' state"
        raise ValueError(msg)


# ---------------------------------------------------------------------------
# Integrity & recovery
# ---------------------------------------------------------------------------


def check_db_integrity(conn: sqlite3.Connection) -> None:
    """Run ``PRAGMA integrity_check``; raise on corruption."""
    result = conn.execute("PRAGMA integrity_check").fetchone()
    status = result[0] if result else "unknown"
    if status != "ok":
        log.critical("Database integrity check failed: %s", status)
        msg = f"Database integrity check failed: {status}"
        raise PermanentError(msg)


def recover_stale_processing(conn: sqlite3.Connection) -> list[str]:
    """Reset any ``processing`` rows to ``pending`` (crash recovery).

    Returns:
        List of file paths that were reset.
    """
    rows = conn.execute("SELECT id, path FROM files WHERE status = 'processing'").fetchall()
    paths: list[str] = [r["path"] for r in rows]
    if paths:
        with conn:
            conn.execute(
                "UPDATE files SET status = 'pending', "
                "updated_at = CURRENT_TIMESTAMP "
                "WHERE status = 'processing'"
            )
        log.info("Reset %d stale processing files to pending", len(paths))
    return paths


def reconcile_done_without_articles(conn: sqlite3.Connection, wiki_root: Path) -> list[str]:
    """Re-queue ``done`` files whose wiki articles are missing from disk.

    Returns:
        List of file paths that were re-queued.
    """
    done_files = conn.execute(
        "SELECT id, path FROM files WHERE status = 'done' AND error IS NULL"
    ).fetchall()

    requeued: list[str] = []
    for row in done_files:
        file_id: int = row["id"]
        file_path: str = row["path"]
        articles = conn.execute(
            "SELECT article_path FROM file_articles WHERE file_id = ?",
            (file_id,),
        ).fetchall()
        if not articles:
            # No articles recorded — re-queue
            with conn:
                conn.execute(
                    "UPDATE files SET status = 'pending', "
                    "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (file_id,),
                )
            requeued.append(file_path)
            continue
        # Check if all articles exist on disk
        all_exist = all((wiki_root / a["article_path"]).exists() for a in articles)
        if not all_exist:
            with conn:
                conn.execute(
                    "UPDATE files SET status = 'pending', "
                    "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (file_id,),
                )
            requeued.append(file_path)

    if requeued:
        log.info("Re-queued %d done files with missing articles", len(requeued))
    return requeued


# ---------------------------------------------------------------------------
# FTS query helper
# ---------------------------------------------------------------------------


def query_fts(conn: sqlite3.Connection, query: str, *, limit: int = 10) -> list[dict[str, str]]:
    """Execute an FTS5 query against ``search_fts``.

    Args:
        conn: Database connection.
        query: FTS5 query string.
        limit: Maximum number of results.

    Returns:
        List of dicts with keys ``article_path``, ``title``, ``tags``,
        ``categories``, ``body``.
    """
    rows = conn.execute(
        "SELECT article_path, title, tags, categories, body "
        "FROM search_fts WHERE search_fts MATCH ? LIMIT ?",
        (query, limit),
    ).fetchall()
    return [
        {
            "article_path": r["article_path"],
            "title": r["title"],
            "tags": r["tags"],
            "categories": r["categories"],
            "body": r["body"],
        }
        for r in rows
    ]
