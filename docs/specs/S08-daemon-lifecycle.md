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

## Acceptance Criteria

- [ ] `agora start` daemonizes the process (background)
- [ ] `agora start --foreground` runs in foreground with stdout logging
- [ ] `agora stop` sends graceful shutdown signal; daemon finishes current file then exits
- [ ] `agora status` reports: daemon health, queue size, last processed file
- [ ] Ctrl+C triggers same graceful shutdown as `agora stop`
- [ ] **Catch-up scan** before watch mode:
  - Scan `raw/` excluding `_failed/` and `_retracted/`
  - Not found in DB → queue as new
  - Found with `pending`/`processing`/`failed` → re-queue (regardless of hash)
  - Found with `done` + hash matches → skip
  - Found with `done` + hash differs → queue for re-ingest
  - Queue ordered FIFO by `mtime`
  - Drain catch-up queue, then enter watch mode
- [ ] `watchdog` monitors `raw/` for new/changed files, triggers ingest pipeline
- [ ] Processing order: sequential FIFO by `mtime`
- [ ] Daemon holds file lock during writes (S04)
- [ ] Daemon pauses (not exits) on budget exhaustion (FR-16 — enforced by S10)
- [ ] Daemon stays alive during LLM outage (NFR-14 — enforced by S09)
- [ ] Tests: integration tests for catch-up logic, signal handling, status reporting

## NFRs Applied

- **NFR-09** — Atomic writes during daemon file operations
