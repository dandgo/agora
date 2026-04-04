import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import dacite

from agora.errors import ConfigError

__all__ = [
    "AgoraConfig",
    "ArchiveConfig",
    "BudgetConfig",
    "CategoriesConfig",
    "ChunkingConfig",
    "DaemonConfig",
    "LLMConfig",
    "LockConfig",
    "LoggingConfig",
    "ProcessingConfig",
    "RawConfig",
    "TaskConfig",
    "WikiConfig",
    "deep_merge",
    "load_config",
]


@dataclass(slots=True)
class LLMConfig:
    model: str = "claude-opus-4-6"
    vision_model: str | None = None
    fallback_models: list[str] = field(default_factory=lambda: ["claude-sonnet-4-6"])
    context_window_override: int | None = None
    temperature: float = 0.0
    timeout_seconds: int = 120


@dataclass(slots=True)
class TaskConfig:
    model: str | None = None


@dataclass(slots=True)
class ProcessingConfig:
    max_file_size_mb: int = 50
    max_agent_iterations: int = 10
    max_retries: int = 3
    retry_backoff_base_seconds: float = 2.0
    health_check_interval_seconds: int = 60
    max_qa_articles: int = 10
    max_qa_depth: int = 2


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
    seed: list[str] = field(default_factory=lambda: list[str]())


@dataclass(slots=True)
class AgoraConfig:
    processing: ProcessingConfig = field(default_factory=ProcessingConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    tasks: dict[str, TaskConfig] = field(default_factory=lambda: dict[str, TaskConfig]())
    budgets: BudgetConfig = field(default_factory=BudgetConfig)
    daemon: DaemonConfig = field(default_factory=DaemonConfig)
    lock: LockConfig = field(default_factory=LockConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    archive: ArchiveConfig = field(default_factory=ArchiveConfig)
    wiki: WikiConfig = field(default_factory=WikiConfig)
    raw: RawConfig = field(default_factory=RawConfig)
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    categories: CategoriesConfig = field(default_factory=CategoriesConfig)

    def validate(self) -> None:
        if self.llm.model in self.llm.fallback_models:
            raise ConfigError(
                "Primary model must not appear in fallback_models"
            )


# ---------------------------------------------------------------------------
# Compiled defaults — matches the spec JSON exactly
# ---------------------------------------------------------------------------

_COMPILED_DEFAULTS: dict[str, Any] = {
    "processing": {
        "max_file_size_mb": 50,
        "max_agent_iterations": 10,
        "max_retries": 3,
        "retry_backoff_base_seconds": 2.0,
        "health_check_interval_seconds": 60,
        "max_qa_articles": 10,
        "max_qa_depth": 2,
    },
    "llm": {
        "model": "claude-opus-4-6",
        "vision_model": None,
        "fallback_models": ["claude-sonnet-4-6"],
        "context_window_override": None,
        "temperature": 0.0,
        "timeout_seconds": 120,
    },
    "tasks": {
        "lint": {"model": "claude-sonnet-4-6"},
        "search": {"model": "claude-sonnet-4-6"},
    },
    "budgets": {
        "per_file_max_tokens": 100000,
        "daily_max_tokens": 1000000,
        "daily_max_usd": 5.0,
        "session_max_tokens": 500000,
        "session_max_usd": 20.0,
        "alert_threshold_pct": 80.0,
    },
    "daemon": {
        "pid_file": ".agora/daemon.pid",
        "log_path": ".agora/daemon.log",
    },
    "lock": {
        "timeout_seconds": 30,
    },
    "logging": {
        "level": "INFO",
        "max_size_mb": 50,
        "rotation_count": 3,
        "log_file": "~/.agora/agora.log",
    },
    "archive": {
        "stale_days": 180,
    },
    "wiki": {
        "path": "wiki",
        "language": "en",
    },
    "raw": {
        "path": "raw",
        "watch": True,
    },
    "chunking": {
        "context_reserve_pct": 40,
    },
    "categories": {
        "seed": [],
    },
}


def compiled_defaults() -> dict[str, Any]:
    """Return a deep copy of the compiled default config dict."""
    result: dict[str, Any] = json.loads(json.dumps(_COMPILED_DEFAULTS))
    return result


# ---------------------------------------------------------------------------
# Config loading helpers
# ---------------------------------------------------------------------------


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge *override* into *base*. Lists are replaced, not concatenated."""
    result = dict(base)
    for key, value in override.items():
        base_val = result.get(key)
        if isinstance(base_val, dict) and isinstance(value, dict):
            result[key] = deep_merge(
                cast(dict[str, Any], base_val),
                cast(dict[str, Any], value),
            )
        else:
            result[key] = value
    return result


def _preprocess_tasks(data: dict[str, Any]) -> None:
    """Convert tasks values (string shorthand or dict) to plain dicts for dacite."""
    tasks = data.get("tasks")
    if tasks is None:
        return
    for key, value in tasks.items():
        if isinstance(value, str):
            tasks[key] = {"model": value}
        elif isinstance(value, dict):
            pass  # already correct
        else:
            raise ConfigError(
                f"tasks.{key}: expected dict or model string, got {type(value).__name__}"
            )


def _load_json(path: Path) -> dict[str, Any] | None:
    """Load a JSON file, returning None if the file does not exist."""
    try:
        result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    return result


def load_config(
    *,
    project_path: Path | None = None,
    user_path: Path | None = None,
    overrides: dict[str, Any] | None = None,
) -> AgoraConfig:
    """Load, merge, validate, and return an AgoraConfig.

    Precedence (highest to lowest):
        overrides > project config > user config > compiled defaults
    """
    merged = compiled_defaults()

    # User config
    user_file = user_path or Path("~/.agora/settings.json").expanduser()
    user_data = _load_json(user_file)
    if user_data is not None:
        merged = deep_merge(merged, user_data)

    # Project config
    project_file = project_path or Path(".agora/settings.json")
    project_data = _load_json(project_file)
    if project_data is not None:
        merged = deep_merge(merged, project_data)

    # CLI / programmatic overrides
    if overrides:
        merged = deep_merge(merged, overrides)

    # Reject unknown top-level keys
    known_keys = {f.name for f in AgoraConfig.__dataclass_fields__.values()}
    unknown = set(merged.keys()) - known_keys
    if unknown:
        raise ConfigError(f"Unknown config keys: {sorted(unknown)}")

    # Pre-process tasks before dacite
    _preprocess_tasks(merged)

    # Deserialize
    config = dacite.from_dict(
        AgoraConfig,
        merged,
        config=dacite.Config(cast=[Path]),
    )

    config.validate()
    return config
