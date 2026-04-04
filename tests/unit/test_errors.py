from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

from agora.errors import (
    AgoraError,
    BudgetExhaustedError,
    ConfigError,
    DaemonError,
    ErrorClassification,
    PermanentError,
    ReChunkRequired,
    TransientError,
)


class TestErrorHierarchy:
    def test_all_inherit_from_agora_error(self) -> None:
        for cls in (
            TransientError,
            PermanentError,
            BudgetExhaustedError,
            ConfigError,
            DaemonError,
            ReChunkRequired,
        ):
            assert issubclass(cls, AgoraError), f"{cls.__name__} not subclass of AgoraError"

    def test_agora_error_inherits_from_exception(self) -> None:
        assert issubclass(AgoraError, Exception)

    def test_catchable_as_base(self) -> None:
        with pytest.raises(AgoraError):
            raise TransientError("test")

    def test_catchable_as_exception(self) -> None:
        with pytest.raises(PermanentError):
            raise PermanentError("test")


class TestErrorClassification:
    def test_transient_value(self) -> None:
        assert ErrorClassification.TRANSIENT.value == "transient"

    def test_permanent_value(self) -> None:
        assert ErrorClassification.PERMANENT.value == "permanent"

    def test_budget_value(self) -> None:
        assert ErrorClassification.BUDGET.value == "budget"

    def test_enum_has_three_members(self) -> None:
        assert len(ErrorClassification) == 3


class TestReChunkRequired:
    def test_stores_chunk_size(self) -> None:
        e = ReChunkRequired(512)
        assert e.current_chunk_size == 512

    def test_message_format(self) -> None:
        e = ReChunkRequired(512)
        assert str(e) == "Re-chunk required (current size: 512)"


class TestModuleAll:
    def test_all_contains_expected_names(self) -> None:
        import agora.errors

        expected = {
            "ErrorClassification",
            "AgoraError",
            "TransientError",
            "PermanentError",
            "BudgetExhaustedError",
            "ConfigError",
            "DaemonError",
            "LockTimeoutError",
            "ReChunkRequired",
        }
        assert set(agora.errors.__all__) == expected

    def test_all_has_nine_entries(self) -> None:
        import agora.errors

        assert len(agora.errors.__all__) == 9


class TestNoInternalImports:
    def test_errors_module_no_internal_imports(self) -> None:
        source_path = Path(inspect.getfile(AgoraError))
        tree = ast.parse(source_path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("agora."), (
                    f"Found internal import: from {node.module}"
                )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("agora."), (
                        f"Found internal import: import {alias.name}"
                    )
