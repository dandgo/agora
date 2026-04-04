# S10 — Token Budgets & Cost Tracking

## Summary

Implement per-file, daily, and session token/cost guardrails. Track structured metrics (tokens, cost, processing time) in SQLite. On budget exhaustion the daemon pauses (not exits), pending files remain queued, and the exhausted limit is logged.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-16 | Token budget and cost guardrails (per-file, daily, session) | Must |
| FR-19 | Structured metrics in SQLite: processing time, tokens, success/failure | Should |

## Depends On

- **S01** — config for budget thresholds (`per_file_max_tokens`, `daily_max_usd`, `session_max_usd`, `alert_threshold_pct`)
- **S02** — SQLite `metrics` and `budgets` tables

## Design References

- **Token Budget & Cost Guardrails**: `docs/requirements.md` — Token Budget & Cost Guardrails section
- **Observability**: `docs/requirements.md` — Observability section (metrics table)
- **SQLite State Schema**: `docs/requirements.md` — `metrics` and `budgets` tables

## Acceptance Criteria

- [ ] **Per-file guard**: max tokens (input + output) per raw file; reject before processing if estimate exceeds
- [ ] **Daily guard**: max USD per 24h rolling window tracked in `budgets` table
- [ ] **Session guard**: max USD per daemon run (start → stop)
- [ ] **Alerts**: warning logged at configurable threshold (default: 80%) of any limit
- [ ] On exhaustion: daemon pauses, pending files remain queued, log identifies exhausted limit
- [ ] Resume on budget reset (daily window rolls) or manual override
- [ ] **Metrics recording** per operation:
  - `tokens_input`, `tokens_output`
  - `estimated_cost_usd` (computed from token counts + model pricing)
  - `processing_time_ms` (wall-clock)
  - `articles_created`, `articles_updated`
- [ ] Rolling success/failure counts by time window
- [ ] Tests: unit tests for budget checking, threshold alerts, pause behavior, metrics recording

## NFRs Applied

- **NFR-13** — Per-operation cost tracking (tokens + estimated USD)
- **NFR-08** — Processing state tracked in SQLite
