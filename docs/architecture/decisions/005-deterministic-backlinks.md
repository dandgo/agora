# ADR-005: Deterministic Backlink Maintenance

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-06

## Context

Writing article A with `[[Link to B]]` requires updating article B's backlinks. If B's update fails, the system is inconsistent. The original design didn't separate LLM decisions from deterministic validation.

## Decision

Separate LLM thinking from deterministic execution:

1. **Agent (S06)** decides which articles to link to by inserting `[[wikilinks]]` in article body — this is the LLM's semantic decision
2. **Wiki writer (S07)** extracts wikilinks via regex, resolves paths, and updates target articles' `related` fields — all deterministic, no LLM

Backlink updates are **idempotent**: updating the same backlink multiple times produces the same result.

**On failure:** Article A is still marked `done`. Failed backlink update recorded as warning. Retried in next processing pass or periodic heal.

## Consequences

- Backlink updates are cheap, fast, and predictable (no LLM tokens consumed)
- Partial failures don't block the pipeline — warnings instead of errors
- The LLM never reasons about backlinks directly; it just writes wikilinks naturally
- A periodic "heal backlinks" sweep can fix any accumulated drift
