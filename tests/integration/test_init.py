from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from agora.cli import cli


class TestInitCreatesStructure:
    def test_creates_all_directories(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=tmp_path):
            result = runner.invoke(cli, ["init"])
            assert result.exit_code == 0

            for d in ["raw", "wiki", "wiki/concepts", "wiki/sources", "wiki/qa", ".agora"]:
                assert Path(d).is_dir(), f"Missing directory: {d}"

    def test_creates_settings_json(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=tmp_path):
            runner.invoke(cli, ["init"])
            settings = Path(".agora/settings.json")
            assert settings.exists()
            data = json.loads(settings.read_text())
            expected_keys = {
                "processing",
                "llm",
                "tasks",
                "budgets",
                "daemon",
                "lock",
                "logging",
                "archive",
                "wiki",
                "raw",
                "chunking",
                "categories",
            }
            assert set(data.keys()) == expected_keys

    def test_creates_seed_wiki_files(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=tmp_path):
            runner.invoke(cli, ["init"])

            index = Path("wiki/_index.md")
            assert index.exists()
            content = index.read_text()
            assert 'title: "Index"' in content
            assert "date_modified:" in content

            cats = Path("wiki/_categories.md")
            assert cats.exists()
            content = cats.read_text()
            assert 'title: "Categories"' in content

    def test_creates_daemon_log(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=tmp_path):
            runner.invoke(cli, ["init"])
            assert Path(".agora/daemon.log").exists()


class TestInitIdempotent:
    def test_config_preserved_on_second_run(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=tmp_path):
            runner.invoke(cli, ["init"])

            # Modify config
            settings = Path(".agora/settings.json")
            data = json.loads(settings.read_text())
            data["llm"]["model"] = "custom-model"
            settings.write_text(json.dumps(data, indent=2))

            # Run init again
            result = runner.invoke(cli, ["init"])
            assert result.exit_code == 0

            # Custom value preserved
            data2 = json.loads(settings.read_text())
            assert data2["llm"]["model"] == "custom-model"

    def test_seed_files_not_overwritten(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=tmp_path):
            runner.invoke(cli, ["init"])

            # Modify seed file
            index = Path("wiki/_index.md")
            index.write_text("custom content")

            # Run init again
            runner.invoke(cli, ["init"])

            # Custom content preserved
            assert index.read_text() == "custom content"

    def test_exits_zero_twice(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=tmp_path):
            r1 = runner.invoke(cli, ["init"])
            r2 = runner.invoke(cli, ["init"])
            assert r1.exit_code == 0
            assert r2.exit_code == 0

    def test_merges_defaults_into_partial_config(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=tmp_path):
            # Create partial config before init
            Path(".agora").mkdir()
            partial = {"llm": {"model": "my-model"}}
            Path(".agora/settings.json").write_text(json.dumps(partial))

            result = runner.invoke(cli, ["init"])
            assert result.exit_code == 0

            data = json.loads(Path(".agora/settings.json").read_text())
            # User value preserved
            assert data["llm"]["model"] == "my-model"
            # Defaults filled in
            assert "processing" in data
            assert "budgets" in data


class TestInitQuiet:
    def test_quiet_suppresses_stderr(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=tmp_path):
            result = runner.invoke(cli, ["--quiet", "init"])
            assert result.exit_code == 0
            # With --quiet, no status messages should appear in output
            assert "Created" not in result.output
            assert "Initialized" not in result.output
