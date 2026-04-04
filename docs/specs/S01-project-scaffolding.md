# S01 — Project Scaffolding & Config

## Summary

Establish the foundational project structure: layered configuration system (CLI flags > project > user defaults), `agora init` command that scaffolds directories and default config, and the CLI entry point with argument parsing. This is the first ticket — everything else depends on it.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-14 | Layered config: `~/.agora/settings.json` + project-level | Must |
| FR-15 | `agora init` scaffolds directory structure and default config | Must |

## Depends On

None — this is the root of the dependency graph.

## Design References

- **Configuration**: `docs/requirements.md` — Configuration section (layered precedence, full JSON schema)
- **CLI Commands**: `docs/requirements.md` — CLI Commands section (`agora init`)
- **Directory structure**: `docs/requirements.md` — Knowledge Store section (`wiki/`, `raw/`)

## Acceptance Criteria

- [ ] `agora init` creates `raw/`, `wiki/`, `.agora/` directories
- [ ] `agora init` writes default `.agora/settings.json` with all config keys
- [ ] Config loader resolves: CLI flags > `.agora/settings.json` > `~/.agora/settings.json`
- [ ] Missing config files are silently skipped (not errors)
- [ ] `agora init` is idempotent — running twice doesn't overwrite existing config
- [ ] CLI entry point (`agora`) parses subcommands and routes to handlers
- [ ] Config schema matches the JSON structure in requirements
- [ ] Tests: unit tests for config layering, precedence, missing files, and init idempotency

## NFRs Applied

- **NFR-07** — Single-user only (no multi-user config concerns)
