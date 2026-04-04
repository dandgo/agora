# S17 — Utility CLI Commands

## Summary

Implement four utility commands: `agora config` (show effective configuration and update values), `agora stats` (wiki statistics), `agora logs` (tail daemon log), and `agora budget reset` (reset token/cost budget counters). The first three are read-only and bypass the write lock; `budget reset` writes to SQLite but does not require the wiki write lock.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-30 | `agora config` — show effective configuration and update values | Should |
| FR-33 | `agora stats` command | Could |
| FR-34 | `agora logs` — tail daemon log | Could |

## Depends On

- **S01** — config system (config command reads/writes settings)
- **S02** — SQLite state (stats queries metrics/budgets tables)
- **S05** — logging infrastructure (logs command tails log file)

## Design References

- **CLI Commands**: `docs/requirements.md` — `agora config`, `agora config set`, `agora stats`, `agora logs`
- **Observability**: `docs/requirements.md` — Observability section (metrics for stats)
- **Configuration**: `docs/requirements.md` — Configuration section (layered precedence)

## Acceptance Criteria

- [ ] `agora config` displays effective configuration (merged from all layers) with source annotations
- [ ] `agora config set <key> <val>` updates project-level `.agora/settings.json`
- [ ] **Config set validation**: reject unknown keys, validate value types against `AgoraConfig` dataclass (S01). Nested keys use dot notation (e.g., `llm.model`).
- [ ] **Config set atomicity**: `agora config set` writes config file atomically (temp + rename via `agora.util.atomic_write()`, see S01). The daemon re-reads `.agora/settings.json` before processing each file (see S08 Config Reload section). No lock needed — daemon reads once per cycle.
- [ ] `agora stats` displays: article count, word count, recent additions, orphan count, processing metrics
- [ ] Stats sourced from SQLite `metrics` table and wiki file scan. **Success/failure counts** are derived from the `files` table (`SELECT COUNT(*) FROM files WHERE status = 'done'` / `'failed'`), not from the `metrics` table (which tracks per-operation metrics, not aggregate counts).
- [ ] **`avg_article_word_count`**: Derived on demand by scanning wiki articles (`wiki/**/*.md`) and computing `sum(word_count) / count(articles)`. Not stored in the `metrics` table — computed at display time by `agora stats`.
- [ ] **`agora logs` (T-03 fix)**: Tails the daemon log file. Default behavior: display last 50 lines. `--follow` flag for continuous tailing (like `tail -f`). `--lines N` to control how many historical lines to show (default: 50). Implementation: `open()` + `seek()` polling (simple, cross-platform) — not `inotify`. Log file path read from config (`logging.log_file`). If log file does not exist, exit with message: "No log file found. Is the daemon running?"
- [ ] **`agora budget reset` (A-04 fix)**: Zero budget counters in SQLite. `--scope daily|session|all` (default: `all`). No daemon restart needed — next poll cycle picks up the reset. Does not require the wiki write lock (SQLite-only operation). **Click group pattern**: `budget` is a `@cli.group()` with `reset` as its only v1 subcommand. This allows future subcommands (`agora budget status`, `agora budget history`) without CLI breaking changes.
- [ ] All read-only commands (`config`, `stats`, `logs`) bypass the write lock
- [ ] **I/O convention**: data output to stdout, progress/errors to stderr. `agora config --json`, `agora stats --json` for machine-readable output.
- [ ] Tests: unit tests for config display/set, stats aggregation

## NFRs Applied

None beyond general testing (FR-18).
