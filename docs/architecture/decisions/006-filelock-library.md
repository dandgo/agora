# ADR-006: filelock Library for Write Coordination

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-29

## Context

The original S04 spec used a custom PID-based lock. Custom lock implementations are notoriously buggy — race conditions on check-then-acquire, stale detection edge cases, cross-platform differences between Unix fcntl and Windows msvcrt.

## Decision

Use the `filelock` library (PyPI) instead of custom locking. It provides:
- Cross-platform advisory locking
- Atomic acquire/release
- Configurable timeout with `Timeout` exception
- Context manager support
- Thread-safe by default

Lock file at `.agora/agora.lock`. Concurrent CLI write commands block until lock is released (up to configurable timeout, default 30s).

## Consequences

- One additional dependency (~20KB, no transitive deps)
- Eliminates an entire class of subtle concurrency bugs
- Stale lock detection is no longer our problem — `filelock` handles it
- The `filelock` library is well-maintained and widely used (60M+ downloads/month)
