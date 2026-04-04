# ADR-007: Atomic Write with fsync and os.replace

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-30

## Context

Wiki files must be written atomically to prevent partial corruption. The original spec used `os.rename()` which fails on Windows if the target exists, and lacked `os.fsync()` for durability.

## Decision

All wiki file writes use this pattern:
1. Create temp file in the **same directory** as target (same-filesystem guarantee)
2. Write content to temp file
3. `os.fsync()` the file descriptor (flush to disk, not just OS buffer)
4. `os.replace()` temp → target (atomic on all platforms, overwrites existing)
5. On failure: clean up temp file, target unchanged

S07 provides `atomic_write()` as a shared utility. S13 (lint), S14 (retract), S15 (archive) all reuse it.

## Consequences

- `os.fsync()` adds ~1-5ms per write (negligible for wiki article writes)
- `os.replace()` works on Windows (unlike `os.rename()` which fails if target exists)
- Same-directory temp files guarantee same-filesystem (required for atomic rename)
- Single implementation of NFR-09 shared across all wiki-modifying specs
