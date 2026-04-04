from __future__ import annotations

import sqlite3
from collections.abc import Generator
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from agora.state import get_connection, init_db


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
def state_db(tmp_path: Path) -> Generator[sqlite3.Connection, None, None]:
    """Provide a file-backed SQLite database with full schema for unit tests.

    Uses a file in ``tmp_path`` so WAL mode works correctly (WAL is not
    supported for ``:memory:`` databases).  The connection has all pragmas
    applied and the schema initialised via ``init_db()``.
    """
    db_path = tmp_path / "test_state.db"
    with get_connection(db_path) as conn:
        init_db(conn)
        yield conn


@pytest.fixture()
def state_db_wal(tmp_path: Path) -> Generator[tuple[Path, sqlite3.Connection], None, None]:
    """Provide a file-backed WAL-mode database for integration tests.

    Returns a ``(db_path, conn)`` tuple so tests can open additional
    connections to the same file.
    """
    db_path = tmp_path / "test_state_wal.db"
    with get_connection(db_path) as conn:
        init_db(conn)
        yield db_path, conn
