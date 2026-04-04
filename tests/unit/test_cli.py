from __future__ import annotations

from click.testing import CliRunner

from agora.cli import cli


class TestHelpOutput:
    def test_help_exits_zero(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0

    def test_help_lists_all_subcommands(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])
        expected = [
            "init",
            "start",
            "stop",
            "status",
            "process",
            "search",
            "lint",
            "archive",
            "retract",
            "ask",
            "stats",
            "dry-run",
            "logs",
            "config",
            "budget",
        ]
        for cmd in expected:
            assert cmd in result.output, f"Missing subcommand: {cmd}"

    def test_init_help_exits_zero(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["init", "--help"])
        assert result.exit_code == 0


class TestBudgetGroup:
    def test_budget_is_group(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["budget", "--help"])
        assert result.exit_code == 0
        assert "reset" in result.output

    def test_budget_reset_help(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["budget", "reset", "--help"])
        assert result.exit_code == 0


class TestConfigGroup:
    def test_config_set_help(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["config", "set", "--help"])
        assert result.exit_code == 0


class TestGlobalFlags:
    def test_json_flag_accepted(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["--json", "--help"])
        assert result.exit_code == 0

    def test_quiet_flag_accepted(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["--quiet", "--help"])
        assert result.exit_code == 0

    def test_verbose_flag_accepted(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["--verbose", "--help"])
        assert result.exit_code == 0


class TestStubsReturnError:
    def test_stub_command_returns_error(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["start"])
        assert result.exit_code != 0
