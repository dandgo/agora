# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this directory.

## Project Overview

Agora is a personal LLM-powered knowledge base system inspired by Andrej Karpathy's approach. Raw material (articles, papers, repos, images) goes into `raw/`, a ReAct agent ingests and structures it into interlinked markdown wiki articles in `wiki/`.

**This is not a RAG system.** No vector store, no embeddings, no retrieval pipeline. The `.md` files are the context — the agent reads indexes, summaries, and articles directly. Context scales with task complexity, not wiki size (O(1) per operation).

## Current State

Pre-implementation. The full specification lives in `docs/requirements.md`. No application code exists yet.

## Architecture

```
raw/ --> [ReAct Agent] --> wiki/ (.md)
```

- **Ingest**: `watchdog` monitors `raw/` for new files, normalizes to markdown, agent processes into wiki articles
- **Knowledge store**: Obsidian-compatible markdown wiki with `[[wikilinks]]`, YAML frontmatter, bidirectional backlinks
- **State**: SQLite database at `.agora/state.db` tracks file processing state, metrics, and budgets
- **Q&A**: agent answers queries by traversing wiki content; answers accrete back into the wiki

## Tech Stack

- **Language**: Python
- **LLM routing**: `litellm` (supports LM Studio, Ollama, Anthropic, OpenAI, OpenRouter)
- **File watching**: `watchdog`
- **Format conversion**: `pypdf`, `beautifulsoup4`, `python-docx`, `pandas`, `nbconvert`
- **Agent**: Custom ReAct implementation (no framework)
- **Install**: `pip install agora-kb` / `pipx install agora-kb`

## Key Design Decisions

- **No embeddings** — plain markdown is the entire knowledge representation
- **Incremental processing** — only new/changed files reprocessed; SHA-256 for change detection
- **Atomic writes** — temp file + `os.rename()` for file-sync safety
- **Idempotent rewrites** — LLM rewrites full articles each time, no incremental merge
- **Layered config** — CLI flags > project `.agora/settings.json` > user `~/.agora/settings.json`
- **Context-aware chunking** — chunk size computed dynamically from model context window
- **Forward-only schema** — no retroactive SQLite migrations

## CLI Entry Points

The main CLI is `agora` with subcommands: `init`, `start`, `stop`, `status`, `process`, `search`, `lint`, `archive`, `retract`, `ask`, `config`, `stats`, `dry-run`, `logs`.
