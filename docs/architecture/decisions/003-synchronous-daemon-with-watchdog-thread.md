# ADR-003: Synchronous Daemon with Watchdog Thread

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: C-07, M-19, M-20

## Context

The daemon needs to monitor the filesystem (watchdog), process files (agent), and handle signals (graceful shutdown). The concurrency model was unspecified — threading, asyncio, or synchronous loop were all viable.

## Decision

**Synchronous main loop + background watchdog thread:**
- Main event loop processes files sequentially (FIFO by mtime)
- `watchdog.Observer` runs in its own thread (library-managed)
- Signal handlers set a `_shutdown_requested` flag checked between files
- File queue protected by `threading.Lock` or `queue.Queue`

**Why not asyncio:** Watchdog has no native async support. Mixing async agent code with synchronous watchdog requires awkward thread bridges. A synchronous main loop is simpler and sufficient for v1's sequential processing model.

**Critical ordering:** Watchdog starts BEFORE catch-up scan to prevent race conditions where files added during the scan are missed.

**Debouncing:** Watchdog events are coalesced with a 2-second window and 1-second hash delay to prevent mid-write hashing and duplicate enqueuing.

## Consequences

- Simple mental model: one file at a time, one thread for processing
- Future parallelism (multiple files concurrently) would require rearchitecting the main loop
- Signal handling is deferred while blocked on `litellm.completion()` — acceptable for "finish current file" semantics
- Watchdog thread is the only concurrent component; thread safety concerns are minimal
