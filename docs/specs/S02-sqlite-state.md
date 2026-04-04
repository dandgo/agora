# S02 — SQLite State Layer

## Summary

Implement the SQLite database at `.agora/state.db` with the `files`, `metrics`, `budgets`, and `search_fts` tables. Provide a data access layer for file state tracking, SHA-256 deduplication, and the per-file state machine (`pending` → `processing` → `done` | `failed`).

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-04 | SHA-256 change detection — skip unchanged files, re-ingest modified, deduplicate identical content | Must |

## Depends On

- **S01** — config provides database path and project root

## Design References

- **SQLite State Schema**: `docs/requirements.md` — SQLite State Schema section (full table definitions, indexes)
- **Incremental Processing**: `docs/requirements.md` — Incremental Processing section
- **Content Update Strategy**: `docs/requirements.md` — Content Update Strategy section

## Architecture

### Database Setup and Connection Management

**On first access to `.agora/state.db`:**

1. Create file at `.agora/state.db` if it doesn't exist
2. Open connection with the following pragmas set **immediately after opening** (before any schema creation):
   - `PRAGMA journal_mode=WAL` — Write-Ahead Logging. Enables concurrent reader + single writer. Without this, long-running daemon + CLI readers = `SQLITE_BUSY` errors.
   - `PRAGMA synchronous=NORMAL` — Balance durability and speed. `FULL` is slow; `NORMAL` is sufficient with WAL.
   - `PRAGMA busy_timeout=5000` — Wait up to 5 seconds if database is locked. Retries transparently without raising.
   - `PRAGMA foreign_keys=ON` — Enforce referential integrity at the database level.
   - `PRAGMA temp_store=MEMORY` — Use in-memory temp tables for speed.

**Connection strategy:**

- **Daemon process**: Single long-lived connection for the entire lifetime of `agora start`. Connection is initialized once and reused for all reads/writes. **Important:** Initialize with `check_same_thread=False` to allow the background watchdog thread (S08) to read the database while the main thread is writing.
- **CLI commands** (`agora search`, `agora status`, etc.): Each CLI invocation creates a short-lived connection, performs its operation, and closes (using a context manager for cleanup). These are readers only (no writes from CLI).
- **Initialization pattern**: Use a context manager (e.g., `contextlib.contextmanager`) or singleton pattern to ensure pragmas are set atomically before creating tables. Guarantee that schema version is checked on every new connection (CLI) and once on daemon startup.
- **Thread safety for daemon connection**: Main thread owns the connection; background threads (watchdog) only read via `SELECT` queries that don't require transaction control. No concurrent writes from multiple threads (only the main loop writes).

### Connection Factory

All database connections are created through a single factory function that applies pragmas atomically:

```python
@contextlib.contextmanager
def get_connection(path: Path, *, read_only: bool = False) -> Iterator[sqlite3.Connection]:
    """Create a database connection with all pragmas applied.
    
    Context manager that guarantees conn.close() on exit.
    Uses isolation_level="" for Python 3.11 compatibility (autocommit=False
    is Python 3.12+ only per PEP 249). isolation_level="" disables the
    legacy autocommit behavior and requires explicit transaction management.
    
    P-04 clarification: isolation_level="" means Python will not implicitly
    issue BEGIN statements. TODO: revisit when requires-python >= 3.12 (use autocommit=False instead). Use `with conn:` to explicitly manage transactions
    (Python issues BEGIN on context manager entry, COMMIT on exit, ROLLBACK
    on exception). Without `with conn:`, each statement executes in its own
    implicit transaction (SQLite default). This is the recommended pattern
    for Python 3.11 compatibility.
    
    Args:
        path: Path to the SQLite database file.
        read_only: If True, open with PRAGMA query_only (FTS5-safe).
    
    Yields:
        Connection with WAL, synchronous, busy_timeout, foreign_keys,
        temp_store pragmas applied and row_factory set to sqlite3.Row.
    """
    if read_only:
        uri = f"file:{path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, check_same_thread=False, isolation_level="")
        conn.execute("PRAGMA query_only=ON")
    else:
        conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level="")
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
```

**All call sites** (daemon startup, CLI commands, tests) must use `get_connection()` — never raw `sqlite3.connect()`. This prevents pragma divergence across the codebase.

**Transaction management:** Since `isolation_level=""` disables legacy autocommit, all writes require explicit transaction control. Use the connection as a context manager for automatic commit/rollback:

```python
# Pattern for write operations (daemon main loop, state transitions)
with get_connection(db_path) as conn:
    with conn:  # BEGIN ... COMMIT/ROLLBACK
        conn.execute("UPDATE files SET status = 'processing' WHERE id = ?", (file_id,))
    # conn.__exit__ calls conn.commit() on success, conn.rollback() on exception

# Pattern for multi-step writes (metrics + status update)
with get_connection(db_path) as conn:
    with conn:
        conn.execute("INSERT INTO metrics (...) VALUES (...)", (...))
        conn.execute("UPDATE files SET status = 'done' WHERE id = ?", (file_id,))
    # Both statements committed atomically

# Read-only operations (CLI commands) don't need explicit transactions
with get_connection(db_path, read_only=True) as conn:
    row = conn.execute("SELECT * FROM files WHERE path = ?", (path,)).fetchone()
```

**Important:** Using `with conn:` (the connection as context manager) is the canonical pattern. Do NOT call `conn.commit()` manually except in rare cases where fine-grained control is needed. The `with conn:` pattern automatically issues `BEGIN` and `COMMIT`/`ROLLBACK`.

**WAL mode details:**

- WAL creates two ancillary files: `state.db-wal` and `state.db-shm` (checkpoint and shared memory)
- All three files must remain on the same filesystem for WAL to work
- Checkpoints happen automatically when `wal_autocheckpoint` is triggered (every 1,000 pages by default)
- The daemon may perform explicit `PRAGMA wal_checkpoint(RESTART)` periodically to manage WAL size (optional, for cleanup)

### Schema Definition

All DDL (CREATE TABLE, CREATE INDEX) is executed only once, on database initialization. Use the `PRAGMA user_version` field (see below) to track schema version.

**Tables:**

```sql
-- files: tracks input file processing state
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL UNIQUE,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',  -- 'pending', 'processing', 'done', 'failed'
    error TEXT,
    retries INTEGER DEFAULT 0,
    retry_after TEXT,              -- nullable, ISO 8601 timestamp for retry scheduling (S08, S09)
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_files_sha256 ON files(sha256);
CREATE INDEX IF NOT EXISTS idx_files_status ON files(status);

-- metrics: per-file processing metrics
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

-- budgets: cumulative token/cost tracking per scope (e.g., "daily", "monthly")
CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope TEXT NOT NULL,
    window_start DATETIME NOT NULL,
    tokens_used INTEGER DEFAULT 0,
    cost_usd REAL DEFAULT 0.0,
    UNIQUE(scope, window_start)
);
CREATE INDEX IF NOT EXISTS idx_budgets_scope_window ON budgets(scope, window_start);

-- search_fts: full-text search index over wiki articles
-- Populated by S07 (wiki writer) when articles are written
CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(
    article_path UNINDEXED,
    title,
    tags,
    categories,
    body,
    tokenize = 'porter unicode61'
);

-- file_articles: maps raw files to wiki articles they produced (for catch-up reconciliation)
CREATE TABLE IF NOT EXISTS file_articles (
    file_id INTEGER NOT NULL,
    article_path TEXT NOT NULL,
    FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE,
    PRIMARY KEY (file_id, article_path)
);

-- _meta: schema version and initialization metadata
CREATE TABLE IF NOT EXISTS _meta (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

**Schema versioning:**

Using the `_meta` table to track schema version:

- Store schema version with key `schema_version`, current value: `1`
- On each new connection, read `SELECT value FROM _meta WHERE key = 'schema_version'`
- If version mismatch: log a warning and continue (forward-only policy, no retroactive migrations)
- If table does not exist: initializing for the first time — create it with version `1`

### State Machine

File processing follows this state machine:

```
    pending
      ↓ (daemon picks up file)
   processing
    ↙       ↘
  done    failed

  done → pending (hash mismatch: file modified since last processing)
  done → pending (forced by `agora process --all`)
```

**Transitions:**

- `pending` → `processing`: Daemon locks the file and begins processing
- `processing` → `done`: File was fully processed. One or more articles written, FTS updated, metrics recorded.
- `processing` → `failed`: Permanent or final error. Error reason stored in `error` field. File does not auto-retry.
- `failed` → `pending`: Transient failures are re-queued during catch-up scan (S08). Files moved to `_failed/` are not re-queued.
- `done` → `pending` (hash mismatch): File content has changed (SHA-256 hash mismatch detected during catch-up scan or watch-mode). This is not a "reverse" transition — it represents new content arriving at the same path. The file is re-queued for processing.
- `done` → `pending` (forced): `agora process --all` forces all `done` files back to `pending` regardless of hash, triggering a full recompile. This bypasses the hash check when re-queuing.

**State visibility:**

- `SELECT COUNT(*) FROM files WHERE status = 'pending'` gives queue depth
- `SELECT COUNT(*) FROM files WHERE status = 'processing'` gives concurrent processing count (should be 0 or 1 in v1)
- `SELECT COUNT(*) FROM files WHERE status = 'done'` gives completed count

### SHA-256 Deduplication

**Hash computation:**

```python
import hashlib
from pathlib import Path

def compute_file_hash(path: Path) -> str:
    """Compute SHA-256 hash of file contents."""
    hasher = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(65536):  # 64KB chunks
            hasher.update(chunk)
    return hasher.hexdigest()
```

**Deduplication flow:**

1. When a file is detected, compute its hash
2. Query: `SELECT path FROM files WHERE sha256 = ?` with the hash
3. If found: file is a duplicate. Log at INFO level ("Duplicate of {existing_path}, skipping"). Set status to `done` with error field `"duplicate of {existing_path}"`. Do not process.
4. If not found: add to `pending` queue

**Edge case:** Same content, different path. Both are tracked in `files` table with the same `sha256`. The first is processed; subsequent duplicates are skipped.

### Provenance: SQLite as Source of Truth

**Problem (M-12):** Article provenance is tracked in both SQLite (`files` table) and YAML frontmatter (`sources` field). These can diverge after a crash.

**Resolution:** SQLite is the **authoritative source** for file processing state (pending/processing/done/failed). YAML frontmatter `sources` is the **authoritative source** for article-level provenance (which raw files contributed to this article). These are complementary, not duplicative:

- SQLite `files` table answers: "Was this raw file processed?"
- YAML `sources` answers: "Where did this article's content come from?"

**Reconciliation on startup:** During the daemon's catch-up scan (S08), if a file is marked `done` in SQLite but the corresponding article does not exist on disk, the file is re-queued for processing. This handles the case where SQLite was updated but the wiki write failed.

### Database Integrity and Recovery

**Startup integrity check:**

On daemon startup (after opening the connection and setting pragmas):
1. Run `PRAGMA integrity_check` — if it returns anything other than `"ok"`, log at CRITICAL level and refuse to start. User must manually repair or delete the database.
2. Check for stale `processing` state: `SELECT path FROM files WHERE status = 'processing'`. Any files found are reset to `pending` (they were interrupted by a crash).

**Recovery strategy:**

- **Corrupt database**: No automatic repair. Log error, refuse to start. The database can be rebuilt from the filesystem:
  - Scan `raw/` to repopulate `files` table
  - Scan `wiki/` to repopulate `search_fts`
  - This is a manual `agora rebuild-db` command (not implemented in v1, but the schema supports it)
- **Stale processing state**: Automatically reset to `pending` on startup (see above)
- **Missing WAL files**: SQLite handles this automatically — WAL mode is resilient to missing ancillary files (they are recreated)

## Acceptance Criteria

- [ ] Database created at `.agora/state.db` on first access (parent directory created if needed)
- [ ] **WAL mode enabled**: `PRAGMA journal_mode=WAL` set immediately after connection open, before schema creation
- [ ] **Synchronization pragma**: `PRAGMA synchronous=NORMAL` for durability + speed balance
- [ ] **Busy timeout**: `PRAGMA busy_timeout=5000` set to handle concurrent access without `SQLITE_BUSY` errors
- [ ] **Foreign keys enforced**: `PRAGMA foreign_keys=ON`
- [ ] **Schema versioning**: `_meta` table stores `schema_version=1`; checked on each new connection
- [ ] **Connection management**: Daemon uses single long-lived connection; CLI commands use short-lived read-only connections
- [ ] **Test fixtures**: `state_db` fixture uses in-memory SQLite (no WAL) for unit tests; `state_db_wal` fixture uses file-backed SQLite in temp directory (with WAL) for integration tests. WAL mode is not supported for `:memory:` databases.
- [ ] **check_same_thread=False**: Daemon connection initialized with `check_same_thread=False` to allow background watchdog thread to read database
- [ ] **Context manager pattern**: Connection initialization uses context manager for cleanup and pragma atomicity
- [ ] **Pragmas applied before schema creation**: All initialization pragmas set atomically before DDL (temp table test ensures order)
- [ ] **Connection factory**: `get_connection(path, read_only)` function applies all pragmas and sets `row_factory = sqlite3.Row`. All call sites use this factory — no direct `sqlite3.connect()`.
- [ ] **Schema version checked on every connection**: CLI commands verify schema version on open; daemon checks once at startup
- [ ] `files` table: `id`, `path` (UNIQUE), `sha256`, `status`, `error`, `retries`, `retry_after` (nullable ISO 8601), `created_at`, `updated_at`
- [ ] `metrics` table: `id`, `file_id` (FK), `tokens_input`, `tokens_output`, `estimated_cost_usd`, `processing_time_ms`, `articles_created`, `articles_updated`, `timestamp`
- [ ] `budgets` table: `id`, `scope`, `window_start`, `tokens_used`, `cost_usd` (UNIQUE on scope + window_start)
- [ ] `file_articles` table: `file_id` (FK), `article_path` (composite PK). Maps raw files to wiki articles produced. Populated by S08's orchestrator after each `write_article` call (not by S07's WikiWriter — see S07 C-03 fix). Queried by S08 catch-up scan for reconciliation and S14 for retraction.
- [ ] `search_fts` FTS5 virtual table: `article_path` (UNINDEXED), `title`, `tags`, `categories`, `body` (tokenizer: `porter unicode61`)
- [ ] Indexes on: `files(sha256)`, `files(status)`, `metrics(file_id)`, `budgets(scope, window_start)`
- [ ] SHA-256 hashing utility: compute hash for any file path using `hashlib.sha256()` with 64KB chunks
- [ ] State transitions enforced: `pending` → `processing` → `done`/`failed`; plus `done` → `pending` on hash mismatch (file modified) or forced by `agora process --all` (bypasses hash check)
- [ ] Duplicate detection: same hash across any path is identified; first occurrence processed, subsequent skipped
- [ ] WAL file management: `.db-wal` and `.db-shm` created on same filesystem as `.db`
- [ ] Optional WAL checkpoint: `PRAGMA wal_checkpoint(RESTART)` available for daemon cleanup (not mandatory in v1)
- [ ] **Provenance clarification**: SQLite = file processing state; YAML frontmatter = article-level provenance. Complementary, not duplicative.
- [ ] **Startup integrity check**: `PRAGMA integrity_check` on daemon startup; refuse to start if corrupt
- [ ] **Stale processing recovery**: On startup, reset any `status = 'processing'` files to `pending` (crash recovery)
- [ ] **Reconciliation**: If file marked `done` in SQLite but article missing on disk, re-queue for processing
- [ ] Tests: unit tests for schema creation, pragma verification, state transitions, hash computation, duplicate detection
- [ ] Tests: unit tests for stale processing recovery (simulate crash mid-processing)
- [ ] Tests: unit tests for integrity check failure handling
- [ ] **Shared FTS query helper**: S02 provides a `query_fts(conn, query, limit) -> list[dict]` function that executes FTS5 queries against `search_fts`. This function is consumed by S06's `search_wiki` tool and S11's CLI search. S02 owns query execution since it owns the table; S11 provides the CLI wrapper.
- [ ] **Transaction management**: All write operations use `with conn:` context manager pattern for automatic `BEGIN`/`COMMIT`/`ROLLBACK`. Read-only operations (CLI) do not require explicit transactions. No manual `conn.commit()` calls except where fine-grained control is needed.
- [ ] **Success/failure counts**: `agora stats` (S17) derives success/failure counts from `SELECT COUNT(*) FROM files WHERE status = 'done'` and `SELECT COUNT(*) FROM files WHERE status = 'failed'` respectively — not from the `metrics` table.
- [ ] Tests: integration test verifying concurrent daemon writes + CLI reads without `SQLITE_BUSY` errors

## NFRs Applied

- **NFR-08** — Processing state tracked in SQLite
- **NFR-10** — Schema forward-only (no retroactive migrations)
- Per **ADR-002** — SQLite WAL mode for concurrent reads
- Per **ADR-020** — done-to-pending transition on hash mismatch
