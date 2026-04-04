import datetime
import json
import sys
from pathlib import Path

import click

from agora.config import compiled_defaults, deep_merge, load_config
from agora.errors import AgoraError, ConfigError, DaemonError, LockTimeoutError
from agora.log import configure_logging
from agora.util import atomic_write

EXIT_SUCCESS = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_CONFIG = 3
EXIT_DAEMON = 4
EXIT_PROCESSING = 5


@click.group()
@click.option("--json", "json_output", is_flag=True, help="Machine-readable JSON output")
@click.option("--quiet", is_flag=True, help="Suppress non-error output on stderr")
@click.option("--verbose", is_flag=True, help="Debug-level output on stderr")
@click.pass_context
def cli(ctx: click.Context, json_output: bool, quiet: bool, verbose: bool) -> None:
    """Agora — LLM-powered personal knowledge base."""
    if quiet and verbose:
        raise click.UsageError("--quiet and --verbose are mutually exclusive")

    ctx.ensure_object(dict)
    ctx.obj["json"] = json_output
    ctx.obj["quiet"] = quiet
    ctx.obj["verbose"] = verbose

    config = load_config()
    log_config = config.logging

    if verbose:
        log_config = config.logging.__class__(
            level="DEBUG",
            max_size_mb=log_config.max_size_mb,
            rotation_count=log_config.rotation_count,
            log_file=log_config.log_file,
        )
    elif quiet:
        log_config = config.logging.__class__(
            level="WARNING",
            max_size_mb=log_config.max_size_mb,
            rotation_count=log_config.rotation_count,
            log_file=log_config.log_file,
        )

    foreground = ctx.params.get("foreground", False) or False
    configure_logging(log_config, foreground=foreground)


# ---------------------------------------------------------------------------
# agora init
# ---------------------------------------------------------------------------


@cli.command()
@click.pass_context
def init(ctx: click.Context) -> None:
    """Initialize a new Agora project."""
    quiet = ctx.obj.get("quiet", False)

    # 1. Create directories
    dirs = [
        Path("raw"),
        Path("wiki"),
        Path("wiki/concepts"),
        Path("wiki/sources"),
        Path("wiki/qa"),
        Path(".agora"),
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
        if not quiet:
            click.echo(f"  Created {d}/", err=True)

    # 2. Write .agora/settings.json
    settings_path = Path(".agora/settings.json")
    defaults = compiled_defaults()
    if settings_path.exists():
        existing = json.loads(settings_path.read_text(encoding="utf-8"))
        merged = deep_merge(defaults, existing)
        atomic_write(settings_path, json.dumps(merged, indent=2) + "\n")
        if not quiet:
            click.echo("  Merged .agora/settings.json", err=True)
    else:
        atomic_write(settings_path, json.dumps(defaults, indent=2) + "\n")
        if not quiet:
            click.echo("  Created .agora/settings.json", err=True)

    # 3. Seed wiki files (skip if exist)
    today = datetime.date.today().isoformat()
    seed_files = {
        Path("wiki/_index.md"): f'---\ntitle: "Index"\ndate_modified: "{today}"\n---\n',
        Path("wiki/_categories.md"): f'---\ntitle: "Categories"\ndate_modified: "{today}"\n---\n',
    }
    for path, content in seed_files.items():
        if not path.exists():
            atomic_write(path, content)
            if not quiet:
                click.echo(f"  Created {path}", err=True)
        elif not quiet:
            click.echo(f"  Skipped {path} (already exists)", err=True)

    # 4. Touch daemon log
    Path(".agora/daemon.log").touch(exist_ok=True)

    if not quiet:
        click.echo("Initialized Agora project.", err=True)


# ---------------------------------------------------------------------------
# Stub subcommands
# ---------------------------------------------------------------------------


def _not_implemented() -> None:
    raise click.ClickException("Not yet implemented")


@cli.command()
@click.option("--foreground", is_flag=True, help="Run in foreground")
def start(foreground: bool) -> None:
    """Start the Agora daemon."""
    _not_implemented()


@cli.command()
def stop() -> None:
    """Stop the Agora daemon."""
    _not_implemented()


@cli.command()
def status() -> None:
    """Show daemon status."""
    _not_implemented()


@cli.command()
@click.argument("file", required=False)
@click.option("--all", "process_all", is_flag=True, help="Process all files")
@click.option("--dry-run", is_flag=True, help="Preview without writing")
def process(file: str | None, process_all: bool, dry_run: bool) -> None:
    """Process a file or all files."""
    _not_implemented()


@cli.command()
@click.argument("query")
def search(query: str) -> None:
    """Search the wiki."""
    _not_implemented()


@cli.command()
def lint() -> None:
    """Run consistency checks on the wiki."""
    _not_implemented()


@cli.command()
def archive() -> None:
    """Archive stale articles."""
    _not_implemented()


@cli.command()
@click.argument("file")
def retract(file: str) -> None:
    """Retract a source file and its derived articles."""
    _not_implemented()


@cli.command()
@click.argument("question")
def ask(question: str) -> None:
    """Ask a question against the wiki."""
    _not_implemented()


@cli.command()
def stats() -> None:
    """Show wiki statistics."""
    _not_implemented()


@cli.command(name="dry-run")
@click.argument("file")
def dry_run(file: str) -> None:
    """Preview processing without writing."""
    _not_implemented()


@cli.command()
def logs() -> None:
    """Tail the daemon log."""
    _not_implemented()


# ---------------------------------------------------------------------------
# config group
# ---------------------------------------------------------------------------


@cli.group(invoke_without_command=True)
@click.pass_context
def config(ctx: click.Context) -> None:
    """Show or modify configuration."""
    if ctx.invoked_subcommand is None:
        _not_implemented()


@config.command(name="set")
@click.argument("key")
@click.argument("value")
def config_set(key: str, value: str) -> None:
    """Set a configuration value."""
    _not_implemented()


# ---------------------------------------------------------------------------
# budget group
# ---------------------------------------------------------------------------


@cli.group()
def budget() -> None:
    """Manage token and cost budgets."""


@budget.command()
def reset() -> None:
    """Reset budget counters."""
    _not_implemented()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """CLI entry point with error-to-exit-code mapping."""
    try:
        cli(standalone_mode=False)
    except click.UsageError as exc:
        click.echo(f"Usage error: {exc}", err=True)
        sys.exit(EXIT_USAGE)
    except click.ClickException as exc:
        exc.show()
        sys.exit(EXIT_ERROR)
    except ConfigError as exc:
        click.echo(f"Config error: {exc}", err=True)
        sys.exit(EXIT_CONFIG)
    except LockTimeoutError as exc:
        click.echo(f"Lock error: {exc}", err=True)
        sys.exit(EXIT_DAEMON)
    except DaemonError as exc:
        click.echo(f"Daemon error: {exc}", err=True)
        sys.exit(EXIT_DAEMON)
    except AgoraError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(EXIT_ERROR)
