# ADR-008: No Cross-File Atomicity — Idempotent Reprocessing

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-15, M-16

## Context

Processing a single raw file produces multiple wiki writes: article(s), backlinks, `_index.md`, `_categories.md`, FTS index, SQLite state. Each write is atomic individually, but a crash between steps leaves the system partially updated.

## Decision

Accept partial updates and rely on **idempotent reprocessing** for recovery:

- **Write ordering**: Articles first → backlinks → indexes → FTS → SQLite state (last)
- **On crash after articles but before SQLite**: Articles exist on disk, but SQLite still says `processing`. On restart, file is re-queued and reprocessed — articles overwritten (idempotent).
- **Metrics double-counting**: Accepted trade-off. Reprocessing records metrics again. Accuracy of cost tracking vs. complexity of transactional writes.
- **FTS drift**: If crash after article write but before FTS update, `search --reindex` rebuilds FTS from disk.

**Not implemented in v1:** A write-ahead log for wiki writes could provide cross-file atomicity, but the complexity is not justified for a single-user system where crashes are rare.

## Consequences

- No transactional complexity for wiki writes
- Rare crash scenarios may double-count metrics (~dollars of LLM cost)
- FTS can drift from filesystem state; `search --reindex` is the manual fix
- The system is always recoverable: restart the daemon and it self-heals
