# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this directory.

## Project Overview

Agora is a personal LLM-powered knowledge base system inspired by Andrej Karpathy's approach. Raw material (articles, papers, repos, images) goes into `raw/`, a ReAct agent ingests and structures it into interlinked markdown wiki articles in `wiki/`.

**This is not a RAG system.** No vector store, no embeddings, no retrieval pipeline. The `.md` files are the context — the agent reads indexes, summaries, and articles directly. Context is bounded per operation regardless of wiki size (see ADR-012).

## Current State

Pre-implementation. The full specification lives in `docs/requirements.md`. No application code exists yet.

## Specs

Implementation specs live in `docs/specs/`. Each file covers a discrete implementation unit derived from the requirements, organized in 4 phases:

- **Phase 1 — Foundation** (S01-S05): config, SQLite state, format conversion, file locking, logging
- **Phase 2 — Core Pipeline** (S06a, S06-S10): LLM client/chunking, ReAct agent, wiki structure, daemon lifecycle, error handling, token budgets
- **Phase 3 — Features** (S11-S16): search, Q&A, lint, retract, archive, dry-run
- **Phase 4 — Polish** (S17-S21): utility commands, wiki language, dashboard, sidecar metadata, output formats

Cross-cutting concerns (testing FR-18, security NFR-12, atomic writes NFR-09) are baked into each relevant spec as acceptance criteria rather than standalone tasks.

## Build Sequence

**Phase 1 is fully parallelizable** (all 5 specs are independent).

**Phase 2 is a sequential critical path:**
```
S06a (LLM Client & Chunking)
  └─→ S06 (ReAct Agent)
      └─→ S07 (Wiki Structure)
          └─→ S08 (Daemon Lifecycle)
              └─→ S09 (Error Handling)
                  └─→ S10 (Token Budgets) ← can run parallel after S08
```

Once S07 (wiki writer) is complete, S11+ (features) can begin. **Phase 2 is strictly sequential**, taking ~7–8 person-weeks. Plan accordingly.

## Architecture Decisions

Architecture Decision Records live in `docs/architecture/decisions/`. Each ADR documents a significant technical decision with context, rationale, and consequences. See `docs/architecture/decisions/CLAUDE.md` for the full index.

Key decisions: LLM client split from agent (ADR-001), SQLite WAL mode (ADR-002), synchronous daemon with watchdog thread (ADR-003), pipeline orchestration in daemon (ADR-004), deterministic backlinks (ADR-005), filelock library (ADR-006), atomic writes (ADR-007), no cross-file atomicity (ADR-008), model fallback strategy (ADR-009).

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

- **Language**: Python >=3.11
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
- **Atomic writes** — `os.fsync()` + `os.replace()` via shared `atomic_write()` utility (ADR-007)
- **Idempotent rewrites** — LLM rewrites full articles each time; crash recovery via reprocessing (ADR-008)
- **Layered config** — CLI flags > project `.agora/settings.json` > user `~/.agora/settings.json` > compiled defaults
- **Context-aware chunking** — chunk size computed dynamically from model context window
- **Forward-only schema** — no retroactive SQLite migrations; `_meta` table tracks schema version
- **pathlib everywhere** — all file manipulation uses `pathlib.Path`, not `os.path`
- **Model fallback** — fallback list + task-specific overrides for cost optimization (ADR-009)

## Docs Structure

- `docs/requirements.md` — full requirements document with FRs, NFRs, and design details
- `docs/specs/` — 22 implementation specs organized in 4 phases (see `docs/specs/CLAUDE.md`)
- `docs/architecture/decisions/` — 15 ADRs (see `docs/architecture/decisions/CLAUDE.md`)

## CLI Entry Points

The main CLI is `agora` with subcommands: `init`, `start`, `stop`, `status`, `process`, `search`, `lint`, `archive`, `retract`, `ask`, `config`, `stats`, `dry-run`, `logs`. Exit codes: 0 (success), 1 (general error), 2 (usage), 3 (config), 4 (daemon), 5 (processing).
