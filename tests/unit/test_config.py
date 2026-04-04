import json
from pathlib import Path
from typing import Any

import pytest

from agora.config import (
    AgoraConfig,
    ArchiveConfig,
    BudgetConfig,
    CategoriesConfig,
    ChunkingConfig,
    DaemonConfig,
    LLMConfig,
    LockConfig,
    LoggingConfig,
    ProcessingConfig,
    RawConfig,
    TaskConfig,
    WikiConfig,
    deep_merge,
    load_config,
)
from agora.errors import ConfigError

ALL_CONFIG_CLASSES: list[type] = [
    LLMConfig,
    TaskConfig,
    ProcessingConfig,
    BudgetConfig,
    DaemonConfig,
    LockConfig,
    LoggingConfig,
    ArchiveConfig,
    WikiConfig,
    RawConfig,
    ChunkingConfig,
    CategoriesConfig,
    AgoraConfig,
]


class TestDefaults:
    def test_default_config_no_files(self, tmp_path: Path) -> None:
        cfg = load_config(
            project_path=tmp_path / "nonexistent.json",
            user_path=tmp_path / "nonexistent2.json",
        )
        assert isinstance(cfg, AgoraConfig)
        assert cfg.llm.model == "claude-opus-4-6"

    def test_default_processing(self) -> None:
        cfg = AgoraConfig()
        assert cfg.processing.max_qa_articles == 10
        assert cfg.processing.max_agent_iterations == 10

    def test_default_budgets(self) -> None:
        cfg = AgoraConfig()
        assert cfg.budgets.session_max_tokens == 500_000
        assert cfg.budgets.daily_max_tokens == 1_000_000

    def test_vision_model_defaults_none(self) -> None:
        cfg = AgoraConfig()
        assert cfg.llm.vision_model is None

    def test_context_window_override_defaults_none(self) -> None:
        cfg = AgoraConfig()
        assert cfg.llm.context_window_override is None

    def test_categories_seed_defaults_empty(self) -> None:
        cfg = AgoraConfig()
        assert cfg.categories.seed == []


class TestSlots:
    def test_all_dataclasses_have_slots(self) -> None:
        for cls in ALL_CONFIG_CLASSES:
            assert hasattr(cls, "__slots__"), f"{cls.__name__} missing __slots__"


class TestDeepMerge:
    def test_shallow_override(self) -> None:
        base: dict[str, Any] = {"a": 1, "b": 2}
        override: dict[str, Any] = {"b": 3}
        assert deep_merge(base, override) == {"a": 1, "b": 3}

    def test_recursive_merge(self) -> None:
        base: dict[str, Any] = {"llm": {"model": "a", "temperature": 0.0}}
        override: dict[str, Any] = {"llm": {"model": "b"}}
        result = deep_merge(base, override)
        assert result == {"llm": {"model": "b", "temperature": 0.0}}

    def test_list_replaced_not_concatenated(self) -> None:
        base: dict[str, Any] = {"llm": {"fallback_models": ["a", "b"]}}
        override: dict[str, Any] = {"llm": {"fallback_models": ["c"]}}
        result = deep_merge(base, override)
        assert result["llm"]["fallback_models"] == ["c"]

    def test_does_not_mutate_inputs(self) -> None:
        base: dict[str, Any] = {"llm": {"model": "a"}}
        override: dict[str, Any] = {"llm": {"model": "b"}}
        deep_merge(base, override)
        assert base["llm"]["model"] == "a"


class TestLayeredLoading:
    def test_user_overrides_defaults(self, tmp_path: Path) -> None:
        user_conf = tmp_path / "user.json"
        user_conf.write_text(json.dumps({"llm": {"model": "gpt-4"}}))
        cfg = load_config(
            project_path=tmp_path / "none.json",
            user_path=user_conf,
        )
        assert cfg.llm.model == "gpt-4"
        # Other defaults preserved
        assert cfg.llm.temperature == 0.0

    def test_project_overrides_user(self, tmp_path: Path) -> None:
        user_conf = tmp_path / "user.json"
        user_conf.write_text(json.dumps({"llm": {"model": "gpt-4"}}))
        proj_conf = tmp_path / "project.json"
        proj_conf.write_text(json.dumps({"llm": {"model": "claude-haiku-4-5-20251001"}}))
        cfg = load_config(project_path=proj_conf, user_path=user_conf)
        assert cfg.llm.model == "claude-haiku-4-5-20251001"

    def test_overrides_take_highest_precedence(self, tmp_path: Path) -> None:
        proj_conf = tmp_path / "project.json"
        proj_conf.write_text(json.dumps({"llm": {"model": "gpt-4"}}))
        cfg = load_config(
            project_path=proj_conf,
            user_path=tmp_path / "none.json",
            overrides={"llm": {"model": "override-model"}},
        )
        assert cfg.llm.model == "override-model"

    def test_missing_user_file_silent(self, tmp_path: Path) -> None:
        cfg = load_config(
            project_path=tmp_path / "none.json",
            user_path=tmp_path / "nonexistent.json",
        )
        assert isinstance(cfg, AgoraConfig)

    def test_missing_project_file_silent(self, tmp_path: Path) -> None:
        cfg = load_config(
            project_path=tmp_path / "nonexistent.json",
            user_path=tmp_path / "nonexistent2.json",
        )
        assert isinstance(cfg, AgoraConfig)


class TestDaciteCoercion:
    def test_path_coercion(self, tmp_path: Path) -> None:
        proj = tmp_path / "p.json"
        proj.write_text(json.dumps({"wiki": {"path": "my-wiki"}}))
        cfg = load_config(
            project_path=proj,
            user_path=tmp_path / "none.json",
        )
        assert isinstance(cfg.wiki.path, Path)
        assert cfg.wiki.path == Path("my-wiki")


class TestTasksPreprocessing:
    def test_string_shorthand(self, tmp_path: Path) -> None:
        proj = tmp_path / "p.json"
        proj.write_text(json.dumps({"tasks": {"lint": "claude-sonnet-4-6"}}))
        cfg = load_config(
            project_path=proj,
            user_path=tmp_path / "none.json",
        )
        assert cfg.tasks["lint"].model == "claude-sonnet-4-6"

    def test_dict_form(self, tmp_path: Path) -> None:
        proj = tmp_path / "p.json"
        proj.write_text(json.dumps({"tasks": {"lint": {"model": "gpt-4"}}}))
        cfg = load_config(
            project_path=proj,
            user_path=tmp_path / "none.json",
        )
        assert cfg.tasks["lint"].model == "gpt-4"

    def test_invalid_type_raises(self, tmp_path: Path) -> None:
        proj = tmp_path / "p.json"
        proj.write_text(json.dumps({"tasks": {"lint": 42}}))
        with pytest.raises(ConfigError, match=r"tasks\.lint"):
            load_config(
                project_path=proj,
                user_path=tmp_path / "none.json",
            )


class TestValidation:
    def test_unknown_top_level_key_raises(self, tmp_path: Path) -> None:
        proj = tmp_path / "p.json"
        proj.write_text(json.dumps({"unknown_key": True}))
        with pytest.raises(ConfigError, match="Unknown config keys"):
            load_config(
                project_path=proj,
                user_path=tmp_path / "none.json",
            )

    def test_fallback_contains_primary_raises(self, tmp_path: Path) -> None:
        proj = tmp_path / "p.json"
        proj.write_text(
            json.dumps(
                {
                    "llm": {
                        "model": "claude-opus-4-6",
                        "fallback_models": ["claude-opus-4-6", "gpt-4"],
                    }
                }
            )
        )
        with pytest.raises(ConfigError, match="fallback_models"):
            load_config(
                project_path=proj,
                user_path=tmp_path / "none.json",
            )
