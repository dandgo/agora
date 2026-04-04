# S15 — Archive

## Summary

Implement `agora archive` — moves stale or orphaned articles to `wiki/_archive/`, removes them from indexes, and strips wikilinks to archived articles from remaining articles.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-24 | `agora archive` — move stale/orphaned articles to `wiki/_archive/` | Should |

## Depends On

- **S07** — wiki structure (articles, index, categories to scan)
- **S04** — file locking (archive is a write command)

## Design References

- **Archive**: `docs/requirements.md` — Archive section (criteria, behavior, dry-run)

## Acceptance Criteria

- [ ] **Stale criterion**: `status: stub` and not updated in N days (default: 180 via `archive.stale_days`)
- [ ] **Orphaned criterion**: every source in frontmatter has been retracted or deleted from `raw/`
- [ ] Move matched articles to `wiki/_archive/` preserving subdirectory structure
- [ ] Remove archived articles from `_index.md` and `_categories.md`
- [ ] Delete archived articles from FTS index: `DELETE FROM search_fts WHERE article_path = ?`
- [ ] Strip `[[wikilinks]]` to archived articles from remaining articles; leave `<!-- archived: title -->` comment
- [ ] `--dry-run` lists candidates without moving. **Note**: This is a simple skip-execution flag (if set, list candidates and exit without moving files). It is unrelated to S16's `DryRunWriter` abstraction, which suppresses LLM-driven wiki writes.
- [ ] Archived articles are not deleted — restore by moving back to `wiki/`
- [ ] Acquires write lock (S04)
- [ ] Tests: unit tests for stale/orphan detection, integration tests for full archive flow

## NFRs Applied

- **NFR-09** — Atomic writes for article updates
