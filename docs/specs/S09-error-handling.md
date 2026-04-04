# S09 — Error Handling & Resilience

## Summary

Implement retry with exponential backoff for transient LLM failures, dead-letter queue for files that exhaust retries, and offline resilience (queue during outage, health-check poll, resume on reconnect).

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-08 | Configurable retry with exponential backoff for transient LLM failures | Must |
| FR-09 | Dead-letter queue: files failing max retries moved to `raw/_failed/` with error log | Must |

## Depends On

- **S01** — config for `max_retries`, `retry_backoff_base_seconds`, `health_check_interval_seconds`
- **S02** — SQLite state for retry count and error tracking
- **S08** — daemon lifecycle (error handling integrates into the processing loop)

## Design References

- **Error Handling & Recovery**: `docs/requirements.md` — Error Handling & Recovery section
- **Offline Resilience**: `docs/requirements.md` — Offline Resilience section
- **SQLite State Schema**: `docs/requirements.md` — `files` table (`retries`, `error`, `status`)

## Acceptance Criteria

- [ ] Exponential backoff: delay = `retry_backoff_base_seconds` * 2^attempt (configurable base, default: 2s)
- [ ] Max retries configurable (default: 3)
- [ ] On transient LLM failure: increment `retries`, update `error`, keep status `pending`
- [ ] On max retries exhausted: move file to `raw/_failed/`, write error log alongside, set status `failed`
- [ ] `raw/_failed/` directory auto-created if needed
- [ ] **Offline resilience**:
  - New files queued as `pending` in SQLite when LLM unreachable
  - Health-check poll every `health_check_interval_seconds` (default: 60)
  - Resume processing on successful probe
  - Daemon stays alive — log warning on failure, notice on recovery
- [ ] Distinguish transient errors (network, rate limit, server error) from permanent errors (invalid API key, malformed request)
- [ ] **Filesystem failure handling**:
  - `OSError` / `IOError` during wiki writes: classify as permanent for this file (mark `failed` with error detail)
  - Disk full (`errno.ENOSPC`): log at CRITICAL level, pause daemon processing (do not mark individual file as failed — the problem is systemic)
  - Network mount unavailable (`errno.ESTALE`, `errno.EIO`): treat as transient if wiki path is on a network mount; retry after health check
  - `os.replace()` failure: temp file cleaned up (S07 handles this), file marked `failed`
  - Permission denied (`errno.EACCES`): permanent failure, log and mark `failed`
- [ ] **Note on S09 dependency**: S09 depends on S08 (daemon lifecycle) — S08 must be implemented first. S09 integrates into S08's processing loop. Build order: S08 → S09.
- [ ] Tests: unit tests for backoff calculation, retry logic, dead-letter move, health-check polling
- [ ] Tests: unit tests for filesystem error classification (disk full, permission denied, network mount)

## NFRs Applied

- **NFR-14** — Offline resilience: queue during outage, health-check retry, resume on reconnect
