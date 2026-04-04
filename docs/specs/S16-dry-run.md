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
- [ ] Does not acquire write lock (read-only operation)
- [ ] Budget tracking: tokens consumed by the LLM call still count (the LLM does run)
- [ ] Tests: integration test confirming no files are written

## NFRs Applied

None beyond general testing (FR-18).
