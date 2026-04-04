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
- **S08** — daemon lifecycle (retry logic and dead-letter handling integrate into S08's processing loop). **Note**: The `ErrorClassification` enum and exception hierarchy (`AgoraError`, `TransientError`, `PermanentError`, `BudgetExhaustedError`, `ConfigError`, `DaemonError`) are defined in `agora.errors` (built as part of S01, Phase 0). S09 re-exports them and adds retry logic, dead-letter handling, and filesystem error classification.

## Design References

- **Error Handling & Recovery**: `docs/requirements.md` — Error Handling & Recovery section
- **Offline Resilience**: `docs/requirements.md` — Offline Resilience section
- **SQLite State Schema**: `docs/requirements.md` — `files` table (`retries`, `error`, `status`)

## Architecture

### Exception Hierarchy

All Agora-specific exceptions are defined in `agora.errors` (built in S01, Phase 0). See S01 for the full class definitions. S09 imports from `agora.errors` — it does NOT re-export or redefine these types. All consumers import directly from `agora.errors`.

The hierarchy is: `AgoraError` (base) → `TransientError`, `PermanentError`, `BudgetExhaustedError`, `ConfigError`, `DaemonError`, `ReChunkRequired`.

**Error classification enum** (shared across S06a, S09, S03):

```python
from agora.errors import ErrorClassification
# ErrorClassification.TRANSIENT — retry with backoff
# ErrorClassification.PERMANENT — fail immediately
# ErrorClassification.BUDGET   — pause daemon, do not fail individual file
```

S06a classifies `litellm` exceptions using this enum. S09 acts on the classification (retry logic, dead-letter handling). S03 uses `PERMANENT` for corrupt files and encoding failures. Both the enum and exception hierarchy live in `agora.errors` (S01 scope), eliminating the circular dependency between S06a → S09 → S08. See S01 for the canonical `ErrorClassification` definition.

**Filesystem error classification** (for wiki writes and file I/O):

```python
import errno

def classify_os_error(err: OSError) -> ErrorClassification:
    """Classify filesystem errors by errno for retry decisions."""
    if err.errno == errno.ENOSPC:
        return ErrorClassification.BUDGET    # Disk full — pause daemon, systemic issue
    if err.errno in (errno.ESTALE, errno.EIO):
        return ErrorClassification.TRANSIENT # Network mount — retry after health check
    if err.errno == errno.EACCES:
        return ErrorClassification.PERMANENT # Permission denied
    return ErrorClassification.PERMANENT     # Default: treat unknown as permanent
```

## Acceptance Criteria

- [ ] Exponential backoff: delay = `retry_backoff_base_seconds` * 2^attempt (configurable base, default: 2s)
- [ ] Max retries configurable (default: 3)
- [ ] On transient LLM failure: increment `retries`, update `error`, set `retry_after` timestamp (current time + backoff delay), keep status `pending`. Main loop (S08) skips files whose `retry_after` is in the future — other files continue processing without blocking.
- [ ] On max retries exhausted: move file to `raw/_failed/`, write error log alongside, set status `failed`
- [ ] **Dead-letter error log format (C-04 fix)**: Error log filename: `<original_filename>.error.json`. Content is machine-parseable JSON: `{"file": "<original_filename>", "error": "<error message>", "retries": N, "last_attempt": "<ISO 8601 timestamp>", "classification": "permanent|transient", "traceback": "<last stack trace or null>"}`. This enables future automation (e.g., `agora retry-failed` or dashboards). Written atomically via `atomic_write()` from `agora.util`.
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
- [ ] **Dependency note**: The exception hierarchy and `ErrorClassification` enum are defined in `agora.errors` (S01 scope, Phase 0). S09 imports them (does NOT re-export) and adds retry logic, dead-letter handling, and filesystem error classification. All consumers import from `agora.errors` directly. Build order: `agora.errors` types built with S01, S09's retry/dead-letter integration built after S08. **O-03 cross-reference**: Config keys `processing.max_retries`, `processing.retry_backoff_base_seconds`, `processing.health_check_interval_seconds` are defined in S01's `ProcessingConfig` dataclass.
- [ ] **Three distinct budget exhaustion paths** (each with different control flow and recovery):
  - **Path 1 — Daemon pause** (`BudgetExhaustedError`): Pre-processing check (S10) detects daily/session budget exhausted → raises `BudgetExhaustedError` → caught by S08 main loop → daemon enters polling/pause state. All files remain queued. Resumes on budget reset or daily window rollover.
  - **Path 2 — Mid-processing finish** (`budget_exceeded: bool` return signal): Running total (S10) detects budget exceeded during agent loop → S10 sets a `budget_exceeded` flag on the budget tracker → S06 checks this flag before each iteration → agent calls `finish` with partial results. This is NOT an exception — it's a cooperative signal. File is marked `done` if at least one article was written, otherwise `failed`.
  - **Path 3 — Per-file rejection** (file marked `failed`): Pre-processing estimate (S10) detects single file exceeds `per_file_max_tokens` → file marked `failed` with error "exceeds per-file token budget" → daemon continues with next file. No exception raised to S08.
- [ ] **Budget path naming**: Path 1 uses `BudgetExhaustedError` (exception). Path 2 uses a boolean signal (`budget_tracker.is_exceeded`). Path 3 uses a return value from the budget check function (reject/proceed). These are intentionally different mechanisms for different control flows.
- [ ] Tests: unit tests for backoff calculation, retry logic, dead-letter move, health-check polling
- [ ] Tests: unit tests for filesystem error classification (disk full, permission denied, network mount)

## NFRs Applied

- **NFR-14** — Offline resilience: queue during outage, health-check retry, resume on reconnect
