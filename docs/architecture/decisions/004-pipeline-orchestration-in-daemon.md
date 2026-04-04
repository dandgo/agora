# ADR-004: Pipeline Orchestration Owned by Daemon

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: C-09

## Context

The ingest sequence (detect file → convert → check budget → run agent → write wiki → update FTS → update SQLite) was split across S06/S07/S08/S09/S10 with no single spec owning the call graph.

## Decision

S08 (Daemon Lifecycle) owns the end-to-end pipeline orchestration. The exact sequence:

1. S04: Acquire file lock
2. S02: Set file status = `processing`
3. S03: Format conversion (raw → markdown)
4. S10: Check token budget
5. S06a: Chunk content if needed
6. S06: Run ReAct agent
7. S07: Write articles to wiki + update indexes + update FTS
8. S02: Record metrics, set status = `done`
9. S04: Release file lock

Each downstream spec (S03, S06, S07, etc.) owns its implementation. S09 owns error classification. S08 owns the sequence.

## Consequences

- Single source of truth for the processing pipeline
- `agora process <file>` reuses the same orchestration without requiring the daemon
- Adding a new pipeline step requires modifying S08's call graph
- Error handling is centralized: S09 decides retry/fail, S08 acts on it
