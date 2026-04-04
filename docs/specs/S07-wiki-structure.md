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

## Acceptance Criteria

- [ ] Article files written to `wiki/concepts/` and `wiki/sources/` with YAML frontmatter matching the schema
- [ ] Required frontmatter fields: `title`, `status`, `tags`, `sources`, `categories`, `date_created`, `date_modified`
- [ ] Optional fields: `related`, `confidence` (default: `medium`)
- [ ] Quality tiers: `stub` → `draft` → `complete`, upgraded incrementally by agent
- [ ] Confidence scoring: `high`/`medium`/`low` based on source credibility
- [ ] `[[wikilinks]]` used for all cross-references (not standard markdown links)
- [ ] On write: scan article for concept matches → insert wikilinks, update `related` in both directions
- [ ] `_index.md` auto-maintained: recent additions (last 20), by-category listings with summaries
- [ ] `_categories.md` maintained as hierarchical taxonomy
- [ ] Categories exceeding ~30 articles spill into sub-indexes (`_cat_<category>.md`)
- [ ] Category management: agent consults `_categories.md` before creating new categories, prefers existing parents
- [ ] `agora init` seeds categories from `categories.seed` config
- [ ] All file writes use atomic pattern: write to temp file → `os.rename()`
- [ ] `#tag` format declared in frontmatter
- [ ] Tests: unit tests for frontmatter generation, wikilink insertion, index updates, atomic writes

## NFRs Applied

- **NFR-01** — Wiki is fully inspectable (plain markdown)
- **NFR-02** — No vector DB or embeddings
- **NFR-05** — Compatible with Obsidian as viewer
- **NFR-09** — Atomic writes (temp file + rename)
