# ADR-016: Provenance Dual-Authority Model

**Status**: Accepted
**Date**: 2026-04-04
**Findings**: L-08

## Context

Article provenance is tracked in two places: SQLite (`files` table) records file processing state, while YAML frontmatter (`sources` field) records which raw files contributed to each article. After a crash, these can diverge — SQLite might say a file is `done` but the corresponding article might not exist on disk.

## Decision

SQLite is the **authoritative source** for file processing state (pending/processing/done/failed). YAML frontmatter is the **authoritative source** for article-level provenance (which raw files contributed to the article).

These are complementary, not duplicative:
- SQLite `files` answers: "Was this raw file processed?"
- YAML `sources` answers: "Where did this article's content come from?"

**Reconciliation on startup:** During the daemon's catch-up scan (S08), if a file is marked `done` in SQLite but the corresponding article does not exist on disk, the file is re-queued for processing. This handles the crash scenario where SQLite was updated but the wiki write failed.

## Consequences

- Crash recovery is straightforward: re-process files whose articles are missing
- No need for cross-file transactional writes between SQLite and the filesystem
- Metrics may be double-counted on reprocessing (accepted trade-off for v1)
- The `search --reindex` command (S11) can rebuild FTS from disk if search index diverges
