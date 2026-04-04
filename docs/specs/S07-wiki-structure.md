# S07 — Wiki Structure & Article Schema

## Summary

Implement the wiki output layer: article creation with YAML frontmatter, bidirectional `[[wikilinks]]`, auto-maintained master index (`_index.md`), hierarchical category tree (`_categories.md`), and article quality tiers. All writes use atomic temp-file + rename.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-10 | Bidirectional `[[wikilinks]]` between related articles | Must |
| FR-11 | Auto-maintained master index with summaries | Must |
| FR-12 | Hierarchical concept categorization | Must |
| FR-13 | Article quality tiers: stub → draft → complete | Should |

## Depends On

- **S01** — config for wiki path
- **S06** — agent produces the content; this ticket handles writing it

## Design References

- **Knowledge Store**: `docs/requirements.md` — Knowledge Store section (directory layout)
- **Article Schema**: `docs/requirements.md` — Article Schema section (YAML frontmatter, fields, confidence scoring)
- **Index Structure**: `docs/requirements.md` — Index Structure section (`_index.md`, sub-indexes, category management)
- **Backlink Maintenance**: `docs/requirements.md` — Backlink Maintenance section (on-write + periodic sweep)
- **Wiki Format**: `docs/requirements.md` — Wiki Format section (Obsidian compatibility)

## Architecture

### Backlink Maintenance Strategy

**Problem:** Writing article A with `[[Link to B]]` requires updating article B's backlinks. If that update fails, A is written but B is not updated — inconsistent state.

**Solution: Separation of LLM thinking from deterministic validation**

1. **Agent (S06)** produces article content. Wikilinks are the agent's semantic decisions (e.g., "this concept links to that one"). The agent's output is the authoritative source of which articles are related.

2. **Wiki writer (S07)** is called immediately during the agent's ReAct loop (per tool call, not batched post-loop) and deterministically:
   - Extracts all `[[wikilink]]` from the body
   - Resolves each wikilink to an actual article path (or marks as new)
   - For each valid wikilink, updates the target article's `related` field
   - Updates are atomic per article (temp file + rename)

3. **Backlink updates are idempotent:**
   - Updating article B's `related` field multiple times with the same backlink produces the same result
   - No unique constraint on backlinks — duplicates are tolerated (or de-duplicated on read)
   - If the network is interrupted mid-update, retrying is safe

4. **Failure recovery:**
   - If updating backlink B fails: mark article A's write as `done` (A was written to disk), but record a warning in `AgentResult.warnings` (or SQLite `metrics.warnings`)
   - Backlink update is then retried in a separate pass (e.g., daemon runs a periodic "heal backlinks" task)
   - Wikilink resolution failures (link to non-existent article) are also warnings, not errors

5. **No LLM involved in backlink updates:**
   - Extraction of wikilinks from markdown: regex or naive parsing
   - Path resolution: exact match against existing articles
   - Update: deterministic merge of `related` field (no LLM re-reasoning)

### Index Maintenance

**`_index.md`** is maintained on every article write:
- Recent additions: append new articles to "Recent" section
- By-category listings: update category entry with new article
- Summaries: one-line summary from frontmatter `summary` field (agent provides this)

**`_categories.md`** is updated when a new category is first encountered. Categories are hierarchical (e.g., `Concepts > AI > LLMs`). The agent consults `_categories.md` before creating a new category — prefers existing parents.

**FTS index** (`search_fts`) is updated by the wiki writer when an article is written:
- Insert or update row with `article_path`, `title`, `tags`, `categories`, `body`
- Tokenizer: `porter unicode61` (standard for English search)
- **S07 owns the FTS population trigger** — S02 creates the table, S11 queries it, but S07 inserts/updates rows on every article write

### Atomic Write Pattern

All wiki file writes (articles, `_index.md`, `_categories.md`) use this pattern:

```python
import contextlib
import os
import tempfile
from pathlib import Path

def atomic_write(target: Path, content: str) -> None:
    """Write content to target atomically."""
    # 1. Write to temp file in SAME directory (same filesystem guarantee)
    fd, tmp_path = tempfile.mkstemp(
        dir=target.parent,
        prefix=f".{target.name}.",
        suffix=".tmp"
    )
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())  # Durability: ensure data hits disk
        # 2. Atomic rename (os.replace works cross-platform, overwrites existing)
        os.replace(tmp_path, target)
    except Exception:
        # Clean up temp file on failure
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp_path)
        raise
```

**Key guarantees:**
- `os.fsync()` before rename ensures data is durable (not just in OS buffer)
- Temp file in same directory as target guarantees same filesystem (required for atomic rename)
- `os.replace()` (not `os.rename()`) overwrites target atomically on all platforms including Windows
- On failure: temp file cleaned up, target file unchanged

**Shared utility (O-02 fix):** `atomic_write()` is defined in `agora.util` (built in S01, Phase 0). Uses `atomic_write()` from `agora.util` (see S01 for the canonical implementation). No changes to the implementation. All call sites (S08, S13, S14, S15, S17) import from `agora.util` directly. This is the single implementation of NFR-09.

### WikiWriter Protocol

S07 defines a `WikiWriter` protocol that encapsulates all wiki write operations. This is the interface consumed by S06's tool execution and implemented by S16's `DryRunWriter` for preview mode.

```python
from typing import Protocol
from pathlib import Path

class SourceEntry(TypedDict):
    file: str                       # relative path under raw/
    date_ingested: str              # ISO 8601

ArticleStatus = Literal["stub", "draft", "complete"]
ConfidenceLevel = Literal["high", "medium", "low"]

class ArticleFrontmatter(TypedDict, total=False):
    title: Required[str]
    status: Required[ArticleStatus]
    tags: Required[list[str]]
    sources: Required[list[SourceEntry]]  # aligned with requirements.md schema
    categories: Required[list[str]]
    date_created: Required[str]     # ISO 8601
    date_modified: Required[str]    # ISO 8601
    related: list[str]              # optional — article paths
    confidence: ConfidenceLevel     # optional — defaults to "medium"

class WikiWriter(Protocol):
    def write_article(self, path: Path, frontmatter: ArticleFrontmatter, body: str) -> WriteResult: ...
    def update_index(self, entries: list[IndexEntry]) -> WriteResult: ...
    def update_categories(self, categories: list[str]) -> None: ...
    def update_backlinks(self, article_path: Path, wikilinks: list[str]) -> None: ...
    def update_fts(self, article_path: Path, title: str, tags: str, categories: str, body: str) -> None: ...
```

The default implementation (`FileSystemWikiWriter`) uses `atomic_write()` for all file operations. S16's `DryRunWriter` implements the same protocol but logs planned writes instead of executing them (see ADR-015).

**Internal call chain:** `write_article()` internally calls `update_backlinks()` and `update_fts()` after writing the article file. These are implementation details — the agent (S06) only calls `write_article` and `update_index` as tools. The agent does NOT call `update_backlinks` or `update_fts` directly.

**Frontmatter validation (P-05 fix):** Before writing, `write_article()` validates `frontmatter` programmatically — not just via the agent's reflection step (which is an LLM self-check). Validation checks: (1) all `Required` keys present (`title`, `status`, `tags`, `sources`, `categories`, `date_created`, `date_modified`), (2) `status` is one of `stub`/`draft`/`complete`, (3) `confidence` is one of `high`/`medium`/`low` if present, (4) `tags` and `sources` are non-empty lists. On validation failure, raise a tool error (not fatal) with the specific missing/invalid fields, giving the agent a retry opportunity. This is a ~10-line validation function, not a schema library.

### Cross-File Write Ordering

When the agent processes a file, S07 writes multiple files in sequence:
1. Article `.md` file(s) — the primary output
2. Backlink updates to related articles
3. `_index.md` update
4. `_categories.md` update
5. FTS index update (SQLite)
6. SQLite state update (`files.status = 'done'`, metrics recorded)

**There is no cross-file atomicity.** Each file write is atomic individually, but a crash between steps leaves the system partially updated. This is acceptable because:

- **Idempotent reprocessing**: If the daemon restarts, files stuck in `processing` are re-queued (S02 startup recovery). Reprocessing overwrites partial results.
- **Write ordering matters**: Articles are written first (step 1), then indexes (steps 3-4), then SQLite state (step 6). This ensures:
  - If crash after step 1 but before step 6: article exists on disk but SQLite still says `processing`. On restart, file is reprocessed — article is overwritten (idempotent), indexes are rebuilt.
  - If crash after step 6: everything is consistent.
- **Metrics double-counting**: If a file is reprocessed after a crash, metrics are recorded again. This is a known trade-off — accuracy of cost tracking vs. complexity of transactional writes. Acceptable for v1.
- **FTS consistency**: If crash after article write but before FTS update, search index is stale for that article. The `search --reindex` command (S11) can rebuild FTS from disk. Not a data loss scenario.

**Future improvement (not v1):** A write-ahead log (WAL-style) for wiki writes could provide cross-file atomicity. Record the planned writes in SQLite first, then execute them, then mark as complete. On crash recovery, replay the log.

## Acceptance Criteria

- [ ] Article files written to `wiki/concepts/` and `wiki/sources/` with YAML frontmatter matching the schema
- [ ] Required frontmatter fields: `title`, `status`, `tags`, `sources`, `categories`, `date_created`, `date_modified`
- [ ] Optional fields: `related` (list of article paths), `confidence` (default: `medium`)
- [ ] Quality tiers: `stub` → `draft` → `complete`, upgraded incrementally by agent. **Upgrade heuristics** (agent uses these as guidance, not rigid rules): `stub` = single source + body < 200 words; `draft` = single source + body >= 200 words, OR multiple sources but missing cross-references; `complete` = multiple sources + body >= 200 words + no broken wikilinks. The agent may override these heuristics with justification in the reflection step.
- [ ] Confidence scoring: `high`/`medium`/`low` based on source credibility
- [ ] `[[wikilinks]]` used for all cross-references in article body (not standard markdown links)
- [ ] **Wikilink extraction**: on write, scan article body for `[[...]]` patterns (deterministic regex, no LLM)
- [ ] **Wikilink resolution**: for each extracted wikilink, resolve to article path (exact title match) or mark as new/invalid
- [ ] **Backlink updates are idempotent**: updating an article's `related` field with the same backlink multiple times is safe
- [ ] **Backlink update failure handling**: if updating backlink B fails, article A still marked as `done`, failure recorded as warning, backlink update retried in next pass
- [ ] **No LLM in backlink updates**: extraction, resolution, and updates are deterministic (agent provides the semantic decisions via wikilinks)
- [ ] **Separation of concerns**: agent decides which articles to link to (LLM); S07 implements the linking deterministically
- [ ] `_index.md` auto-maintained: recent additions (last 20), by-category listings with summaries
- [ ] `_categories.md` maintained as hierarchical taxonomy (e.g., "Concepts > AI > LLMs")
- [ ] Categories exceeding 30 articles spill into sub-indexes (`_cat_<category>.md`)
- [ ] Category management: agent consults `_categories.md` before creating new categories, prefers existing parents
- [ ] `agora init` creates minimal placeholder `_categories.md`; S07 provides `seed_categories()` utility for full seeding from `config.categories.seed`
- [ ] **FTS index updated on article write**: S07 owns the FTS population trigger — insert/update `search_fts` on every article write. S02 creates the table, S11 queries it.
- [ ] **Atomic write utility**: `atomic_write(target, content)` defined in `agora.util` (S01, Phase 0); S07 re-exports for convenience. S13, S14, S15, S17 import from `agora.util` directly.
- [ ] **`file_articles` tracking (C-03 fix)**: S08's orchestrator (not WikiWriter) populates the `file_articles` table. After each `write_article` call returns a `WriteResult`, S08 inserts a row into S02's `file_articles` table mapping the current raw `file_id` to the article path written. This design keeps WikiWriter stateless (it does not need to know which raw file is being processed) while ensuring the mapping is always recorded. The orchestrator knows both the raw file ID and the article path from the `WriteResult`. This enables O(1) reconciliation during S08 catch-up scan and efficient retraction (S14).
- [ ] **Temp file same directory**: temp files created in same directory as target (same-filesystem guarantee for atomic rename)
- [ ] **os.fsync() before rename**: all writes flush to disk before atomic rename for durability
- [ ] **os.replace() not os.rename()**: cross-platform atomic overwrite (Windows compatible)
- [ ] **Temp file cleanup on failure**: if write fails, temp file is removed, target unchanged
- [ ] **Write ordering documented**: articles first → backlinks → indexes → FTS → SQLite state (last)
- [ ] **Crash recovery acknowledged**: no cross-file atomicity; idempotent reprocessing handles partial writes
- [ ] **Metrics double-counting**: documented as accepted trade-off for v1 (reprocessing records metrics again)
- [ ] **FTS drift recovery**: `search --reindex` (S11) can rebuild FTS from disk if stale
- [ ] `#tag` format (space-separated) declared in frontmatter
- [ ] Tests: unit tests for frontmatter generation, wikilink extraction, backlink idempotency
- [ ] Tests: unit tests for atomic_write (verify fsync called, temp cleanup on failure, cross-platform replace)
- [ ] Tests: unit tests for index updates (recent additions, category listings, spillover logic)
- [ ] Tests: integration test for backlink maintenance (article A → B → verify B's backlinks updated; if update fails, verify warning recorded)
- [ ] Tests: integration test for write ordering (simulate crash at each step, verify recovery)
- [ ] Tests: **FTS full-lifecycle integration test** — write an article via `WikiWriter.write_article()`, verify FTS row populated, query via S02's `query_fts()`, verify results returned with correct path/title/snippet. This validates the full chain: S07 write → FTS populated → S02 query → results.
- [ ] Tests: **NFR-04 enforcement** — static analysis test (or ruff lint rule) that scans for `open()` calls writing to `wiki/` paths outside of `WikiWriter`. Prevents violations of the "LLM sole author" constraint.

## NFRs Applied

- **NFR-01** — Wiki is fully inspectable (plain markdown)
- **NFR-02** — No vector DB or embeddings
- **NFR-05** — Compatible with Obsidian as viewer
- **NFR-06** — No article version history: old versions are replaced on rewrite (negative constraint — S07 must NOT preserve old versions)
- **NFR-09** — Atomic writes (temp file + rename). S07 provides `atomic_write()` as a shared utility — S13, S14, S15 reuse it for their wiki modifications.

## Implementation Notes

- **Category seeding**: `agora init` (S01) creates a minimal placeholder `_categories.md` (YAML header only). S07 provides a `seed_categories(categories: list[str])` utility function that writes the full category structure from `config.categories.seed`. This avoids coupling S01 (Phase 0) to S07's file format (Phase 2).
- **Type ownership**: `WriteResult` and `IndexEntry` are defined in S06's types module (as part of the agent's output contract) and imported by S07. `ArticleFrontmatter`, `SourceEntry`, `ArticleStatus`, and `ConfidenceLevel` are defined in S07 and imported by S06.
- **Dual responsibility**: S07 defines both the wiki schema (data contract: frontmatter fields, wikilink format, index structure) and the wiki writer (I/O implementation). Other specs depend on the schema; only S07 implements the writer. If this becomes unwieldy, the schema could be extracted into a separate document, but for v1 they live together.
