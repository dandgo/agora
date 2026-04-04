# S17 — Utility CLI Commands

## Summary

Implement three utility commands: `agora config` (show effective configuration and update values), `agora stats` (wiki statistics), and `agora logs` (tail daemon log). All are read-only and bypass the write lock.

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
- [ ] **Config set atomicity**: `agora config set` writes config file atomically (temp + rename via S07's `atomic_write`). The daemon re-reads `.agora/settings.json` before processing each file (see S08 Config Reload section). No lock needed — daemon reads once per cycle.
- [ ] `agora stats` displays: article count, word count, recent additions, orphan count, processing metrics
- [ ] Stats sourced from SQLite `metrics` table and wiki file scan
- [ ] `agora logs` tails the daemon log file (follows new output)
- [ ] All three commands bypass the write lock (read-only)
- [ ] **I/O convention**: data output to stdout, progress/errors to stderr. `agora config --json`, `agora stats --json` for machine-readable output.
- [ ] Tests: unit tests for config display/set, stats aggregation

## NFRs Applied

None beyond general testing (FR-18).
