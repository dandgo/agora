# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this directory.

## Architecture Decision Records

This directory contains Architecture Decision Records (ADRs) for the Agora project. Each ADR documents a significant technical decision, its context, and consequences.

**When making new architectural decisions**, create a new ADR with the next sequential number following the format below, and add it to the index.

## Format

Each ADR follows this structure:
- **Status**: Accepted, Proposed, Deprecated, Superseded
- **Context**: Why the decision was needed
- **Decision**: What was decided
- **Consequences**: Trade-offs and implications

## Index

| ADR | Title | Status |
|-----|-------|--------|
| [001](001-split-llm-client-from-agent.md) | Split LLM client from ReAct agent | Accepted |
| [002](002-sqlite-wal-mode.md) | SQLite WAL mode for concurrent access | Accepted |
| [003](003-synchronous-daemon-with-watchdog-thread.md) | Synchronous daemon with watchdog thread | Accepted |
| [004](004-pipeline-orchestration-in-daemon.md) | Pipeline orchestration owned by daemon | Accepted |
| [005](005-deterministic-backlinks.md) | Deterministic backlink maintenance | Accepted |
| [006](006-filelock-library.md) | filelock library for write coordination | Accepted |
| [007](007-atomic-write-pattern.md) | Atomic write with fsync and os.replace | Accepted |
| [008](008-no-cross-file-atomicity.md) | No cross-file atomicity — idempotent reprocessing | Accepted |
| [009](009-model-fallback-and-task-overrides.md) | Model fallback and task-specific overrides | Accepted |
| [010](010-click-cli-framework.md) | Click as CLI framework | Accepted |
| [011](011-typed-config-dataclasses.md) | Typed config with dataclasses | Accepted |
| [012](012-bounded-context-not-o1.md) | Bounded context per operation (not O(1)) | Accepted |
| [013](013-v1-lint-deterministic-rules-only.md) | V1 lint: deterministic rules only | Accepted |
| [014](014-web-search-deferred-to-v2.md) | Web search deferred to v2 | Accepted |
| [015](015-dry-run-writer-abstraction.md) | DryRunWriter abstraction for testability | Accepted |
| [016](016-provenance-dual-authority.md) | Provenance dual-authority model (SQLite + YAML) | Accepted |
| [017](017-lightweight-format-dependencies.md) | Lightweight format conversion dependencies | Accepted |
| [018](018-agent-tool-call-only-output.md) | Agent tool-call-only output | Accepted |
| [019](019-shared-pipeline-factory.md) | Shared pipeline factory pattern | Accepted |
| [020](020-done-pending-state-transition.md) | Done-to-pending state transition for modified files | Accepted |
