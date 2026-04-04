# ADR-012: Bounded Context per Operation (Not O(1))

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-39, M-40

## Context

NFR-03 originally stated "O(1) context per operation relative to wiki size." This is technically incorrect — `_index.md` grows with wiki size. The requirement was also not testable as stated.

## Decision

Rewrite NFR-03 as "bounded context": context tokens per operation must not exceed `index_overhead` (capped at 2,000 tokens via sub-index spillover) + related articles (capped at 5 articles) regardless of wiki size.

**Testable criterion:** Measure context tokens for a 10-article wiki vs. a 1,000-article wiki; difference must be <10%.

The S06a chunking engine caps `index_overhead` at 2,000 tokens. If indexes exceed this, only category-level index is loaded, not per-category listings.

## Consequences

- Honest about the actual scaling behavior (bounded, not constant)
- Testable with concrete thresholds
- Sub-index spillover at ~30 articles per category keeps index size manageable
- The cap may need tuning as real wikis are built — 2,000 tokens is a starting point
