# ADR-010: Click as CLI Framework

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-26, m-32

## Context

Agora has 14+ subcommands. With `argparse`, each command requires verbose boilerplate for argument parsing, help text, and type validation.

## Decision

Use `click` (not `argparse`, not `typer`) for the CLI:
- Decorator-based command definition
- Automatic `--help` generation
- Built-in type validation
- Native support for command groups and subcommands
- No heavy dependencies (unlike `typer` which pulls in `rich`)

## Consequences

- One additional dependency (`click>=8.1`)
- Cleaner command definitions (~50% less code than argparse)
- Automatic help text and usage errors (exit code 2)
- `typer` was considered but adds unnecessary complexity for this project's needs
