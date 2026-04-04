# S11 — CLI Search (FTS5)

## Summary

Implement `agora search <query>` — a deterministic, no-LLM search over wiki content using SQLite FTS5. The FTS index is populated by S07 (wiki writer) on each article write; S11 only queries the index and provides `--reindex` for manual rebuilds. Supports prefix queries and boolean operators.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-22 | CLI search over wiki content | Should |

## Depends On

- **S02** — SQLite `search_fts` virtual table
- **S07** — wiki structure (articles must exist to index); `--reindex` reuses S07's `update_fts()` function for each article

## Design References

- **Search vs. Ask**: `docs/requirements.md` — Search vs. Ask section (FTS5 details)
- **SQLite State Schema**: `docs/requirements.md` — `search_fts` table definition

## Acceptance Criteria

- [ ] FTS5 virtual table over: `article_path`, `title`, `tags`, `categories`, `body`
- [ ] Tokenizer: `porter unicode61`
- [ ] FTS index is populated by S07 on each article write (S11 does not own population — only querying and `--reindex`)
- [ ] `agora search <query>` returns ranked list: title, matched snippet, relevance score
- [ ] Supports prefix queries (e.g., `transform*`)
- [ ] Supports boolean operators: `AND`, `OR`, `NOT`
- [ ] No LLM call — purely deterministic local lookup
- [ ] Output formatted for terminal (truncated snippets, highlighted matches if possible)
- [ ] **Top N results configurable**: default N=10, override via `--limit N` flag. Q&A (S12) uses N=5 by default.
- [ ] **`agora search --reindex`**: Rebuild FTS index from disk (scan all articles in `wiki/`). Handles FTS drift after crash. **Must reuse S07's `update_fts()` function** for each article — not a separate FTS population implementation. **O-01 cross-reference**: This creates a direct function-level dependency on S07's `FileSystemWikiWriter.update_fts()`. S11 imports and calls this function, which is intentional to prevent FTS population divergence between normal writes and reindexing.
- [ ] Tests: unit tests for indexing, query parsing, ranking, boolean operators
- [ ] Tests: **FTS full-lifecycle integration test** — verify `agora search` returns results for an article written via S07's `WikiWriter`. This complements S07's FTS integration test by validating the CLI layer: S07 write → FTS populated → S11 `agora search` → results displayed.

## NFRs Applied

None beyond general testing (FR-18).
