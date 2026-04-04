# S13 — Lint & Health Checks

## Summary

Implement `agora lint` — periodic LLM sweeps that detect cross-article inconsistencies, discover missing cross-references, validate link integrity, impute missing data, and suggest follow-up questions. Also flags categories with fewer than 2 articles for potential merge.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-23 | Periodic lint passes for consistency | Should |

## Depends On

- **S06** — agent/LLM for consistency analysis
- **S07** — wiki structure (articles, index, categories to lint)
- **S04** — file locking (lint is a write command)

## Design References

- **Linting / Health Checks**: `docs/requirements.md` — Linting / Health Checks section
- **Backlink Maintenance**: `docs/requirements.md` — periodic sweep for missing cross-references
- **Category Management**: `docs/requirements.md` — lint flags categories with <2 articles

## Acceptance Criteria

- [ ] `agora lint` runs a full scan of wiki articles
- [ ] Detect cross-article inconsistencies (contradicting claims) and impute missing data
- [ ] Discover new cross-references (links to articles created after the referrer)
- [ ] Validate link integrity — flag broken `[[wikilinks]]`
- [ ] Flag categories with fewer than 2 articles for potential merge
- [ ] Suggest follow-up questions for knowledge gaps
- [ ] Acquires write lock (S04) since it may update articles
- [ ] Budget tracking applies (S10)
- [ ] Output: report of findings (terminal), optionally auto-fix what it can
- [ ] Tests: integration tests with mock LLM for lint findings

## NFRs Applied

- **NFR-09** — Atomic writes for any auto-fixes
