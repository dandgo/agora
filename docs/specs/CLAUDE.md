# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this directory.

## Implementation Specs

Each file is a self-contained implementation spec for a discrete unit of work. Specs define: summary, requirements covered, dependencies, design references, architecture, acceptance criteria, and applicable NFRs.

## Phases and Dependencies

### Phase 1 — Foundation (S01 is root; S02-S05 parallel after S01)

| Spec | Name | Key Concern |
|------|------|-------------|
| S01 | Project Scaffolding & Config | `pyproject.toml`, typed config (`AgoraConfig` dataclass), `click` CLI, `agora init`, exit codes, test infrastructure |
| S02 | SQLite State Layer | WAL mode, connection management, schema versioning (`_meta` table), state machine, SHA-256 dedup, integrity checks |
| S03 | Format Conversion | Converter registry (extension → handler), Tiers 1-3, vision LLM for images, file-type allowlist (NFR-12) |
| S04 | File Locking | `filelock` library, write coordination between daemon and CLI |
| S05 | Logging Infrastructure | `RotatingFileHandler`, structured file-based logging with rotation |

### Phase 2 — Core Pipeline (strictly sequential: S06a → S06 → S07 → S08 → S09; S10 core logic can build parallel after S01/S02, integrates into S08 pipeline later)

| Spec | Name | Key Concern |
|------|------|-------------|
| S06a | LLM Client & Chunking | `litellm` wrapper, model selection/fallback, context window resolution, 3 chunking strategies, token counting |
| S06 | ReAct Agent Orchestration | Agent loop, 7-tool registry, stopping conditions, reflection validation, article matching (4-step), prompt structure |
| S07 | Wiki Structure & Article Schema | Frontmatter schema, wikilinks, backlink maintenance, `_index.md`/`_categories.md`, `atomic_write()` shared utility, FTS population |
| S08 | Daemon Lifecycle | Concurrency model, pipeline orchestration (call graph), daemonization, PID management, watchdog debouncing, `agora process` |
| S09 | Error Handling & Resilience | Retry with backoff, dead-letter queue, offline resilience, filesystem failure classification |
| S10 | Token Budgets & Cost Tracking | Per-file/daily/session guards, metrics recording, daemon pause on exhaustion |

### Phase 3 — Features (mostly parallel, can start after S07)

| Spec | Name | Key Concern |
|------|------|-------------|
| S11 | CLI Search (FTS5) | `agora search`, FTS5 index, prefix/boolean queries, `--reindex`, top-N configurable |
| S12 | Q&A System | `agora ask`, LLM-powered reasoning over search results |
| S13 | Lint & Health Checks | 5 deterministic rules (no LLM in v1), backlink discovery, partial failure recovery |
| S14 | Source Retraction | Remove raw file and cascade to wiki articles |
| S15 | Archive | Archive old/low-quality articles |
| S16 | Dry-Run Preview | `DryRunWriter` abstraction, budget tracking still applies |

### Phase 4 — Polish

| Spec | Name | Key Concern |
|------|------|-------------|
| S17 | Utility Commands | `agora config/stats/logs`, config set validation |
| S18 | Wiki Language | Prompt modification for target language |
| S19 | Dashboard | `rich` or `textual` TUI (undecided) |
| S20 | Sidecar Metadata | `.meta.yaml` files loaded during S03, before agent |
| S21 | Output Formats | Alternative output beyond markdown |

## Cross-Spec Patterns

- **Shared error types**: `agora.errors` module (built in S01, Phase 0) provides `ErrorClassification`, `AgoraError`, `TransientError`, `PermanentError`, `BudgetExhaustedError`, `ConfigError`, `DaemonError`, `ReChunkRequired` — used by S06a, S09, S03, S08. Defines `__all__`; all consumers import directly (no re-exports).
- **Atomic writes**: `agora.util` module (built in S01, Phase 0) provides `atomic_write()` — reused by S07, S08, S13, S14, S15, S17
- **LLM access**: All LLM calls go through S06a `LLMClient` — no direct `litellm` imports elsewhere
- **Error handling**: S09 provides retry logic and dead-letter handling; S06a maps `litellm` exceptions to transient/permanent using shared `ErrorClassification` from `agora.errors`
- **File locking**: S04 `filelock` used by S08 (daemon) and all write CLI commands; lock is per-write-operation, NOT held during LLM calls
- **FTS index**: S02 creates `search_fts` table and provides shared query helper, S07 populates it on article write, S11 provides CLI wrapper, S06 uses S02's query helper for `search_wiki` tool

## Validation

- `validation-checklist.yaml` — persistent tracking of all spec findings (mechanical + judgment), with status and severity
- Run `python scripts/validate_specs.py` from the project root for deterministic cross-reference checks
