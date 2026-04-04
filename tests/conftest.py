from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import MagicMock

import pytest


@pytest.fixture()
def tmp_agora_dir(tmp_path: Path) -> Path:
    """Create a temporary directory with the standard Agora structure."""
    (tmp_path / "raw").mkdir()
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "concepts").mkdir()
    (tmp_path / "wiki" / "sources").mkdir()
    (tmp_path / "wiki" / "qa").mkdir()
    (tmp_path / ".agora").mkdir()
    return tmp_path


@pytest.fixture()
def mock_llm() -> MagicMock:
    """Placeholder mock for the LLMClient (defined in S06a)."""
    mock = MagicMock()
    mock.complete.return_value = MagicMock(
        text="mock response",
        tool_calls=[],
        input_tokens=10,
        output_tokens=20,
    )
    return mock


@pytest.fixture()
def sample_files() -> Path:
    """Return the path to the test fixtures directory."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture()
def state_db() -> sqlite3.Connection:
    """Provide an in-memory SQLite database (schema stubbed for S02)."""
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS _meta (key TEXT PRIMARY KEY, value TEXT)"
    )
    return conn
