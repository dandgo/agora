# S16 — Dry-Run Preview

## Summary

Implement `agora dry-run <file>` (aliased as `agora process --dry-run <file>`) — previews agent actions (articles that would be created/updated, wikilinks, index changes) without writing any files.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-26 | `agora dry-run <file>` previews actions without writing | Should |

## Depends On

- **S06** — agent (runs the full pipeline but suppresses writes)
- **S07** — wiki structure (to show what would change)

## Design References

- **CLI Commands**: `docs/requirements.md` — `agora dry-run <file>`, `agora process --dry-run <file>`

## Acceptance Criteria

- [ ] `agora dry-run <file>` runs the full agent pipeline for the file
- [ ] `agora process --dry-run <file>` is an alias for the same command
- [ ] All writes suppressed — no files created, modified, or moved
- [ ] Output shows: articles that would be created/updated, wikilinks that would be added, index changes
- [ ] Shows estimated token usage and cost
- [ ] Does not acquire write lock (read-only for wiki files). **Note**: LLM tokens are consumed and budget table is updated — this is a write to SQLite but not to wiki files.
- [ ] Budget tracking: tokens consumed by the LLM call still count (the LLM does run)
- [ ] **Write abstraction**: Uses a `DryRunWriter` that implements the same interface as S07's `WikiWriter` but discards output instead of writing to disk. Single mock point for testability. **`DryRunWriter` suppresses ALL side effects**: no filesystem writes AND no FTS index updates. Only budget/metrics writes to SQLite are permitted (since LLM tokens are actually consumed).
- [ ] **Search during dry-run**: The agent's `search_wiki` tool queries the current FTS index (reflecting the real wiki state, not hypothetical writes from the dry-run). This is consistent with "preview" semantics — dry-run shows what would happen given the current wiki state.
- [ ] Tests: integration test confirming no files are written

## NFRs Applied

None beyond general testing (FR-18).
