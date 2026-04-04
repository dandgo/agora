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

## Architecture

### Enforcement Points

Budget checking happens at **two points** in the pipeline:

1. **Pre-processing estimate** (before S06a chunking): Estimate input tokens from `ConversionResult` content length. If the estimate exceeds `per_file_max_tokens` or would push daily/session totals over their limits, reject the file before any LLM calls. This is a conservative check using input tokens only (output is unknowable a priori).

2. **Running total per iteration** (during S06 agent loop): After each LLM call returns, S06a reports `tokens_input` and `tokens_output` in `LLMResponse`. S10 accumulates these against per-file, daily, and session budgets. If any budget is exceeded mid-processing, the agent is told to call `finish` with partial results on the next iteration.

### Daily Window Semantics

- **Daily = calendar-day UTC**: The daily window resets at `00:00:00 UTC` each day. The `budgets` table `window_start` is set to the current UTC date (`YYYY-MM-DD 00:00:00`).
- On each budget check, query `SELECT tokens_used, cost_usd FROM budgets WHERE scope = 'daily' AND window_start = <today_utc>`. If no row exists, create one with zeros.

### Pause/Resume Mechanics

- **Pause**: When any budget is exhausted, the daemon's main loop enters a polling state — it checks budget status every **60 seconds** (reuses `health_check_interval_seconds` from S09). Pending files remain in the queue. The daemon does NOT exit.
- **Resume**: Budget check passes when (a) daily window rolls over (new calendar day UTC), (b) session budget is not exhausted (session = daemon lifetime), or (c) manual reset via `agora budget reset`.
- **Manual override**: `agora budget reset [--scope daily|session|all]` zeroes the specified budget counters in SQLite. Requires no daemon restart — the next poll cycle picks up the reset.

### Local Model Limitation

Local models (Ollama, LM Studio) report `$0.0` cost. USD-based guards are ineffective for these. Token-based caps (`daily_max_tokens`, `session_max_tokens`) provide guardrails for local model users. S10 enforces both USD and token caps independently.

## Acceptance Criteria

- [ ] **Pre-processing estimate**: reject file before LLM calls if estimated input tokens exceed per-file limit or would push daily/session over budget
- [ ] **Running total enforcement**: accumulate actual tokens per iteration during agent loop; set `budget_tracker.is_exceeded` flag if budget exceeded mid-processing. S06 checks this flag before each iteration and calls `finish` with partial results if set. This is a cooperative boolean signal, NOT an exception (see S09 for the three distinct budget exhaustion paths).
- [ ] **Per-file guard**: max tokens (input + output) per raw file (`per_file_max_tokens`, default: 100,000)
- [ ] **Daily guard**: max USD and tokens per calendar-day UTC tracked in `budgets` table (`daily_max_usd`, `daily_max_tokens`)
- [ ] **Session guard**: max USD and tokens per daemon run, start → stop (`session_max_usd`, `session_max_tokens`)
- [ ] **Alerts**: warning logged at configurable threshold (default: 80%) of any limit
- [ ] On exhaustion: daemon pauses (polls every 60s), pending files remain queued, log identifies exhausted limit
- [ ] Resume on budget reset (daily window rolls at 00:00 UTC) or manual override
- [ ] **`agora budget reset`**: CLI command to zero budget counters (`--scope daily|session|all`, default: `all`)
- [ ] **Metrics recording** per operation:
  - `tokens_input`, `tokens_output`
  - `estimated_cost_usd` (computed from token counts + model pricing via `litellm.completion_cost()`)
  - `processing_time_ms` (wall-clock)
  - `articles_created`, `articles_updated`
- [ ] Rolling success/failure counts by time window
- [ ] Tests: unit tests for budget checking (pre-processing estimate and running total), threshold alerts, pause behavior, metrics recording
- [ ] Tests: unit tests for daily window rollover and manual reset

## NFRs Applied

- **NFR-13** — Per-operation cost tracking (tokens + estimated USD)
- **NFR-08** — Processing state tracked in SQLite
