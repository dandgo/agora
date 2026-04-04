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

All Agora-specific exceptions derive from a common base class defined in `agora.errors` (built in S01, Phase 0). This decouples error handling from library internals (`litellm`, `watchdog`, `sqlite3`) and breaks the S06a/S09 circular dependency.

```python
class AgoraError(Exception):
    """Base exception for all Agora errors."""

class TransientError(AgoraError):
    """Retriable error (network, rate limit, server unavailable)."""

class PermanentError(AgoraError):
    """Non-retriable error (auth, bad request, corrupt file)."""

class BudgetExhaustedError(AgoraError):
    """Token or cost budget exceeded. Daemon pauses, does not fail."""

class ConfigError(AgoraError):
    """Invalid or missing configuration."""

class DaemonError(AgoraError):
    """Daemon lifecycle error (already running, not running, failed to start)."""

class ReChunkRequired(AgoraError):
    """Raised when content exceeds context window and needs re-chunking.
    Crosses S06a (raises) → S06 (catches/re-raises) → S08 (catches/orchestrates)."""
    def __init__(self, current_chunk_size: int):
        self.current_chunk_size = current_chunk_size
        super().__init__(f"Re-chunk required (current size: {current_chunk_size})")
```

**Error classification enum** (shared across S06a, S09, S03):

```python
from enum import Enum

class ErrorClassification(Enum):
    TRANSIENT = "transient"   # Retry with backoff
    PERMANENT = "permanent"   # Fail immediately
    BUDGET = "budget"         # Pause daemon, do not fail individual file
```

S06a classifies `litellm` exceptions using this enum. S09 acts on the classification (retry logic, dead-letter handling). S03 uses `PERMANENT` for corrupt files and encoding failures. Both the enum and exception hierarchy live in `agora.errors` (S01 scope), eliminating the circular dependency between S06a → S09 → S08.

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
- [ ] **Dependency note**: The exception hierarchy and `ErrorClassification` enum are defined in `agora.errors` (S01 scope, Phase 0). S09 re-exports them and adds retry logic, dead-letter handling, and filesystem error classification. Build order: `agora.errors` types built with S01, S09's retry/dead-letter integration built after S08.
- [ ] **`BudgetExhaustedError` flow**: Pre-processing budget check (S10) raises `BudgetExhaustedError` → caught by S08 to pause the daemon (all files remain queued). Mid-processing budget exceeded → S10 signals finish (not an exception — the agent calls `finish` with partial results). File-level rejection (single file over per-file limit) → file marked `failed` with error "exceeds per-file token budget", daemon continues with next file.
- [ ] Tests: unit tests for backoff calculation, retry logic, dead-letter move, health-check polling
- [ ] Tests: unit tests for filesystem error classification (disk full, permission denied, network mount)

## NFRs Applied

- **NFR-14** — Offline resilience: queue during outage, health-check retry, resume on reconnect
