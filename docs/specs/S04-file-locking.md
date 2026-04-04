# S04 — File Locking

## Summary

Implement advisory file-based locking for CLI/daemon write coordination using the `filelock` library. The daemon holds the lock during writes; CLI write commands block until release. Read-only commands bypass the lock. Stale locks detected via PID.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-17 | File-based lock for CLI/daemon write coordination | Must |

## Depends On

- **S01** — config for lock file path and timeout settings

## Design References

- **CLI/Daemon Write Coordination**: `docs/requirements.md` — CLI/Daemon Write Coordination section

## Architecture

### filelock Library

Use the `filelock` library (PyPI) instead of custom PID-based locking. `filelock` provides:
- Cross-platform advisory locking (Unix `fcntl`, Windows `msvcrt`)
- Atomic acquire/release
- Configurable timeout with `Timeout` exception
- Context manager support (`with FileLock(...):`)
- Thread-safe by default

```python
from filelock import FileLock, Timeout

lock = FileLock(".agora/agora.lock", timeout=30)

try:
    with lock:
        # Critical section — write operations
        ...
except Timeout:
    print(f"Lock held by another process. Try 'agora stop' or wait.")
    sys.exit(4)
```

**Why filelock over custom PID-based locking:** Custom lock implementations are notoriously buggy (race conditions on check-then-acquire, stale detection, cross-platform differences). `filelock` is well-tested and handles edge cases.

### Lock Scope

- **Per-file locking**: The lock protects write operations to the wiki directory. Only one writer at a time.
- **Daemon holds lock during file processing**: Acquired when dequeuing a file, released after wiki writes complete.
- **CLI write commands**: Acquire lock before operating, release after. If daemon holds the lock, CLI blocks until timeout.

## Acceptance Criteria

- [ ] **Use `filelock` library** (not custom PID-based locking) for cross-platform advisory locking
- [ ] Lock file at `.agora/agora.lock`
- [ ] Write commands (`process`, `lint`, `retract`, `archive`) acquire lock before operating
- [ ] Read-only commands (`status`, `stats`, `search`, `config`, `dry-run`, `logs`) bypass lock
- [ ] Daemon holds lock during file processing; CLI blocks until release
- [ ] CLI acquires lock directly if no daemon is running
- [ ] Lock timeout: configurable via `lock.timeout_seconds` (default: 30)
- [ ] On timeout: exit with code 4 and message identifying that lock is held
- [ ] Context manager API: `with FileLock(...)` for clean acquire/release
- [ ] **Concurrent CLI semantics**: Two simultaneous write CLI commands (e.g., `process` + `retract`) — second command blocks until first releases lock (up to timeout), then proceeds or fails with timeout error. No queueing beyond filelock's internal retry.
- [ ] Tests: unit tests for acquire, release, timeout, concurrent access

## NFRs Applied

- **NFR-07** — Single-user (simplifies lock design — no distributed locking)
