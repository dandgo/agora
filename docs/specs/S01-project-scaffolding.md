# S01 — Project Scaffolding & Config

## Summary

Establish the foundational project structure: layered configuration system (CLI flags > project > user defaults), `agora init` command that scaffolds directories and default config, and the CLI entry point with argument parsing. This is the first ticket — everything else depends on it.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-14 | Layered config: `~/.agora/settings.json` + project-level | Must |
| FR-15 | `agora init` scaffolds directory structure and default config | Must |
| FR-18 | Test infrastructure: conftest.py, fixtures, mock LLM factory, coverage targets | Must |

## Depends On

None — this is the root of the dependency graph.

## Design References

- **Configuration**: `docs/requirements.md` — Configuration section (layered precedence, full JSON schema)
- **CLI Commands**: `docs/requirements.md` — CLI Commands section (`agora init`)
- **Directory structure**: `docs/requirements.md` — Knowledge Store section (`wiki/`, `raw/`)
- **LLM configuration**: model selection, fallback strategy, task-specific overrides (S06a)

## Architecture

### Shared Error Types (`agora.errors`)

S01 provides the `agora.errors` module containing the base exception hierarchy and error classification enum used across all specs. This eliminates circular dependencies (e.g., S06a needing S09 types):

```python
# agora/errors.py — built as part of S01 (Phase 0)
from enum import Enum

class ErrorClassification(Enum):
    TRANSIENT = "transient"
    PERMANENT = "permanent"
    BUDGET = "budget"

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
    """Raised when content exceeds context window and needs re-chunking."""
    def __init__(self, current_chunk_size: int):
        self.current_chunk_size = current_chunk_size
        super().__init__(f"Re-chunk required (current size: {current_chunk_size})")
```

These types have no dependencies on any other Agora module and are importable from Phase 0 onward.

**Module `__all__`**: `agora/errors.py` must define `__all__` to establish a single canonical import path:

```python
__all__ = [
    "ErrorClassification",
    "AgoraError",
    "TransientError",
    "PermanentError",
    "BudgetExhaustedError",
    "ConfigError",
    "DaemonError",
    "ReChunkRequired",
]
```

All consumers import from `agora.errors` directly. No other module re-exports these types.

### Shared `atomic_write()` Utility (`agora.util`)

S01 also provides a shared `atomic_write()` utility in `agora/util.py`, built as part of Phase 0. This utility is needed by S08 (PID file writing) before S07 is implemented:

```python
# agora/util.py — built as part of S01 (Phase 0)
import contextlib
import os
import tempfile
from pathlib import Path

def atomic_write(target: Path, content: str) -> None:
    """Write content to target atomically via temp file + fsync + rename."""
    fd, tmp_path = tempfile.mkstemp(
        dir=target.parent,
        prefix=f".{target.name}.",
        suffix=".tmp"
    )
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target)
    except Exception:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp_path)
        raise
```

S07 re-exports `atomic_write` from `agora.util` for backward compatibility: `from agora.util import atomic_write`. All call sites (S08 PID file, S13, S14, S15, S17 config set) import from `agora.util`.

### Configuration Structure

Configuration is stored as JSON at two levels:
- **User level**: `~/.agora/settings.json` (applies to all projects)
- **Project level**: `.agora/settings.json` in the project root (overrides user config)

**Precedence**: CLI flag > project config > user config > compiled defaults

**Compiled defaults** are built-in (no config file needed):
```json
{
  "processing": {
    "max_file_size_mb": 50,
    "max_agent_iterations": 10
  },
  "llm": {
    "model": "claude-opus-4-6",
    "vision_model": null,
    "fallback_models": ["claude-sonnet-4-6"],
    "context_window_override": null,
    "temperature": 0.0
  },
  "tasks": {
    "lint": {
      "model": "claude-sonnet-4-6"
    },
    "search": {
      "model": "claude-sonnet-4-6"
    }
  },
  "wiki": {
    "path": "wiki",
    "language": "en"
  },
  "raw": {
    "path": "raw",
    "watch": true
  },
  "budgets": {
    "per_file_max_tokens": 100000,
    "daily_max_tokens": 1000000,
    "daily_max_usd": 5.0,
    "session_max_tokens": 500000,
    "session_max_usd": 20.0,
    "alert_threshold_pct": 80.0
  },
  "chunking": {
    "context_reserve_pct": 40
  },
  "categories": {
    "seed": []
  }
}
```

### LLM Configuration

**Primary model** (`llm.model`): The default LLM for ReAct agent processing. Examples: `claude-opus-4-6`, `gpt-4-turbo`, `ollama/llama2`.

**Vision model** (`llm.vision_model`): Optional. For Tier 3 image conversion (S03). If not set, falls back to primary `llm.model`.

**Fallback models** (`llm.fallback_models`): List of models to try if the primary fails. The primary model is always tried first and must NOT appear in this list (to avoid redundant retries). Order matters: first model in the list is tried first after the primary fails. When a model fails with a permanent error (authentication, model not found), the next model in the list is tried. If all models fail, the file is marked as failed.

Example fallback strategy for cost optimization:
```json
"fallback_models": [
  "claude-sonnet-4-6",    // Try cheaper model first
  "claude-opus-4-6"       // Fall back to more capable model if sonnet fails
]
```

**Task-specific overrides** (`tasks.<task>.model`): For specific operations (lint, search, ask), use a different model. Useful for cost optimization or capability matching. If not set, uses `llm.model`.

Example:
```json
"tasks": {
  "lint": {
    "model": "claude-sonnet-4-6"  // Lint doesn't need full Opus
  },
  "ask": {
    "model": "claude-opus-4-6"    // Q&A benefits from best model
  }
}
```

**Context window override** (`llm.context_window_override`): If the LLM's reported context window is incorrect, override it here (in tokens). S06a uses this during chunking calculation.

### Config Loading and Validation

1. **Default config** loaded from compiled defaults (schema above)
2. **User config** (`~/.agora/settings.json`) merged (overrides defaults)
3. **Project config** (`.agora/settings.json`) merged (overrides user config)
4. **CLI flags** override all (not detailed here, but precedence established)
5. **Validation**: All required top-level keys present (config is strict, not permissive)

**Missing files are silently skipped** — if `~/.agora/settings.json` doesn't exist, no error; use user defaults.

**JSON-to-dataclass deserialization**: Use `dacite.from_dict(AgoraConfig, merged_dict, config=dacite.Config(cast=[Path]))` to convert the merged JSON dict into the typed `AgoraConfig` hierarchy. The `cast=[Path]` config handles automatic `str → Path` coercion for all `Path`-typed fields.

**Pre-processing for `tasks` field**: `dacite>=1.8` may not handle `dict[str, TaskConfig]` natively. Before calling `dacite.from_dict()`, pre-process the `tasks` key. **P-03 fix**: Handle both dict and string shorthand: `for k, v in merged_dict.get("tasks", {}).items(): if isinstance(v, str): merged_dict["tasks"][k] = TaskConfig(model=v) elif isinstance(v, dict): merged_dict["tasks"][k] = TaskConfig(**v) else: raise ConfigError(f"tasks.{k}: expected dict or model string, got {type(v).__name__}")`. This allows users to write `"tasks": {"lint": "claude-sonnet-4-6"}` as shorthand for `{"lint": {"model": "claude-sonnet-4-6"}}`.

### Typed Config Model

Configuration is loaded into a typed dataclass hierarchy (not raw dicts):

```python
from dataclasses import dataclass, field
from pathlib import Path

@dataclass(slots=True)
class LLMConfig:
    model: str = "claude-opus-4-6"
    vision_model: str | None = None
    fallback_models: list[str] = field(default_factory=lambda: ["claude-sonnet-4-6"])
    context_window_override: int | None = None
    temperature: float = 0.0
    timeout_seconds: int = 120  # Per-call timeout for litellm.completion()

@dataclass(slots=True)
class TaskConfig:
    model: str | None = None  # Falls back to LLMConfig.model if None

@dataclass(slots=True)
class ProcessingConfig:
    max_file_size_mb: int = 50
    max_agent_iterations: int = 10
    max_retries: int = 3
    retry_backoff_base_seconds: float = 2.0
    health_check_interval_seconds: int = 60
    max_qa_articles: int = 10  # Max articles read per Q&A query (S12)
    max_qa_depth: int = 2       # Max wikilink traversal depth for Q&A (S12)

@dataclass(slots=True)
class BudgetConfig:
    per_file_max_tokens: int = 100_000
    daily_max_tokens: int = 1_000_000
    daily_max_usd: float = 5.0
    session_max_tokens: int = 500_000
    session_max_usd: float = 20.0
    alert_threshold_pct: float = 80.0

@dataclass(slots=True)
class DaemonConfig:
    pid_file: Path = Path(".agora/daemon.pid")
    log_path: Path = Path(".agora/daemon.log")

@dataclass(slots=True)
class LockConfig:
    timeout_seconds: int = 30

@dataclass(slots=True)
class LoggingConfig:
    level: str = "INFO"
    max_size_mb: int = 50
    rotation_count: int = 3
    log_file: Path = Path("~/.agora/agora.log")

@dataclass(slots=True)
class ArchiveConfig:
    stale_days: int = 180

@dataclass(slots=True)
class WikiConfig:
    path: Path = Path("wiki")
    language: str = "en"

@dataclass(slots=True)
class RawConfig:
    path: Path = Path("raw")
    watch: bool = True

@dataclass(slots=True)
class ChunkingConfig:
    context_reserve_pct: int = 40

@dataclass(slots=True)
class CategoriesConfig:
    seed: list[str] = field(default_factory=list)

@dataclass(slots=True)
class AgoraConfig:
    processing: ProcessingConfig = field(default_factory=ProcessingConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    tasks: dict[str, TaskConfig] = field(default_factory=dict)
    budgets: BudgetConfig = field(default_factory=BudgetConfig)
    daemon: DaemonConfig = field(default_factory=DaemonConfig)
    lock: LockConfig = field(default_factory=LockConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    archive: ArchiveConfig = field(default_factory=ArchiveConfig)
    wiki: WikiConfig = field(default_factory=WikiConfig)
    raw: RawConfig = field(default_factory=RawConfig)
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    categories: CategoriesConfig = field(default_factory=CategoriesConfig)
```

**Why dataclasses over pydantic:** No additional dependency. Dataclasses provide type safety and IDE autocomplete. Validation is explicit (a `validate()` method) rather than implicit (pydantic's `__init__`). If pydantic is already a dependency for other reasons, it can replace this.

**Performance:** High-frequency dataclasses (`LLMResponse`, `SearchResult`, `ConversionResult`, `WriteResult`) should use `@dataclass(slots=True)` for reduced memory and faster attribute access. This is a Python 3.10+ feature, compatible with the `>=3.11` requirement. **Note:** `slots=True` should only be used on leaf dataclasses (no inheritance). If a slotted dataclass inherits from another slotted dataclass, Python raises `TypeError` unless slots are carefully managed. The exception hierarchy uses regular classes (not dataclasses), so this is not a concern there. **P-02 fix**: For consistency, all nested config dataclasses (`LLMConfig`, `ProcessingConfig`, `BudgetConfig`, `DaemonConfig`, `LockConfig`, `LoggingConfig`, `ArchiveConfig`, `WikiConfig`, `RawConfig`, `ChunkingConfig`, `CategoriesConfig`) should also use `@dataclass(slots=True)` — they are all leaves with no inheritance. This matches `AgoraConfig`'s `slots=True` and provides minor performance benefits for config access.

**`dacite` dependency rationale:** `dacite` is used solely for `from_dict(AgoraConfig, merged_dict)` deserialization. While a custom recursive `from_dict()` (30-40 lines) could replace it, `dacite` handles edge cases (nested optionals, `list[str]`, `Path` coercion via `cast`) reliably. The `tasks` key pre-processing is needed regardless of approach due to `dict[str, TaskConfig]` semantics. If the dependency is deemed too heavy during implementation, replace with a hand-rolled utility.

### pyproject.toml

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "agora-kb"
version = "0.1.0"
requires-python = ">=3.11"
description = "LLM-powered personal knowledge base"
dependencies = [
    "litellm>=1.40,<2",
    "watchdog>=4.0,<5",
    "pypdf>=4.0,<5",
    "beautifulsoup4>=4.12,<5",
    "python-docx>=1.0,<2",
    "nbformat>=5.9,<6",
    "click>=8.1,<9",
    "filelock>=3.13,<4",
    "charset-normalizer>=3.3,<4",
    "pyyaml>=6.0,<7",
    "dacite>=1.8,<2",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-cov>=5.0",
    "pytest-timeout>=2.0",
    "ruff>=0.4",
    "mypy>=1.10",
]
dashboard = [
    "textual>=0.50",
    "rich>=13.0",
]
charts = [
    "matplotlib>=3.8",
]

[project.scripts]
agora = "agora.cli:main"
```

**Dependency version constraints:**
- All dependencies pinned to major version ranges (`>=X,<Y`)
- `pypdf>=4.0` (renamed from PyPDF2; v4+ has stable API)
- `nbformat>=5.9` (not `nbconvert` — lighter, avoids Jupyter dependency tree)
- `csv` and `json` are stdlib (no version pin needed)
- `click>=8.1` for CLI framework (see below)
- `filelock>=3.13` for cross-platform file locking (S04)

### CLI Framework

Use **`click`** (not `argparse`) for the CLI. With 14+ subcommands, `argparse` becomes verbose and error-prone. `click` provides:
- Decorator-based command definition
- Automatic `--help` generation
- Type validation for arguments
- Built-in support for groups and subcommands

```python
import click

@click.group()
def cli():
    """Agora — LLM-powered personal knowledge base."""
    pass

@cli.command()
def init():
    """Initialize a new Agora project."""
    ...

@cli.command()
@click.option('--foreground', is_flag=True, help='Run in foreground')
def start(foreground: bool):
    """Start the Agora daemon."""
    ...
```

### Exit Codes

All CLI commands return POSIX-standard exit codes:

| Code | Meaning | When |
|------|---------|------|
| 0 | Success | Command completed normally |
| 1 | General error | Unhandled exception, invalid arguments |
| 2 | Usage error | Invalid subcommand, missing required args (click handles this) |
| 3 | Config error | Invalid or missing configuration |
| 4 | Daemon error | Daemon already running, not running, failed to start; also used by `agora process` when daemon is running (S08) |
| 5 | Processing error | File processing failed (e.g., LLM error, conversion error) |

### I/O Conventions

- **Data → stdout**: Structured output (search results, status, stats) goes to stdout
- **Status/progress → stderr**: Progress messages, warnings, and errors go to stderr
- **`--json` flag**: All data-producing commands (`search`, `status`, `stats`, `lint`) accept `--json` for machine-readable JSON output on stdout
- **No color by default in non-TTY**: If stdout is not a terminal, suppress ANSI color codes automatically (click handles this via `click.echo()`)
- **`--quiet` flag**: Suppress non-error output on stderr. Data output still goes to stdout.
- **`--verbose` flag**: Include debug-level output on stderr.

### Test Infrastructure

Test directory structure:
```
tests/
├── conftest.py         # Shared fixtures: tmp_agora_dir, mock_llm, sample_files
├── fixtures/           # Golden-file test data
│   ├── sample.pdf
│   ├── sample.pdf.expected.md
│   ├── sample.docx
│   ├── sample.docx.expected.md
│   └── ...
├── unit/               # Fast, no I/O, no LLM
│   ├── test_config.py
│   ├── test_state.py
│   ├── test_converters.py
│   └── ...
├── integration/        # Slower, real files, mock LLM
│   ├── test_pipeline.py
│   ├── test_agent.py
│   └── ...
└── golden/             # Golden-file comparison tests
    └── test_conversion_golden.py
```

**Key fixtures** (`conftest.py`):
- `tmp_agora_dir`: Creates a temporary directory with `raw/`, `wiki/`, `.agora/` structure
- `mock_llm`: A mock `LLMClient` that returns canned responses (tool calls, text) configurable per test
- `sample_files`: Provides paths to test fixture files in `tests/fixtures/`
- `state_db`: In-memory SQLite database with schema applied

**LLM mock strategy:** Tests never call real LLMs. The `LLMClient` (S06a) is injected via constructor. Tests provide a mock that returns pre-configured `LLMResponse` objects with tool calls matching expected agent behavior.

**Coverage target:** 80% line coverage minimum. Critical paths (state machine, atomic writes, agent loop) should be 95%+.

### agora init

`agora init` scaffolds a new project:

1. Create directories: `raw/`, `wiki/`, `wiki/concepts/`, `wiki/sources/`, `wiki/qa/`, `.agora/`
2. Write `.agora/settings.json` with defaults (merged with any existing config)
3. Write `.agora/daemon.log` (empty, for future logging)
4. **Seed wiki files**: Create minimal placeholder `wiki/_index.md` (YAML header: `title: "Index"`, `date_modified`) and `wiki/_categories.md` (YAML header: `title: "Categories"`, `date_modified`). S07 provides utility functions for full index/category seeding that can be called separately (avoids coupling S01 to S07's file format).
5. **Idempotency**: Running `agora init` twice is safe. Existing config is not overwritten unless explicitly merged. Directories and seed files are created with `exist_ok=True` / skip-if-exists semantics.

## Acceptance Criteria

- [ ] **`agora.errors` module**: `ErrorClassification` enum, `AgoraError`, `TransientError`, `PermanentError`, `BudgetExhaustedError`, `ConfigError`, `DaemonError`, `ReChunkRequired` — all with zero internal dependencies, importable from Phase 0 onward. Module defines `__all__` listing all public types. All consumers import from `agora.errors` directly (no re-exports from other modules).
- [ ] **`agora.util` module**: `atomic_write(target: Path, content: str)` utility — temp file + `os.fsync()` + `os.replace()`, built in Phase 0. Used by S08 (PID file), S07 (wiki writes), S13, S14, S15, S17.
- [ ] **LLM timeout**: `llm.timeout_seconds` config parameter (default: 120) passed to `litellm.completion(timeout=...)`
- [ ] **Fallback model semantics**: `fallback_models` supplements (not includes) the primary model. Primary is always tried first; `fallback_models` list must not contain the primary model.
- [ ] **`CategoriesConfig` dataclass**: `categories.seed: list[str]` matches the nested JSON structure `{"categories": {"seed": []}}`
- [ ] **Phase 4 optional dependencies**: `dashboard = ["textual>=0.50", "rich>=13.0"]`, `charts = ["matplotlib>=3.8"]` in `[project.optional-dependencies]`
- [ ] **`processing.max_qa_articles`**: config key for Q&A article limit (default: 10, used by S12)
- [ ] **`tasks` dict pre-processing**: Pre-process `tasks` key before `dacite.from_dict()` to handle `dict[str, TaskConfig]` deserialization
- [ ] `agora init` creates `raw/`, `wiki/`, `wiki/concepts/`, `wiki/sources/`, `wiki/qa/`, `.agora/` directories
- [ ] `agora init` creates minimal placeholder `wiki/_index.md` (YAML header: `title: "Index"`, `date_modified`) and `wiki/_categories.md` (YAML header: `title: "Categories"`, `date_modified`)
- [ ] `agora init` writes default `.agora/settings.json` with all keys (including LLM config)
- [ ] `agora init` is idempotent — running twice doesn't overwrite existing config (merge only); directories use `exist_ok=True`, seed files skip if already present
- [ ] **Typed config model**: `AgoraConfig` dataclass with nested `LLMConfig`, `ProcessingConfig`, `TaskConfig`
- [ ] **No raw dict access**: All config access through typed dataclass attributes (not `config["llm"]["model"]`)
- [ ] **LLM config**: `llm.model`, `llm.vision_model`, `llm.fallback_models`, `llm.context_window_override`, `llm.temperature`
- [ ] **Task-specific overrides**: `tasks.<task_name>.model` for lint, search, ask (optional, falls back to `llm.model`)
- [ ] **Fallback strategy**: If primary model fails with permanent error, try next in `fallback_models` list
- [ ] **Vision model routing**: S03 uses `llm.vision_model`; if not set, falls back to `llm.model`
- [ ] Config loader resolves: CLI flags > `.agora/settings.json` > `~/.agora/settings.json` > compiled defaults
- [ ] Missing config files are silently skipped (not errors)
- [ ] Config validation: all required top-level keys present; unknown keys rejected; type mismatches raise errors
- [ ] Compiled defaults include all keys including `budgets` section with `daily_max_tokens` and `session_max_tokens` (users override only what they need)
- [ ] **pyproject.toml**: `hatchling` build backend, `requires-python = ">=3.11"`, all dependencies with version ranges
- [ ] **Dependency version constraints**: All deps pinned to major version ranges (`>=X,<Y`). No unpinned dependencies.
- [ ] **CLI framework**: `click` for all subcommands with decorator-based definition and automatic `--help`. **Note**: `budget` is a `@cli.group()` (not a standalone command) with `reset` as its only v1 subcommand (see S17).
- [ ] **Exit codes**: 0 (success), 1 (general error), 2 (usage error), 3 (config error), 4 (daemon error), 5 (processing error)
- [ ] **I/O conventions**: data → stdout, status/errors → stderr. `--json` flag for machine-readable output.
- [ ] **Test infrastructure**: `tests/` directory with `unit/`, `integration/`, `golden/`, `fixtures/`, `conftest.py`
- [ ] **LLM mock strategy**: `LLMClient` injected via constructor; tests use mock returning canned `LLMResponse` objects
- [ ] **Coverage target**: 80% minimum line coverage; critical paths 95%+
- [ ] Tests: unit tests for config layering, precedence, missing files, and init idempotency
- [ ] Tests: unit tests for typed config model (dataclass validation, type checking, including `dacite` coercion of nested `Path` fields from JSON strings and `Optional[Path]` fields)
- [ ] Tests: unit tests for LLM config loading (primary, vision, fallback, task-specific)
- [ ] Tests: unit tests for exit code correctness across commands

## NFRs Applied

- **NFR-07** — Single-user only (no multi-user config concerns)
