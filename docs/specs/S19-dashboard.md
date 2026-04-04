# S19 — Dashboard (CLI/TUI)

## Summary

Implement a CLI/TUI dashboard using `rich`/`textual` showing daemon status, wiki stats, real-time processing logs, and manual triggers for recompile, lint, and Q&A.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-28 | CLI/TUI dashboard: status, stats, processing logs | Should |
| FR-29 | Dashboard manual triggers: recompile, lint, Q&A | Should |

## Depends On

- **S08** — daemon status information
- **S10** — metrics for stats display
- **S05** — log stream for real-time display
- **S13** — lint command (triggered from dashboard)
- **S12** — Q&A (triggered from dashboard)

## Design References

- **Dashboard**: `docs/requirements.md` — Dashboard section (status, stats, log, controls)

## Acceptance Criteria

- [ ] **Status panel**: daemon health, queue depth, last processed file
- [ ] **Stats panel**: article/word counts, recent additions, orphan count
- [ ] **Log panel**: real-time agent actions with rationale
- [ ] **Controls**: manual triggers for recompile (`process --all`), lint, Q&A
- [ ] Built with `rich` (static) or `textual` (interactive TUI)
- [ ] Refreshes on an interval or on events
- [ ] Tests: unit tests for data formatting, widget rendering

## NFRs Applied

None beyond general testing (FR-18).
