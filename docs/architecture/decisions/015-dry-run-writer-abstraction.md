# ADR-015: DryRunWriter Abstraction for Testability

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: m-09, m-10

## Context

`agora dry-run` runs the full agent pipeline but suppresses wiki writes. Without a write abstraction, dry-run would need to mock scattered `open()` calls throughout the codebase. Additionally, dry-run still consumes LLM tokens (the LLM runs for real), so budget tracking writes to SQLite must still happen.

## Decision

S07 provides a `WikiWriter` interface. S16 (dry-run) provides a `DryRunWriter` that implements the same interface but discards output instead of writing to disk. This is the single mock point for testability.

Dry-run does NOT acquire the write lock (it doesn't write wiki files), but it DOES update the budgets table in SQLite (tokens consumed are real).

## Consequences

- Single abstraction point for all wiki writes
- Dry-run is trivially testable: inject `DryRunWriter`, verify no files created
- Budget tracking is honest: dry-run costs are tracked because LLM tokens are consumed
- The `WikiWriter` interface must be defined before S16 can be built
