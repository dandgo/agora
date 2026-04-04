# ADR-020: Done-to-Pending State Transition for Modified Files

**Status**: Accepted
**Date**: 2026-04-04
**Findings**: C-06

## Context

The file state machine (S02) was originally defined as strictly forward-only: `pending → processing → done | failed`. However, the core feature of re-ingesting modified files requires transitioning a `done` file back to `pending` when its content changes (SHA-256 hash mismatch).

## Decision

Add `done → pending` as a legitimate state transition, triggered by hash mismatch detection during:
1. **Catch-up scan** (daemon startup): if a file is marked `done` but its current hash differs from the stored hash, re-queue as `pending`.
2. **Watch-mode**: if watchdog detects a modification to a previously-processed file and the hash differs, re-queue as `pending`.

This is not a "reverse" transition — it represents new content arriving at the same file path.

## Consequences

- The state machine is no longer strictly forward-only, but the exception is narrow and well-defined
- Re-ingestion is idempotent: reprocessing a file overwrites its previous articles (same slugs)
- Metrics are recorded again on re-ingestion (double-counting is an accepted v1 trade-off)
- The `files.sha256` column is updated when the file is re-queued
