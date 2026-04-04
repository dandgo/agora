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
```

**Transitions:**

- `pending` → `processing`: Daemon locks the file and begins processing
- `processing` → `done`: File was fully processed. One or more articles written, FTS updated, metrics recorded.
- `processing` → `failed`: Permanent or final error. Error reason stored in `error` field. File does not auto-retry.
- `failed` (no transition): Stays failed unless manually reset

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
3. If found: file is a duplicate. Log and skip
4. If not found: add to `pending` queue

**Edge case:** Same content, different path. Both are tracked in `files` table with the same `sha256`. The first is processed; subsequent duplicates are skipped.

## Acceptance Criteria

- [ ] Database created at `.agora/state.db` on first access (parent directory created if needed)
- [ ] **WAL mode enabled**: `PRAGMA journal_mode=WAL` set immediately after connection open, before schema creation
- [ ] **Synchronization pragma**: `PRAGMA synchronous=NORMAL` for durability + speed balance
- [ ] **Busy timeout**: `PRAGMA busy_timeout=5000` set to handle concurrent access without `SQLITE_BUSY` errors
- [ ] **Foreign keys enforced**: `PRAGMA foreign_keys=ON`
- [ ] **Schema versioning**: `_meta` table stores `schema_version=1`; checked on each new connection
- [ ] **Connection management**: Daemon uses single long-lived connection; CLI commands use short-lived read-only connections
- [ ] **check_same_thread=False**: Daemon connection initialized with `check_same_thread=False` to allow background watchdog thread to read database
- [ ] **Context manager pattern**: Connection initialization uses context manager for cleanup and pragma atomicity
- [ ] **Pragmas applied before schema creation**: All initialization pragmas set atomically before DDL (temp table test ensures order)
- [ ] **Schema version checked on every connection**: CLI commands verify schema version on open; daemon checks once at startup
- [ ] `files` table: `id`, `path` (UNIQUE), `sha256`, `status`, `error`, `retries`, `created_at`, `updated_at`
- [ ] `metrics` table: `id`, `file_id` (FK), `tokens_input`, `tokens_output`, `estimated_cost_usd`, `processing_time_ms`, `articles_created`, `articles_updated`, `timestamp`
- [ ] `budgets` table: `id`, `scope`, `window_start`, `tokens_used`, `cost_usd` (UNIQUE on scope + window_start)
- [ ] `search_fts` FTS5 virtual table: `article_path` (UNINDEXED), `title`, `tags`, `categories`, `body` (tokenizer: `porter unicode61`)
- [ ] Indexes on: `files(sha256)`, `files(status)`, `metrics(file_id)`, `budgets(scope, window_start)`
- [ ] SHA-256 hashing utility: compute hash for any file path using `hashlib.sha256()` with 64KB chunks
- [ ] State transitions enforced: `pending` → `processing` → `done`/`failed` (no reverse transitions)
- [ ] Duplicate detection: same hash across any path is identified; first occurrence processed, subsequent skipped
- [ ] WAL file management: `.db-wal` and `.db-shm` created on same filesystem as `.db`
- [ ] Optional WAL checkpoint: `PRAGMA wal_checkpoint(RESTART)` available for daemon cleanup (not mandatory in v1)
- [ ] Tests: unit tests for schema creation, pragma verification, state transitions, hash computation, duplicate detection
- [ ] Tests: integration test verifying concurrent daemon writes + CLI reads without `SQLITE_BUSY` errors

## NFRs Applied

- **NFR-08** — Processing state tracked in SQLite
- **NFR-10** — Schema forward-only (no retroactive migrations)
