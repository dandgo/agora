# S04 — File Locking

## Summary

Implement advisory file-based locking for CLI/daemon write coordination. The daemon holds the lock during writes; CLI write commands block until release. Read-only commands bypass the lock. Stale locks detected via PID.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-17 | File-based lock for CLI/daemon write coordination | Must |

## Depends On

- **S01** — config for lock file path and timeout settings

## Design References

- **CLI/Daemon Write Coordination**: `docs/requirements.md` — CLI/Daemon Write Coordination section

## Acceptance Criteria

- [ ] Lock file at `<wiki_path>/.agora.lock` containing PID and start time
- [ ] Write commands (`process`, `lint`, `retract`, `archive`) acquire lock before operating
- [ ] Read-only commands (`status`, `stats`, `search`, `config`, `dry-run`, `logs`) bypass lock
- [ ] Daemon holds lock during writes; CLI blocks until release
- [ ] CLI acquires lock directly if no daemon is running
- [ ] Lock timeout: configurable via `lock.timeout_seconds` (default: 30)
- [ ] On timeout: exit non-zero with message identifying lock holder (PID, start time)
- [ ] Stale lock detection: if PID in lock file is not running, treat lock as stale and acquire
- [ ] Lock is never forcibly broken — user retries or runs `agora stop`
- [ ] Context manager API for clean acquire/release
- [ ] Tests: unit tests for acquire, release, timeout, stale detection, concurrent access

## NFRs Applied

- **NFR-07** — Single-user (simplifies lock design — no distributed locking)
