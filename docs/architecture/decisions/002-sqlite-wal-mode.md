# ADR-002: SQLite WAL Mode for Concurrent Access

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: C-06, M-10, M-13

## Context

The daemon writes to SQLite while CLI commands read from it. Without WAL mode, this causes `SQLITE_BUSY` errors — the most common SQLite pitfall in long-running Python processes.

## Decision

Set these pragmas immediately after opening any connection, before schema creation:
- `PRAGMA journal_mode=WAL` — concurrent reader + single writer
- `PRAGMA synchronous=NORMAL` — durability with acceptable speed
- `PRAGMA busy_timeout=5000` — retry transparently for 5 seconds
- `PRAGMA foreign_keys=ON`

Connection strategy:
- Daemon: single long-lived connection with `check_same_thread=False`
- CLI: short-lived connections, read-only

Startup integrity check via `PRAGMA integrity_check`. Stale `processing` state reset to `pending` on startup.

## Consequences

- WAL creates ancillary files (`.db-wal`, `.db-shm`) that must stay on the same filesystem
- Concurrent readers never block; writers hold a brief lock
- 5-second busy timeout eliminates most contention without explicit retry logic
- Startup integrity check catches corruption early but adds ~100ms to daemon start
