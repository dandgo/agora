# S08 — Daemon Lifecycle

## Summary

Implement the daemon process: `agora start` (daemonizes by default), `agora start --foreground`, `agora stop` (graceful shutdown), and `agora status`. The daemon runs the catch-up scan, then enters `watchdog` file-watch mode. Graceful shutdown finishes the current file before exiting.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-01 | Daemon start/stop with graceful shutdown (finishes current file) | Must |
| FR-02 | Filesystem watcher on `raw/` triggers ingest | Must |
| FR-03 | Daemon catch-up: scan `raw/` for unprocessed files before entering watch mode | Must |

## Depends On

- **S01** — config for raw path, watch settings
- **S02** — SQLite state for catch-up reconciliation and file status
- **S04** — file locking (daemon holds lock during writes)
- **S06** — agent to process files
- **S07** — wiki writer for output

## Design References

- **Startup Catch-up**: `docs/requirements.md` — Startup Catch-up section (reconciliation algorithm)
- **CLI Commands**: `docs/requirements.md` — `agora start`, `agora stop`, `agora status`
- **Deployment**: `docs/requirements.md` — Deployment section (daemon, graceful shutdown)
- **Ingest Pipeline**: `docs/requirements.md` — Ingest Pipeline section (watchdog trigger)

## Architecture

### Concurrency Model

The daemon uses **synchronous main loop + background thread for filesystem watching**:

- **Main event loop**: Synchronous, single-threaded. Processes files from the queue sequentially (FIFO by mtime). This is the critical section where file I/O, agent execution, and wiki writes happen.
- **Watchdog thread**: `watchdog.Observer` runs in its own background thread (managed by the `watchdog` library). It monitors `raw/` and enqueues detected files without blocking the main loop.
- **Signal handlers**: Registered for SIGTERM, SIGINT, SIGHUP using Python's `signal` module (not async signals). These set a global `_shutdown_requested` flag that the main loop checks between files.
- **Graceful shutdown**: When `_shutdown_requested` is set, the main loop finishes the current file (does not abort mid-processing), then breaks its event loop.

**Why not asyncio:** Watchdog does not have native async support (it uses threading). Mixing async agent code with synchronous watchdog would require awkward thread bridges. A synchronous main loop with watchdog's thread is simpler and sufficient for v1.

**Thread safety:**

- **Queue** (file list to process): Protected by `threading.Lock` or `queue.Queue` (thread-safe collection)
- **Current file state** (what's being processed): Shared state with minimal critical sections
- **SQLite connection**: Daemon holds single long-lived connection (S02), no per-thread connections
- **Shutdown flag** (`_shutdown`): `threading.Event`, set by signal handlers, checked via `_shutdown.is_set()` in main loop. Provides `.wait(timeout)` for efficient polling.

**Interaction between components:**

1. Daemon starts → registers signal handlers
2. Watchdog observer starts in background thread
3. Main loop:
   - Drains catch-up queue first (synchronous scan of `raw/`)
   - Polls file queue (blocking or with timeout)
   - Dequeues file, runs agent, writes wiki
   - Loop checks `_shutdown_requested` between files
4. Signal handler received → sets `_shutdown_requested`
5. Main loop detects flag, finishes current file, breaks
6. Watchdog observer stopped (waits for background thread)
7. Daemon exits

### Daemonization

**Daemonization mechanism** (use one, in order of preference):

1. **Manual double-fork** (Unix): Fork → setsid → fork again, redirect stdout/stderr to log file. This is ~20 lines of code and avoids the `python-daemon` dependency (which is Unix-only and largely unmaintained).
2. **`--foreground` mode** (all platforms): Run in the current process, log to stderr. User can background with `nohup`, `systemd`, `launchd`, or similar.
3. **Windows**: Only `--foreground` mode is supported. The `agora start` command without `--foreground` exits with an error on Windows: "Daemonization not supported on Windows. Use --foreground."

**On `agora start` (without `--foreground`):**

1. **PID file check**: Read `.agora/daemon.pid` (if exists). If file contains a valid PID:
   - Check if process is running: `os.kill(pid, 0)` (does not kill, just tests existence)
   - If running: log error "Daemon already running (PID {pid})" and exit with code 1
   - If stale PID (process not running): remove PID file and continue
2. **Daemonize**: Manual double-fork (see above)
3. **Write PID**: Atomically write current PID to `.agora/daemon.pid` (temp file + rename)
4. **Set working directory**: Change to project root (or configured via `agora_dir`)
5. **Redirect I/O**: stdout/stderr → `.agora/daemon.log` (or configured via `log_path`), stdin → `/dev/null`
6. **Start event loop**: Initialize SQLite, register signals, start watchdog, run catch-up, enter main loop

**PID file location**: `.agora/daemon.pid` (same directory as state.db and config). Path is configurable via `daemon.pid_file` in settings.

**Atomic PID write** (uses `agora.util.atomic_write()` per ADR-007):
```python
from agora.util import atomic_write

pid_file = Path(".agora/daemon.pid")
atomic_write(pid_file, str(os.getpid()))
```

**On `agora start --foreground`:**

1. Run in current process (do not fork)
2. Log to stdout/stderr (human-readable)
3. Allow Ctrl+C to trigger shutdown

**Startup sequence:**

**Critical ordering to prevent race conditions:**

1. Initialize SQLite connection with pragmas (S02)
2. Register signal handlers (SIGTERM, SIGINT, SIGHUP)
3. **Start watchdog observer BEFORE catch-up scan** (prevent missing files added during scan)
4. Run catch-up scan synchronously (reconcile `raw/` with SQLite state)
5. Enter main event loop (poll queue, process files)

**Rationale for step 3:** If catch-up scan completes before watchdog starts, files added to `raw/` during the scan are missed (they fall in the gap). Watchdog must be watching from the start.

### Watchdog Event Debouncing

The watchdog library generates multiple events for a single file write (e.g., "created", "modified", "modified", "closed"). Without debouncing, the same file can be enqueued multiple times.

**Debouncing strategy:**

1. **Enqueue with timestamp**: When watchdog detects a file change, record the event timestamp.
2. **Deduplicate by (path, hash, timestamp)**: Before enqueuing, compute the file's SHA-256 hash. If a file with the same path and hash was enqueued in the last N seconds (default N = 2), skip.
3. **Delayed hash computation**: Wait 1 second after watchdog fires before computing hash (allows file to be fully written). This prevents "mid-write hashing" errors where the file is partially written.
4. **Queue coalescing**: If multiple events fire for the same file within the debounce window, only queue once.

**DebouncedQueue pattern** — no extra threads, main loop drives all timing:

```python
class DebouncedQueue:
    """Coalesces watchdog events into a single queue entry per file."""

    def __init__(self, debounce_seconds: float = 2.0):
        self._pending: dict[Path, float] = {}  # path → last-event timestamp
        self._lock = threading.Lock()
        self._debounce_seconds = debounce_seconds

    def record_event(self, path: Path) -> None:
        """Called from watchdog handler thread. Updates timestamp only."""
        with self._lock:
            self._pending[path] = time.monotonic()

    def drain_ready(self) -> list[Path]:
        """Called from main loop. Returns paths whose debounce window has elapsed."""
        now = time.monotonic()
        ready = []
        with self._lock:
            expired = [p for p, t in self._pending.items()
                       if now - t >= self._debounce_seconds]
            for p in expired:
                del self._pending[p]
                ready.append(p)
        return ready
```

**A-03 implementation note**: When S20 (Phase 4, sidecar metadata) is built, `DebouncedQueue` will need to store priority alongside timestamps: `_pending: dict[Path, tuple[float, str]]` where the second element is the priority level (`"high"`, `"normal"`, `"low"`). `drain_ready()` will then sort by priority first, then FIFO by timestamp within the same priority level. Until S20 is implemented, the current `{path: timestamp}` structure is sufficient.

**Watchdog handler** calls `debounced_queue.record_event(path)` — zero blocking, no timers, no extra threads. The main loop calls `debounced_queue.drain_ready()` on each iteration (between file processing cycles) and enqueues drained paths for hash computation and processing.

**Debounce buffer**: Entries in `_pending` are refreshed on each new event for the same path. Only paths that have been quiet for `debounce_seconds` are drained. **Single hash computation**: The SHA-256 hash is computed once after draining (on the main thread, ensuring the file is fully written), then stored in the `files` table. All subsequent pipeline steps (deduplication, done-state detection, catch-up reconciliation) use the stored hash — no redundant recomputation.

**Watchdog health check:** The main loop checks `observer.is_alive()` once per processing cycle (between files). If the observer thread has died (unhandled exception), log at CRITICAL level and attempt to restart the observer. If restart fails, initiate graceful shutdown — the daemon cannot detect new files without the observer.

### Config Reload

The daemon re-reads `.agora/settings.json` before processing each file. This allows `agora config set` to take effect without restarting the daemon. The reload is lightweight (read + parse one JSON file) and happens at most once per file processing cycle. If the config file is missing or malformed, the daemon logs a warning and continues with the previous config.

### Pipeline Orchestration (Call Graph)

**S08 is the owner of the end-to-end ingest pipeline orchestration.** Below is the exact sequence executed for each file, with the spec responsible for each step:

```
┌─────────────────────────────────────────────────────────┐
│ S08: Daemon detects file (via watchdog or catch-up)     │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ S02: Update SQLite state: set file status = 'processing'│
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ S03: Format conversion                                  │
│      Input: raw file (PDF, DOCX, IMG, etc.)            │
│      Output: ConversionResult (markdown + metadata)    │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ S10: Check token budget before processing               │
│      If estimate exceeds budget: reject (mark failed)   │
│      Continue only if budget allows                     │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ S06a: Chunk the converted content (if needed)           │
│       Select strategy: single-pass, map-reduce, or      │
│       hierarchical based on size/structure             │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ S06 + S07: Run ReAct agent on chunk(s)                 │
│      Input: ConversionResult (or chunks thereof)       │
│      Agent tool calls (write_article, update_index)    │
│      delegate to S07 WikiWriter immediately per call.  │
│      S07 writes are interleaved with S06 execution:    │
│      ┌───────────────────────────────────────────────┐ │
│      │ S04: Acquire lock (per wiki write operation)  │ │
│      │   - Write article .md files (atomic)          │ │
│      │   - Update _index.md, _categories.md          │ │
│      │   - Update backlinks in related articles      │ │
│      │   - Update FTS index (search_fts)             │ │
│      │ S04: Release lock                             │ │
│      └───────────────────────────────────────────────┘ │
│      Output: AgentResult (articles, relationships)     │
│      On failure: S09 error handler (retry or fail)     │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ S02: Populate file_articles table                       │
│      For each WriteResult in AgentResult:              │
│        INSERT INTO file_articles (file_id, article_path)│
│      Enables O(1) catch-up reconciliation and S14      │
│      retraction lookups                                │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ S02: Record metrics and mark file as 'done'             │
│      - tokens_input, tokens_output, cost_usd           │
│      - articles_created, articles_updated              │
│      - processing_time_ms                              │
│      - set status = 'done'                             │
└─────────────────────────────────────────────────────────┘
```

**On `ReChunkRequired` signal (C-01 fix):**
- S08 owns the re-chunk depth counter. When S06 raises `ReChunkRequired(current_chunk_size)`, S08 catches it, increments `rechunk_depth` (initialized to 0 at the start of each file), re-invokes S06a's chunking engine with `chunk_size = current_chunk_size // 2`, and re-runs the agent on the new chunks. If `rechunk_depth > 2`, S08 classifies the file as a permanent error ("exceeds re-chunk depth limit") and delegates to S09 for dead-letter handling. The depth counter is per-file, not per-chunk — it resets for each new file in the processing queue.
- **Fate of prior writes**: Articles written to wiki by prior chunks remain on disk. Re-chunking reprocesses the file from scratch, and idempotent article writes (via `atomic_write()`) overwrite the prior output. This is consistent with the crash recovery strategy (ADR-008: idempotent reprocessing).

**On any other error:**
- S09 (Error Handling) decides: transient (retry with backoff) or permanent (mark failed, record error)
- If permanent: file state set to `failed` with error message
- If transient: file re-queued with `retry_after` timestamp (current time + backoff delay from S09). Main loop skips files whose `retry_after` is in the future. This avoids blocking the daemon during backoff — other files continue processing.
- File lock is released

**Ownership clarification:**
- S08 owns the orchestration loop, sequence, and re-chunk depth tracking via a **`PipelineFactory`** (ADR-019) that wires together the components for each processing run. The factory creates a configured pipeline instance with the current config, LLM client, wiki writer, and error handler.

### PipelineFactory Protocol

```python
from typing import Protocol
from pathlib import Path

class Pipeline(Protocol):
    def process_file(self, path: Path) -> AgentResult:
        """Process a single raw file through the full pipeline.
        
        Steps: S03 convert → S10 budget check → S06a chunk → S06 agent → S07 write.
        Raises TransientError, PermanentError, or BudgetExhaustedError.
        """
        ...

class PipelineFactory(Protocol):
    def create_pipeline(
        self,
        config: AgoraConfig,
        conn: sqlite3.Connection,
        writer: WikiWriter,
    ) -> Pipeline:
        """Create a configured pipeline for a processing run.
        
        Called once per daemon startup and once per `agora process` invocation.
        The factory wires S03, S06a, S06, S07, S09, S10 together.
        """
        ...
```

Both `agora start` (daemon) and `agora process` use the same `PipelineFactory` to create pipelines, ensuring consistent behavior.
- Each step (S03, S06, S07, etc.) owns its implementation
- S09 owns error classification and retry strategy
- S10 owns budget decision (reject or proceed)

### Graceful Shutdown

**On SIGTERM or Ctrl+C:**

1. Signal handler sets `_shutdown_requested` flag
2. Main loop detects flag between files
3. Completes the current file (does not abort mid-processing, does not force-kill the agent)
4. Breaks event loop
5. Stops watchdog observer (waits for background thread)
6. Closes SQLite connection
7. Removes PID file
8. Exits with code 0

**Timeout for shutdown:** If a file is taking too long, the daemon does not have a timeout. The assumption is that the agent itself (S06) has token budgets and stopping conditions. If an agent is truly hung, the user can force-kill the daemon.

## Acceptance Criteria

- [ ] **Concurrency model**: Synchronous main loop + background watchdog thread
- [ ] **Main event loop**: Sequential FIFO processing of files; no async/await
- [ ] **Watchdog integration**: `watchdog.Observer` runs in background thread (library-managed); enqueues files without blocking main loop
- [ ] **Thread safety**: File queue uses `queue.Queue` (thread-safe with blocking `.get(timeout=N)`); shutdown flag is `threading.Event` (set by signal handler, checked via `.is_set()`)
- [ ] **Signal handlers**: SIGTERM, SIGINT, SIGHUP registered via `signal.signal()` to set `_shutdown_requested` flag. **Note**: `signal.signal()` handlers run on main thread only. If main thread is blocked on `litellm.completion()`, signal is deferred until that call returns. This is acceptable — "finish current file" semantics mean the signal waits for the current LLM call to complete naturally.
- [ ] **Graceful shutdown**: Main loop checks `_shutdown_requested` between files; finishes current file before exit
- [ ] **Daemonization**: Manual double-fork on Unix; `--foreground` mode on all platforms; Windows exits with error if `--foreground` not specified
- [ ] **PID file at `.agora/daemon.pid`**: Stored atomically (temp + rename); checked on startup for already-running daemon
- [ ] **Stale PID handling**: If PID file exists but process not running, remove PID file and continue
- [ ] **PID verification**: Use `os.kill(pid, 0)` (test existence without signaling)
- [ ] **Working directory**: Daemon changes to project root on startup
- [ ] **I/O redirection**: stdout/stderr → `.agora/daemon.log`, stdin → `/dev/null` (configurable log path)
- [ ] **Config changes**: Add `daemon.pid_file` and `log_path` as optional config keys (default paths: `.agora/daemon.pid`, `.agora/daemon.log`)
- [ ] **JSON output**: `agora status --json` outputs machine-readable JSON to stdout (PID, queue size, uptime, last file)
- [ ] `agora start` daemonizes the process (background)
- [ ] `agora start --foreground` runs in foreground with stdout logging (no PID file, log to stderr, no daemonization)
- [ ] **`agora stop` workflow**:
  - Read `.agora/daemon.pid` (if not found: "Daemon not running", exit 0)
  - Verify process exists: `os.kill(pid, 0)` (if not: "Daemon not running (stale PID)", remove PID file, exit 0)
  - Send SIGTERM: `os.kill(pid, signal.SIGTERM)`
  - Wait up to 30 seconds for daemon to exit (poll every 0.5 seconds)
  - If still running after timeout: log warning "Daemon did not stop within 30s. Use `agora stop --force` to send SIGKILL." and exit with code 1
  - **`agora stop --force`**: Send SIGKILL immediately after SIGTERM timeout (no confirmation prompt). Warning: SIGKILL prevents cleanup (PID file, SQLite flush, in-progress writes). **AG-02 note**: SIGKILL does not exist on Windows. On Windows, `--force` should use `process.terminate()` (which sends `SIGTERM` equivalent on Windows). Since daemonization is not supported on Windows (`--foreground` only), this only applies to foreground processes stopped via another terminal.
  - Exit with code 0 on success, 1 on error
- [ ] **`agora status` workflow**:
  - Read `.agora/daemon.pid` (if not found: "Daemon not running")
  - Verify process exists: `os.kill(pid, 0)` (if not: "Daemon not running")
  - If running: query SQLite for queue size, last processed file, compute uptime
  - Report: "Daemon running (PID {pid}), queue size: N, last file: X, uptime: Ys"
  - **Note**: `agora status` shows the last committed SQLite state, not real-time in-progress state. The daemon uses a long-lived connection; the CLI reads via a separate short-lived read-only connection. The current in-progress file may not be reflected until its processing completes and SQLite is updated. **AG-03 enhancement**: The daemon writes the current file path to `.agora/current` (plain text, one line) at the start of each file's processing, and deletes it on completion. `agora status` reads this file for real-time info: "Currently processing: {filename}". This is low-cost (no SQLite contention) and provides immediate feedback. If `.agora/current` exists but the daemon is not running, it indicates a crash during processing.
- [ ] Ctrl+C in foreground mode triggers same graceful shutdown as `agora stop` (via SIGINT handler)
- [ ] **Catch-up scan** before watch mode (synchronous, before entering main loop):
  - Scan `raw/` excluding `_failed/` and `_retracted/` (excluded directories skipped gracefully if they don't exist)
  - Not found in DB → queue as new
  - Found with `pending`/`processing`/`failed` → re-queue (regardless of hash)
  - Found with `done` + hash matches + article(s) exist on disk → skip
  - Found with `done` + hash matches + article missing on disk → re-queue (wiki write failed after SQLite update; uses `file_articles` table from S02 for O(1) lookup)
  - Found with `done` + hash differs → queue for re-ingest
  - Queue ordered FIFO by `mtime`
  - Drain catch-up queue, then enter main event loop
- [ ] `watchdog` monitors `raw/` for new/changed files, enqueues them immediately (async to main loop)
- [ ] Processing order: FIFO by `mtime`. Catch-up queue drained before watch-mode queue. **Extension point**: when S20 (Phase 4) is built, priority sorting (high > normal > low from sidecar `priority` field) activates within same-mtime groups.
- [ ] Daemon acquires/releases file lock per wiki write operation (S04), not for the entire pipeline
- [ ] Daemon pauses (not exits) on budget exhaustion (FR-16 — enforced by S10)
- [ ] Daemon stays alive during LLM outage (NFR-14 — enforced by S09)
- [ ] **Pipeline orchestration documented**: S08 owns the call graph from file detection through metrics recording. Exact sequence: set processing → convert (S03) → check budget (S10) → chunk (S06a) → agent+wiki writes (S06+S07, interleaved with per-write lock acquire/release) → populate file_articles (S02) → record metrics (S02)
- [ ] **`file_articles` population**: After agent execution, for each `WriteResult` in `AgentResult`, insert a row into `file_articles(file_id, article_path)`. This enables O(1) catch-up reconciliation and efficient retraction (S14).
- [ ] **Narrow lock scope**: Lock is acquired/released around each wiki I/O operation (write_article, update_index, update_backlinks), NOT held during LLM calls. This prevents CLI timeouts during agent processing.
- [ ] **Error handling integration**: On any error, S09 classifies and decides (retry or fail); file state set accordingly
- [ ] **Warning aggregation**: The orchestrator collects warnings from each pipeline step (S03 `ConversionResult.warnings`, S06 `AgentResult.warnings`, S07 backlink update warnings) into a combined list for observability logging
- [ ] **Startup sequence** documented with correct ordering: init SQLite → register signals → **start watchdog BEFORE catch-up scan** → catch-up scan → enter main loop
- [ ] **Watchdog debouncing**: Multiple events per file coalesced into single queue entry
- [ ] **Debounce deduplication**: Track (path, hash) pairs; skip if identical file in last N seconds (default 2)
- [ ] **Hash delay**: Compute file hash with 1-second delay after watchdog event (prevent mid-write hashing)
- [ ] **Debounce buffer**: Dict of `{path: timestamp}` with expiration after processing or timeout
- [ ] **Race condition prevention**: Watchdog starts before catch-up scan; no gap where files can be missed
- [ ] **Shutdown sequence** documented: set flag → finish current file → stop watchdog → close SQLite → remove PID file
- [ ] Tests: unit tests for catch-up reconciliation logic
- [ ] Tests: unit tests for watchdog debounce (multiple events → single enqueue)
- [ ] Tests: unit tests for hash computation delay (verify mid-write hashing prevented)
- [ ] Tests: unit tests for startup sequence ordering (watchdog starts before catch-up scan)
- [ ] Tests: integration tests for signal handling (SIGTERM, SIGINT, SIGHUP)
- [ ] Tests: integration tests for graceful shutdown (verify current file completes, PID file removed)
- [ ] Tests: integration tests for watchdog enqueue under concurrent file operations (verify no duplicates)
- [ ] Tests: integration test of race condition prevention (create file during catch-up scan, verify it's processed)
- [ ] **`agora process <file>` command**: Process a specific file without the daemon. Uses the shared `PipelineFactory` (ADR-019) to wire together S03 → S06a → S06 → S07. Acquires write lock per wiki write operation (S04), respects token budgets (S10), updates SQLite state. Does NOT require the daemon to be running.
- [ ] **`PipelineFactory` protocol**: Defined with `create_pipeline(config, conn, writer) -> Pipeline` and `Pipeline.process_file(path) -> AgentResult`. Both daemon and `agora process` use the same factory.
- [ ] **`agora process` mutual exclusion**: By default, `agora process` refuses to run while the daemon is active (checks `.agora/daemon.pid` and verifies PID is alive). This prevents potential SQLite state machine conflicts where both daemon and CLI attempt to set the same file to `processing` simultaneously. If daemon is running, exit with code 4 and message: "Daemon is running (PID {pid}). Use --force to process anyway, or stop the daemon first."
- [ ] **`agora process --force`**: Override mutual exclusion and process the file while the daemon is running. Safe because S04's per-write lock prevents interleaved wiki writes, and SQLite WAL mode handles concurrent reads. The only risk is both daemon and `agora process` picking up the same file — mitigated by an **atomic conditional update** (see below).
- [ ] **Atomic `pending → processing` transition (C-02 fix)**: Both the daemon loop and `agora process` must use an atomic conditional update to claim a file: `UPDATE files SET status = 'processing' WHERE id = ? AND status = 'pending'`. After executing, check `cursor.rowcount == 1`. If `rowcount == 0`, the file was already claimed by another process — skip it. This eliminates the TOCTOU race between PID check and first SQLite write. This pattern applies everywhere a file transitions from `pending` to `processing`, including the daemon's main loop and `agora process --all`.
- [ ] **`agora process --dry-run <file>`**: Alias for `agora dry-run <file>` (S16). When `--dry-run` is passed, delegate to S16's dry-run logic instead of the normal pipeline.
- [ ] **`agora process <file>` argument validation**: File must exist under `raw/`, must pass S03 allowlist, path normalized to relative.
- [ ] **`agora process --all` command**: Process all pending files in `raw/`. Same pipeline as single-file but iterates over all unprocessed files. Sequential FIFO by mtime. Also refuses to run while daemon is active (unless `--force`).
- [ ] **`agora process` output format**: Logs processing progress to stderr, final summary (articles created/updated, tokens used, cost) to stdout. Supports `--json` for machine-readable output.
- [ ] Tests: integration test of complete pipeline (file detection → write wiki) with mock agents

## NFRs Applied

- **NFR-09** — Atomic writes during daemon file operations
- Per **ADR-003** — synchronous daemon with watchdog thread
- Per **ADR-004** — pipeline orchestration in daemon
- Per **ADR-007** — atomic PID file write via `agora.util.atomic_write()`
- Per **ADR-019** — shared pipeline factory for `agora process` and daemon
