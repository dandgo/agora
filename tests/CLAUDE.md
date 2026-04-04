# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this directory.

## Test Suite Overview

Tests are organized by scope: `unit/` for isolated module tests, `integration/` for cross-module and concurrency tests, `golden/` for snapshot-based conversion output tests.

## Directory Layout

```
conftest.py            — shared fixtures: tmp_agora_dir, state_db, state_db_wal, mock_llm
unit/                  — fast, isolated tests (one test file per agora module)
  test_converters/     — converter-specific unit tests (encoding, registry, security, sidecar, tier1-3)
integration/           — concurrency and cross-module tests (init flow, locking, logging CLI, state)
golden/                — golden-file tests: convert fixtures and compare output to .expected.md snapshots
fixtures/              — test input files (sample.txt, .md, .html, .pdf, .docx, .csv, .ipynb, .json, .meta.yaml, .expected.md)
```

## Key Patterns

- **Fixtures over mocks**: `tmp_agora_dir` creates a real temporary Agora directory structure. `state_db` / `state_db_wal` provide real SQLite connections.
- **Golden tests**: `tests/golden/test_conversion_golden.py` converts each fixture file and asserts output matches `*.expected.md` files. Add new formats by dropping sample + expected files in `fixtures/`.
- **Concurrent tests**: Integration tests in `test_locking_concurrent.py` and `test_state_concurrent.py` use `ThreadPoolExecutor` to exercise real lock contention and WAL mode.
- **Logger cleanup**: Tests that call `configure_logging()` use an `autouse` fixture with `yield` + `handlers.clear()` to prevent handler leakage between tests.
- **No test for `__init__.py`**: The empty namespace modules (`agora/__init__.py`, `tests/__init__.py`) have no corresponding test files.
