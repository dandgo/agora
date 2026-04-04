# ADR-013: V1 Lint — Deterministic Rules Only

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-42

## Context

The original S13 spec included unbounded LLM-powered lint rules: "detect cross-article inconsistencies," "impute missing data," and "suggest follow-up questions." Each is a potentially infinite scope.

## Decision

V1 lint implements exactly 5 deterministic rules (no LLM calls):

| Rule | Check | Auto-fix? |
|------|-------|-----------|
| `broken-links` | `[[wikilinks]]` resolve to existing articles | No |
| `orphan-articles` | Every article referenced by at least one other | No |
| `empty-categories` | Every category has >= 2 articles | No |
| `missing-frontmatter` | All required fields present | No |
| `stale-backlinks` | `related` entries point to existing articles | Yes |

LLM-powered rules (contradiction detection, knowledge gap suggestions) are deferred to v2.

## Consequences

- Lint is fast, cheap ($0 LLM cost), and predictable
- Clear pass/fail criteria for each rule
- Bounded implementation scope — no risk of indefinite expansion
- V2 can add LLM rules without changing the v1 framework
