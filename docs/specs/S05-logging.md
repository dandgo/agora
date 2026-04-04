# S05 — Logging Infrastructure

## Summary

Set up structured file-based logging with rotation. All components log through a unified logger. Supports configurable log level, file path, max size, and rotation count.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| (supports NFR-16) | File-based structured logging with rotation | Should |

## Depends On

- **S01** — config for logging settings (`level`, `file`, `max_size_mb`, `rotation_count`)

## Design References

- **Configuration**: `docs/requirements.md` — `logging` section of config JSON
- **Deployment**: `docs/requirements.md` — Deployment section (file-based with rotation)

## Acceptance Criteria

- [ ] Structured log output with timestamp, level, component, and message
- [ ] File-based logging to path from config (default: `~/.agora/agora.log`)
- [ ] Log rotation: `logging.handlers.RotatingFileHandler` from stdlib with max size (`max_size_mb`, default: 50) and rotation count (`rotation_count`, default: 3)
- [ ] Configurable log level (default: `info`)
- [ ] `--foreground` mode logs to both file and stdout
- [ ] All components use a shared logger (no ad-hoc print statements)
- [ ] Tests: unit tests for log level filtering, rotation trigger

## NFRs Applied

- **NFR-16** — File-based structured logging with rotation
