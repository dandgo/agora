# S14 — Source Retraction

## Summary

Implement `agora retract <file>` — traces provenance in SQLite, finds wiki articles referencing the file, demotes single-source articles to stub, rewrites multi-source articles excluding the retracted source, updates indexes and backlinks, and moves the raw file to `raw/_retracted/`.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-25 | `agora retract <file>` traces provenance, flags/rewrites affected articles | Should |

## Depends On

- **S02** — SQLite state for provenance lookup
- **S06** — agent for rewriting multi-source articles
- **S07** — wiki structure for index/backlink updates
- **S04** — file locking (retract is a write command)

## Design References

- **Source Retraction**: `docs/requirements.md` — Source Retraction section (full algorithm)

## Acceptance Criteria

- [ ] Look up content hash and provenance in SQLite
- [ ] Find wiki articles referencing the file: first query `file_articles` table (S02) for O(1) lookup; fall back to filesystem scan of all articles' YAML frontmatter `sources` fields if `file_articles` has no entries (backward compatibility). ADR-016: YAML frontmatter is authoritative for article-level provenance.
- [ ] **Single-source articles**: demote to `stub`, add `[retracted source]` notice
- [ ] **Multi-source articles**: rewrite excluding retracted source via a **single LLM completion call** (not the full ReAct agent loop). The retraction-rewrite prompt provides the LLM with: the existing article content, the source being retracted, and instructions to rewrite the article using only the remaining sources. This is a simpler operation than ingestion — no tool registry, no reflection step, no multi-iteration loop. The prompt template is defined in S14 (not S06's standard ingestion prompt). S06a's `LLMClient` is used for the LLM call, but S06's agent loop is not invoked.
- [ ] Delete retracted articles from FTS index: `DELETE FROM search_fts WHERE article_path = ?`
- [ ] Update `_index.md` and backlinks
- [ ] Move raw file to `raw/_retracted/`
- [ ] `raw/_retracted/` auto-created if needed
- [ ] Acquires write lock (S04)
- [ ] Budget tracking for any LLM rewrites (S10)
- [ ] Tests: unit tests for provenance lookup, integration tests for single/multi-source retraction

## NFRs Applied

- **NFR-09** — Atomic writes for article updates
- Per **ADR-016** — provenance dual-authority (SQLite for processing state, YAML for article provenance)
