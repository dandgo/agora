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

2. **Wiki writer (S07)** receives the agent's article and deterministically:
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

## Acceptance Criteria

- [ ] Article files written to `wiki/concepts/` and `wiki/sources/` with YAML frontmatter matching the schema
- [ ] Required frontmatter fields: `title`, `status`, `tags`, `sources`, `categories`, `date_created`, `date_modified`
- [ ] Optional fields: `related` (list of article paths), `confidence` (default: `medium`)
- [ ] Quality tiers: `stub` → `draft` → `complete`, upgraded incrementally by agent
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
- [ ] Categories exceeding ~30 articles spill into sub-indexes (`_cat_<category>.md`)
- [ ] Category management: agent consults `_categories.md` before creating new categories, prefers existing parents
- [ ] `agora init` seeds categories from `categories.seed` config
- [ ] **FTS index updated on article write**: insert or update `search_fts` with `article_path`, `title`, `tags`, `categories`, `body`
- [ ] All file writes use atomic pattern: write to temp file → `os.replace()` (not `os.rename()` on Windows)
- [ ] All file writes include `os.fsync()` before rename for durability
- [ ] `#tag` format (space-separated) declared in frontmatter
- [ ] Tests: unit tests for frontmatter generation, wikilink extraction, backlink idempotency, atomic writes
- [ ] Tests: unit tests for index updates (recent additions, category listings, spillover logic)
- [ ] Tests: integration test for backlink maintenance (article A → B → verify B's backlinks updated; if update fails, verify warning recorded)

## NFRs Applied

- **NFR-01** — Wiki is fully inspectable (plain markdown)
- **NFR-02** — No vector DB or embeddings
- **NFR-05** — Compatible with Obsidian as viewer
- **NFR-09** — Atomic writes (temp file + rename)
