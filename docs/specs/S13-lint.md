# S13 — Lint & Health Checks

## Summary

Implement `agora lint` — deterministic rule-based checks that validate link integrity, detect orphan articles, flag empty categories, verify frontmatter completeness, and clean stale backlinks. V1 uses 5 fixed rules with no LLM calls (see ADR-013). LLM-powered rules (contradiction detection, missing cross-references, knowledge gap suggestions) are deferred to v2.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-23 | Periodic lint passes for consistency | Should |

## Depends On

- **S07** — wiki structure (articles, index, categories to lint)
- **S04** — file locking (conditional — only required when `stale-backlinks` auto-fix is enabled; read-only lint modes bypass the lock)

> **Note**: S06 dependency removed for v1. V1 lint has zero LLM calls (ADR-013). LLM-powered rules (v2) will add S06 as a dependency.

## Design References

- **Linting / Health Checks**: `docs/requirements.md` — Linting / Health Checks section
- **Backlink Maintenance**: `docs/requirements.md` — periodic sweep for missing cross-references
- **Category Management**: `docs/requirements.md` — lint flags categories with <2 articles

## Architecture

### V1 Fixed Rule Set

To prevent scope creep, v1 lint implements a **fixed set of 5 rules**. Each rule has a clear pass/fail criterion:

| Rule | Check | Auto-fix? | LLM? |
|------|-------|-----------|------|
| `broken-links` | Every `[[wikilink]]` in article body resolves to an existing article | No (report only) | No |
| `orphan-articles` | Every article is referenced by at least one other article or index | No (report only) | No |
| `empty-categories` | Every category in `_categories.md` has ≥2 articles | No (report only) | No |
| `missing-frontmatter` | Every article has all required frontmatter fields (title, status, tags, sources, categories, date_created, date_modified) | No (report only) | No |
| `stale-backlinks` | Every entry in an article's `related` field points to an existing article | Yes (remove stale entries) | No |

**Key constraint:** V1 lint rules are **deterministic** (no LLM calls). This makes them fast, cheap, and predictable. LLM-powered rules (contradictions, follow-up questions, imputation) are deferred to v2.

**Future rules (not v1):** cross-article contradiction detection, missing cross-reference discovery (new links between existing articles), knowledge gap suggestions. These require LLM calls and are unbounded in scope.

## Acceptance Criteria

- [ ] `agora lint` runs a full scan of wiki articles
- [ ] **V1 rule set is fixed at 5 deterministic rules** (no LLM calls): broken-links, orphan-articles, empty-categories, missing-frontmatter, stale-backlinks
- [ ] **broken-links**: flag `[[wikilinks]]` that don't resolve to existing articles
- [ ] **orphan-articles**: flag articles not referenced by any other article or index
- [ ] **empty-categories**: flag categories in `_categories.md` with fewer than 2 articles
- [ ] **missing-frontmatter**: flag articles missing required frontmatter fields
- [ ] **stale-backlinks**: flag and optionally auto-fix `related` entries pointing to non-existent articles
- [ ] Auto-fix only for `stale-backlinks` (remove dead entries); all other rules report only
- [ ] Acquires write lock (S04) only when `stale-backlinks` auto-fix is enabled. Read-only lint (all other rules, or `stale-backlinks` in report-only mode) bypasses the lock entirely (O-04 fix).
- [ ] Budget tracking applies (S10) — though v1 rules cost $0 (no LLM)
- [ ] Output: report of findings (terminal, one line per violation); `--json` for machine-readable
- [ ] Exit code: 0 if no violations, 1 if violations found
- [ ] **Backlink discovery** (for `orphan-articles` rule): scan all articles in `wiki/concepts/` and `wiki/sources/`, build a set of all referenced paths from `[[wikilinks]]` in body + `related` in frontmatter. Articles not in this set are orphans. This is a full filesystem scan (no LLM).
- [ ] **Partial failure recovery**: if lint fails mid-scan (e.g., crash during stale-backlinks auto-fix), already-fixed articles are persisted (atomic writes). Un-fixed articles are unchanged. Idempotent re-run is the recovery strategy.
- [ ] Tests: unit tests for each rule with known-good and known-bad wiki state
- [ ] Tests: integration test for stale-backlinks auto-fix

## NFRs Applied

- **NFR-09** — Atomic writes for any auto-fixes
- Per **ADR-013** — deterministic lint rules only in v1 (no LLM calls)
