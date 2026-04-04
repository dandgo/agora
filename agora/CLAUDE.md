# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this directory.

## Package Overview

`agora` is the main Python package. All modules are flat files (no sub-packages yet — split into a package if any module exceeds ~300 lines).

## Module Map

```
__init__.py   — empty (namespace only)
cli.py        — click CLI: `agora` group + subcommands (init implemented; others stubbed); calls configure_logging() in group callback
config.py     — AgoraConfig dataclass tree, layered loading (CLI > project > user > defaults), dacite coercion
errors.py     — all shared exception types (AgoraError, TransientError, PermanentError, BudgetExhaustedError, ConfigError, DaemonError, LockTimeoutError, ReChunkRequired)
locking.py    — acquire_lock() context manager wrapping filelock.FileLock; raises LockTimeoutError on timeout
log.py        — configure_logging(config, foreground) + get_logger(name); RotatingFileHandler, handler-level gating, idempotent
state.py      — SQLite data access layer: connection factory, schema, state machine, SHA-256 dedup, FTS5 query helper
util.py       — atomic_write() (fsync + os.replace)
converters/   — format conversion layer: normalizes raw files to markdown (see converters/CLAUDE.md)
```

## Key Conventions

- **All DB access through `state.get_connection()`** — no direct `sqlite3.connect()` calls anywhere in the package. This guarantees WAL mode and all pragmas are applied uniformly.
- **`isolation_level=""`** on all connections — disables legacy autocommit. Use `with conn:` for write transactions.
- **State transitions as thin functions** — not a class. Each enforces valid source state via SQL `WHERE` clause and raises `ValueError` on no-op.
- **Imports from `agora.*` only** — no cross-package imports outside the `agora` namespace at Phase 1. `agora.errors` is the only internal dependency for `state.py`.
- **Logging via `agora.log`** — all modules obtain loggers with `get_logger(name)`, never `logging.basicConfig()` or `print()`. Module named `log` (not `logging`) to avoid shadowing stdlib.
- **`__all__` defined in every module** — controls public API surface.
