# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this directory.

## Project Overview

Agora is a personal LLM-powered knowledge base system inspired by Andrej Karpathy's approach. Raw material (articles, papers, repos, images) goes into `raw/`, a ReAct agent ingests and structures it into interlinked markdown wiki articles in `wiki/`.

**This is not a RAG system.** No vector store, no embeddings, no retrieval pipeline. The `.md` files are the context — the agent reads indexes, summaries, and articles directly. Context is bounded per operation regardless of wiki size (see ADR-012).

## Project Structure

```
agora/                  — main Python package (see agora/CLAUDE.md)
tests/                  — test suite (unit/, integration/, fixtures/, golden/)
  conftest.py           — shared pytest fixtures (tmp_agora_dir, state_db, state_db_wal, mock_llm)
docs/
  requirements.md       — full requirements (FRs, NFRs, design details)
  specs/                — 22 implementation specs in 4 phases (see docs/specs/CLAUDE.md)
  architecture/decisions/ — ADRs (see docs/architecture/decisions/CLAUDE.md)
scripts/
  validate_specs.py     — deterministic cross-reference checks (10 checks)
```

## Specs

Implementation specs live in `docs/specs/`. Each file covers a discrete implementation unit derived from the requirements, organized in 4 phases:

- **Phase 1 — Foundation** (S01-S05): config, SQLite state, format conversion, file locking, logging
- **Phase 2 — Core Pipeline** (S06a, S06-S10): LLM client/chunking, ReAct agent, wiki structure, daemon lifecycle, error handling, token budgets
- **Phase 3 — Features** (S11-S16): search, Q&A, lint, retract, archive, dry-run
- **Phase 4 — Polish** (S17-S21): utility commands, wiki language, dashboard, sidecar metadata, output formats

Cross-cutting concerns (testing FR-18, security NFR-12, atomic writes NFR-09) are baked into each relevant spec as acceptance criteria rather than standalone tasks.

## Build Sequence

**Phase 1 has S01 as root — S02-S05 are parallel after S01:**
```
Phase 0: S01 (Project Scaffolding + agora.errors module — root, 1-2 days)
Phase 1: S02, S04, S05 (parallel after S01)
          S03 Tiers 1-2 (converter classes parallel with S02; integration with S02 failure recording after S02 completes)
          S03 Tier 3 (Vision): deferred to Phase 2 (needs S06a LLMClient)
```

**Phase 2 is a sequential critical path:**
```
S06a (LLM Client & Chunking) — uses agora.errors from S01
  └─→ S06 (ReAct Agent)
      └─→ S07 (Wiki Structure)
          └─→ S08 (Daemon Lifecycle)
              └─→ S09 (Error Handling — retry logic; types already in agora.errors)
S10 (Token Budgets) — core logic builds after S01/S02; integrates into S08 pipeline
```

Once S07 (wiki writer) is complete, S11+ (features) can begin. **Phase 2 is strictly sequential**, estimated at ~9–10 person-weeks. S06 (agent) is the highest-risk spec.

**Integration test milestone**: After S07, before Phase 3 — run the full pipeline (S03 → S06a → S06 → S07 → S02) end-to-end with mock LLM to validate interfaces.

## Architecture Decisions

Architecture Decision Records live in `docs/architecture/decisions/`. Each ADR documents a significant technical decision with context, rationale, and consequences. See `docs/architecture/decisions/CLAUDE.md` for the full index.

Key decisions: LLM client split from agent (ADR-001), SQLite WAL mode (ADR-002), synchronous daemon with watchdog thread (ADR-003), pipeline orchestration in daemon (ADR-004), deterministic backlinks (ADR-005), filelock library (ADR-006), atomic writes (ADR-007), no cross-file atomicity (ADR-008), model fallback strategy (ADR-009), provenance dual-authority (ADR-016), shared pipeline factory (ADR-019), done-to-pending transition (ADR-020).

**When making architectural decisions, record them as a new ADR** in `docs/architecture/decisions/` following the existing format and update the `CLAUDE.md` index there.

## Architecture

```
raw/ --> [ReAct Agent] --> wiki/ (.md)
```

- **Ingest**: `watchdog` monitors `raw/` for new files, normalizes to markdown, agent processes into wiki articles
- **Knowledge store**: Obsidian-compatible markdown wiki with `[[wikilinks]]`, YAML frontmatter, bidirectional backlinks
- **State**: SQLite database at `.agora/state.db` tracks file processing state, metrics, and budgets
- **Q&A**: agent answers queries by traversing wiki content; answers accrete back into the wiki

## Tech Stack

- **Language**: Python >=3.14
- **Build**: `hatchling` backend, `pyproject.toml` (see S01 for full dependency list)
- **CLI**: `click` (ADR-010)
- **LLM routing**: `litellm` (supports LM Studio, Ollama, Anthropic, OpenAI, OpenRouter)
- **File watching**: `watchdog`
- **File locking**: `filelock` (ADR-006)
- **Format conversion**: `pypdf`, `beautifulsoup4`, `python-docx`, `csv` (stdlib), `nbformat`
- **Agent**: Custom ReAct implementation (no framework)
- **Config**: Typed dataclasses (ADR-011)
- **Install**: `pip install agora-kb` / `pipx install agora-kb`

## Key Design Decisions

- **No embeddings** — plain markdown is the entire knowledge representation
- **Incremental processing** — only new/changed files reprocessed; SHA-256 for change detection
- **Atomic writes** — `os.fsync()` + `os.replace()` via shared `atomic_write()` in `agora.util` (built Phase 0, ADR-007)
- **Idempotent rewrites** — LLM rewrites full articles each time; crash recovery via reprocessing (ADR-008)
- **Layered config** — CLI flags > project `.agora/settings.json` > user `~/.agora/settings.json` > compiled defaults
- **Context-aware chunking** — chunk size computed dynamically from model context window
- **Forward-only schema** — no retroactive SQLite migrations; `_meta` table tracks schema version
- **pathlib everywhere** — all file manipulation uses `pathlib.Path`, not `os.path`
- **Model fallback** — fallback list + task-specific overrides for cost optimization (ADR-009)

## Docs Structure

- `docs/requirements.md` — full requirements document with FRs, NFRs, and design details
- `docs/specs/` — 22 implementation specs organized in 4 phases (see `docs/specs/CLAUDE.md`)
- `docs/specs/validation-checklist.yaml` — single source of truth for all spec findings (status, severity, resolution)
- `docs/validation-report.md` — latest validation run summary
- `docs/architecture/decisions/` — 20 ADRs (see `docs/architecture/decisions/CLAUDE.md`)
- `scripts/validate_specs.py` — deterministic cross-reference checks (10 checks, run from project root)

## Spec Validation

Run `@validate-specs` to validate specs, fix all findings, and update the checklist. It runs the deterministic script, fixes mechanical issues, reviews judgment items, and updates `docs/specs/validation-checklist.yaml` automatically.

Run `python scripts/validate_specs.py` standalone if you only want to check without fixing.

## Pre-Commit Checks

Before finishing any implementation work, always run these checks and fix all errors:

```bash
uv run ruff check agora/ tests/       # lint (must pass with zero errors)
uv run pyright agora/ tests/           # type check (must pass with zero errors)
uv run pytest                          # tests (must all pass)
```

## CLI Entry Points

The main CLI is `agora` with subcommands: `init`, `start`, `stop`, `status`, `process`, `search`, `lint`, `archive`, `retract`, `ask`, `config`, `stats`, `dry-run`, `logs`, `budget reset`. Exit codes: 0 (success), 1 (general error), 2 (usage), 3 (config), 4 (daemon), 5 (processing).
