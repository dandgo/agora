# S12 — Q&A System

## Summary

Implement `agora ask "<question>"` — LLM-powered Q&A that uses FTS to narrow candidates, then has the agent read and follow wikilinks to synthesize an answer with source citations. Answers optionally persist back into the wiki (accretion).

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-20 | Q&A interface against wiki content | Should |
| FR-21 | Q&A outputs persisted into wiki | Should |

## Depends On

- **S06** — agent/LLM integration for answer synthesis
- **S11** — FTS search to narrow candidate articles

## Design References

- **Q&A System**: `docs/requirements.md` — Q&A System section
- **Search vs. Ask**: `docs/requirements.md` — `agora ask` flow (FTS → agent reads → synthesize → persist)

## Acceptance Criteria

- [ ] `agora ask "<question>"` triggers LLM-powered Q&A
- [ ] FTS narrows candidate articles (top N by relevance)
- [ ] Agent reads candidates, follows `[[wikilinks]]` as needed for deeper context
- [ ] LLM synthesizes answer with source citations (wikilinks to articles used)
- [ ] Output formats: markdown to terminal (default)
- [ ] Answer persistence: optionally writes answer back into wiki as a new or updated article
- [ ] Persistence controlled by config or CLI flag (e.g., `--persist`). If `--persist`, acquire write lock (S04) before writing to wiki.
- [ ] **Answer article schema (A-05 fix)**: Persisted answers are written to `wiki/qa/<slug>.md` (separate directory from ingestion-created articles, avoiding namespace collisions with `wiki/concepts/`). Frontmatter includes: `title` (the question, rephrased as a statement), `status: complete`, `confidence: medium`, `tags: [qa]`, `sources` (list of article paths consulted), `categories: ["Q&A"]`, `date_created`, `date_modified`. Body contains the synthesized answer with `[[wikilinks]]` to source articles. S06's path validation allows `wiki/qa/` as a valid prefix alongside `wiki/concepts/` and `wiki/sources/`. The `wiki/qa/` directory is auto-created by `agora init` (S01).
- [ ] **Wikilink traversal depth (AG-04 fix)**: Agent follows up to N levels of `[[wikilinks]]` from initial FTS candidates (configurable via `processing.max_qa_depth`, default 2). Maximum articles read per query: 10 (configurable via `processing.max_qa_articles`, default 10). **Traversal strategy: BFS** — the agent reads top-N FTS results first (depth 0), then follows wikilinks from those articles (depth 1), then wikilinks from depth-1 articles (depth 2), etc. Within each depth level, articles are ordered by FTS relevance (depth 0) or by frequency of incoming wikilinks (depth 1+). The agent stops when either the depth limit or article limit is reached, whichever comes first. BFS ensures broad coverage before deep exploration.
- [ ] **Context overflow handling**: If total article content from BFS traversal exceeds `available_tokens` (from S06a budget), articles are truncated oldest/lowest-depth first — depth-2 articles are reduced to their frontmatter `summary` field only, then depth-1, until total fits within the context window. This ensures the most relevant articles (depth 0, direct FTS hits) are preserved in full.
- [ ] Budget tracking applies to Q&A operations (S10)
- [ ] Tests: integration tests with mock LLM for question → answer flow

## NFRs Applied

- **NFR-03** — O(1) context (agent reads only relevant articles, not entire wiki)
- **NFR-04** — LLM is sole author of persisted answers
