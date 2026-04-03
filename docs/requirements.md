# Agora — LLM Knowledge Base System

## Inspiration

Based on [Andrej Karpathy's approach](https://x.com/karpathy/status/2039805659525644595) to LLM-powered personal knowledge bases. Core insight: **the LLM writes everything — you steer, and every answer accretes.**

## Vision

Drop raw material (articles, papers, repos, datasets, images) into `raw/`. A ReAct agent ingests, structures, and cross-references it into interlinked markdown wiki articles. The wiki becomes a self-maintaining, accretive knowledge base.

> **Not a RAG system.** No vector store, no embeddings, no retrieval pipeline. The `.md` files *are* the context — the agent reads indexes, summaries, and articles directly.

## Architecture

```
Sources --> raw/ --[ingest]--> [ReAct Agent] --[compile]--> wiki/ (.md)
                                    |                         |
                                 cross-ref               ~N articles
                                  Q&A                    backlinks
                                  lint                   concepts
                                 index                   categories
                                    |                         |
                                 Outputs <----[persist]------ |
                              (md, slides, charts)
```

## Core Components

### 1. Ingest Pipeline

- **Trigger**: `watchdog` monitors `raw/` for new files
- **Deduplication**: SHA-256 content hash against SQLite; duplicates skipped
- **Normalization**: convert to markdown before LLM processing
- **Sidecar metadata**: optional `.meta.yaml` per raw file (see [Sidecar Metadata](#sidecar-metadata))
- **Web clipping**: Obsidian Web Clipper or equivalent

#### Supported Input Formats

| Tier | Formats | Strategy |
|------|---------|----------|
| **1 — Native** | `.md`, `.txt`, `.html` | Direct read / HTML tag stripping |
| **2 — Conversion** | `.pdf`, `.docx`, `.csv`, `.json`, `.ipynb` | Python libraries (`pypdf`, `python-docx`, `pandas`, `nbconvert`) |
| **3 — Vision** | `.png`, `.jpg`, `.svg` | Vision LLM describes content, extracts concepts, maps to existing articles |
| **4 — Future** | `.epub`, git repos, audio | Repos: extract README/docs. Audio: transcription |

### 2. ReAct Agent

Central orchestrator implementing the Reason+Act loop:

1. **Observe** — detect new/changed files in `raw/`
2. **Think** — classify content, extract concepts, identify relationships
3. **Act** — create/update articles, indexes, and backlinks
4. **Reflect** — verify output consistency

**O(1) context per operation** — context scales with task complexity, not wiki size:

1. **Startup**: load `_index.md` + `_categories.md` (navigational context only)
2. **Per file**: raw file → index lookup → read only related articles
3. **Q&A**: index → follow links → read target articles

### 3. Knowledge Store (Wiki)

Agent-owned `.md` directory:

```
wiki/
  _index.md            # master index
  _categories.md       # category tree
  concepts/
    concept-a.md
  sources/
    summary-of-paper-x.md
```

- **Articles**: one per concept/topic, YAML frontmatter ([schema](#article-schema))
- **Indexes**: auto-generated listings with summaries
- **Backlinks**: bidirectional `[[wikilinks]]`
- **Categories**: hierarchical taxonomy

### 4. Q&A System

- Agent answers queries by traversing wiki content
- Output formats: markdown, Marp slides, matplotlib charts
- Answers persist back into the wiki (accretion)

### 5. Linting / Health Checks

Periodic LLM sweeps:
- Detect cross-article inconsistencies and impute missing data
- Discover new cross-references and validate link integrity
- Suggest follow-up questions

### 6. Dashboard (CLI/TUI via `rich`/`textual`)

- **Status**: daemon health, queue depth, last processed file
- **Stats**: article/word counts, recent additions, orphans
- **Log**: real-time agent actions with rationale
- **Controls**: recompile, lint, Q&A, search, config

## Requirements

### Functional

| ID | Requirement | Priority |
|----|------------|----------|
| FR-01 | Filesystem watcher on `raw/` triggers ingest | Must |
| FR-02 | Agent produces structured wiki `.md` from raw content | Must |
| FR-03 | Bidirectional `[[wikilinks]]` between related articles | Must |
| FR-04 | Auto-maintained master index with summaries | Must |
| FR-05 | Hierarchical concept categorization | Must |
| FR-06 | ReAct loop: reason before acting | Must |
| FR-07 | Q&A interface against wiki content | Should |
| FR-08 | Q&A outputs persisted into wiki | Should |
| FR-09 | Periodic lint passes for consistency | Should |
| FR-10 | CLI search over wiki content | Could |
| FR-11 | Output formats: Marp slides, matplotlib charts | Could |
| FR-13 | CLI/TUI dashboard: status, stats, processing logs | Should |
| FR-14 | Dashboard manual triggers: recompile, lint, Q&A | Should |
| FR-15 | Dynamic chunk sizing relative to model context window | Must |
| FR-16 | Token budget and cost guardrails (per-file, daily, session) | Must |
| FR-17 | Layered config: `~/.agora/settings.json` + project-level | Must |
| FR-18 | `agora init` scaffolds directory structure and default config | Must |
| FR-19 | `agora dry-run <file>` previews actions without writing | Should |
| FR-20 | Article quality tiers: stub → draft → complete | Should |
| FR-21 | Optional sidecar `.meta.yaml` for raw file metadata | Could |
| FR-22 | Configurable wiki language — agent translates source material | Should |
| FR-23 | `agora stats` command | Could |
| FR-24 | SHA-256 deduplication — skip already-processed files | Must |
| FR-25 | `agora retract <file>` traces provenance, flags/rewrites affected articles | Should |
| FR-26 | Daemon catch-up: scan `raw/` for unprocessed files before entering watch mode | Must |
| FR-27 | File-based lock for CLI/daemon write coordination | Must |
| FR-28 | Unit, integration (mock LLM), and golden-file tests | Must |
| FR-29 | Structured metrics in SQLite: processing time, tokens, success/failure | Should |

### Non-Functional

| ID | Requirement | Priority |
|----|------------|----------|
| NFR-01 | Wiki is fully inspectable — plain markdown files | Must |
| NFR-02 | No vector DB or embeddings — `.md` files are the context | Must |
| NFR-03 | O(1) context per operation relative to wiki size | Must |
| NFR-04 | LLM is sole author — human rarely touches wiki directly | Must |
| NFR-05 | Compatible with Obsidian as viewer | Should |
| NFR-06 | Agent can use web search to fill knowledge gaps | Should |
| NFR-07 | Per-operation cost tracking (tokens + estimated USD) | Should |
| NFR-08 | Offline resilience: queue during outage, health-check retry, resume on reconnect | Should |
| NFR-09 | Single-user only (multi-user out of scope for v1) | Must |
| NFR-10 | Processing state tracked in SQLite | Must |
| NFR-11 | Atomic writes (temp file + rename) for file-sync compatibility | Should |
| NFR-12 | Agent context scales with task complexity, not wiki size | Must |
| NFR-13 | No article version history — old versions replaced on rewrite | Info |
| NFR-14 | Context window fallback: `litellm` → config override → 8K default | Must |
| NFR-15 | Schema forward-only — no retroactive migration | Must |

## Tech Stack

| Component | Choice |
|-----------|--------|
| Language | Python |
| LLM routing | `litellm` (LM Studio, Ollama, Anthropic, OpenAI, OpenRouter) |
| File watching | `watchdog` |
| Format conversion | `pypdf`, `beautifulsoup4`, `python-docx`, `pandas`, `nbconvert` |
| Viewer | Obsidian (or any markdown viewer) |
| Agent framework | Custom ReAct implementation |
| Install | `pip install` / `pipx install` |

## Design Decisions

### Context-Aware Chunking

Chunk size computed dynamically from the model's context window:

- `available_tokens = context_window - system_prompt - index_overhead - output_reserve`
- `chunk_size = available_tokens × 0.6` (40% reserved for reasoning + cross-references)

**Context window resolution**: `litellm` → `llm.context_window_override` → 8,192-token fallback.

| Strategy | Use case |
|----------|----------|
| **Context-aware chunking** | Default — adapts to model context window |
| **Map-reduce** | Large docs — process chunks independently, aggregate |
| **Hierarchical summarization** | Structured docs (papers, textbooks) — recursive |

### Incremental Processing

Incremental by default — only new/changed files and affected articles reprocessed. Full recompile via `agora process --all` (e.g., after model change). Processing order: sequential FIFO by `mtime`. Future: parallel processing with file-level locking.

### Conflict Resolution

- **Canonical authority**: most authoritative source is primary; conflicts attributed, not discarded
- **Provenance**: every claim traces to its source via frontmatter `sources`
- **Conflict markers**: contradictions flagged explicitly — never silently resolved
- **Deduplication**: overlapping sources merged into single articles with attribution

### Wiki Format — Obsidian-Compatible

- `[[wikilinks]]` (not standard markdown links)
- YAML frontmatter for structured metadata
- `#tag` format declared in frontmatter
- Full Obsidian vault compatibility

### Article Schema

```yaml
---
title: "Article Title"
status: stub | draft | complete
tags: [tag1, tag2]
sources:
  - file: "raw/paper-x.pdf"
    date_ingested: 2026-04-03
categories: [parent/child]
related: ["[[Other Article]]"]
date_created: 2026-04-03
date_modified: 2026-04-03
confidence: high | medium | low
---
```

| Field | Required | Description |
|-------|----------|-------------|
| `title` | Yes | Human-readable title |
| `status` | Yes | `stub` / `draft` / `complete` — upgraded incrementally |
| `tags` | Yes | Categorization tags |
| `sources` | Yes | Raw source files that contributed |
| `categories` | Yes | Hierarchical category path(s) |
| `related` | No | Wikilinks to related articles |
| `date_created` | Yes | ISO 8601 date |
| `date_modified` | Yes | ISO 8601 date |
| `confidence` | No | Defaults to `medium` |

### Index Structure

`wiki/_index.md`:

```markdown
---
title: "Master Index"
date_modified: 2026-04-03
total_articles: 347
---

## Categories
- [[_categories]] — full category tree

## Recent Additions
- [[article-z]] — Brief summary (2026-04-03)
- ... (last 20)

## By Category
### Machine Learning
- [[transformers]] — Architecture overview
- ... (see [[_cat_machine-learning]] for all 45 articles)
```

Categories exceeding ~30 articles spill into sub-indexes (`wiki/_cat_<category>.md`) to bound index size.

### Backlink Maintenance

1. **On write**: scan new article for concept matches → insert `[[wikilinks]]`, update `related` frontmatter in both directions
2. **Periodic sweep** (lint): full scan for missing cross-references (catches links to articles created *after* the referrer)

### Error Handling & Recovery

- **Retry**: exponential backoff for transient LLM failures (configurable max retries + base delay)
- **Atomic writes**: temp file + `os.rename()` — no partial corruption, file-sync safe
- **Dead-letter queue**: files failing max retries → `raw/_failed/` with error log
- **State machine**: per-file in SQLite (`pending` → `processing` → `done` | `failed`) with timestamps, token counts, error messages

### Offline Resilience

When the LLM provider is unreachable:
1. New files queued as `pending` in SQLite
2. Health-check poll every 60s (configurable)
3. Resume processing on successful probe
4. Daemon stays alive — logs warning on failure, notice on recovery

### Token Budget & Cost Guardrails

| Guard | Behavior |
|-------|----------|
| **Per-file** | Max tokens (input + output) per raw file |
| **Daily** | Max USD/tokens per 24h rolling window |
| **Session** | Max spend per daemon run (start → stop) |
| **Alerts** | Warning at 80% of any limit (configurable threshold) |

On exhaustion: daemon **pauses** (does not exit), pending files remain queued, log identifies the exhausted limit. Resumes on budget reset or manual override.

### Source Retraction

`agora retract <file>`:
1. Look up content hash and provenance in SQLite
2. Find wiki articles referencing the file in `sources` frontmatter
3. **Single-source articles**: demote to `stub`, add `[retracted source]` notice
4. **Multi-source articles**: rewrite excluding retracted source
5. Update `_index.md` and backlinks
6. Move raw file to `raw/_retracted/`

### Startup Catch-up

Before entering watch mode, the daemon reconciles state:
1. Scan `raw/` (excluding `_failed/`, `_retracted/`)
2. Diff against SQLite for `pending` or unseen files
3. SHA-256 hash comparison to detect offline modifications
4. Queue unprocessed/modified files FIFO by `mtime`
5. Drain catch-up queue, then enter watch mode

### CLI/Daemon Write Coordination

Write commands (`process`, `lint`, `retract`, `archive`) coordinate via advisory file lock (`<wiki_path>/.agora.lock`):
- Daemon holds lock during writes; CLI blocks until release (configurable timeout)
- CLI acquires lock directly if no daemon is running
- Stale lock detection via PID stored in lock file

Read-only commands (`status`, `stats`, `search`, `config`, `dry-run`, `logs`) bypass the lock.

### Sidecar Metadata

Optional `raw/<filename>.meta.yaml`:

```yaml
source_url: "https://arxiv.org/abs/2401.12345"
source_type: "arxiv_paper"
priority: high | normal | low
relates_to: ["machine learning", "transformers"]
notes: "Focus on section 3"
```

All fields optional. If absent, agent infers from content.

### Security

- **Input sanitization**: allowlisted file types; reject executables
- **Prompt injection defense**: raw content in user message with delimiters, never in system prompt
- **API keys**: environment variables or `.env`; never committed to wiki
- **Least privilege**: daemon runs with minimal file permissions

### Observability

Structured metrics in SQLite, surfaced via `agora stats` and the dashboard:

| Metric | Description |
|--------|-------------|
| `processing_time_ms` | Wall-clock time per raw file |
| `tokens_input` / `tokens_output` | Per-operation token counts |
| `estimated_cost_usd` | Per-operation cost estimate |
| `success_count` / `failure_count` | Rolling counts by time window |
| `articles_created` / `articles_updated` | Per-operation and cumulative |
| `avg_article_word_count` | Updated on each write |

### Testing Strategy

| Layer | Scope | Method |
|-------|-------|--------|
| **Unit** | Config, hashing, chunking, SQLite state, format conversion, locking | `pytest` — deterministic, no LLM |
| **Integration** | Full pipeline: raw → wiki article, backlinks, index updates, retraction | Mock LLM with canned responses |
| **Golden-file** | Format conversion (Tier 1-3): known inputs → expected markdown | Snapshot comparison |

LLM output is non-deterministic — lint (FR-09) serves as the runtime quality gate.

### Deployment

- **Install**: `pip install agora-kb` or `pipx install agora-kb`
- **Daemon**: long-running process; no container required. Ctrl+C / `agora stop` for graceful shutdown (finishes current file)
- **Logging**: file-based with rotation

### Versioning & Backup

- No built-in version history — articles replaced on rewrite
- Provenance tracked via frontmatter (`sources`, `date_modified`)
- Plain directory — compatible with Obsidian Sync, Google Drive, git, etc.
- Atomic writes prevent file-sync conflicts

## Configuration

Layered precedence: CLI flags > `.agora/settings.json` (project) > `~/.agora/settings.json` (user defaults).

```json
{
  "llm": {
    "provider": "anthropic",
    "model": "claude-sonnet-4-20250514",
    "api_key_env": "ANTHROPIC_API_KEY",
    "context_window_override": null
  },
  "wiki": {
    "path": "./wiki",
    "language": "en"
  },
  "raw": {
    "path": "./raw",
    "watch": true
  },
  "budgets": {
    "per_file_max_tokens": 100000,
    "daily_max_usd": 5.00,
    "session_max_usd": 20.00,
    "alert_threshold_pct": 80
  },
  "chunking": {
    "context_reserve_pct": 40
  },
  "processing": {
    "max_retries": 3,
    "retry_backoff_base_seconds": 2,
    "health_check_interval_seconds": 60
  },
  "logging": {
    "level": "info",
    "file": "~/.agora/agora.log",
    "max_size_mb": 50,
    "rotation_count": 3
  }
}
```

## CLI Commands

```
agora init                    # Scaffold directory structure + default config
agora start                   # Start daemon (watches raw/)
agora stop                    # Graceful shutdown (finishes current file)
agora status                  # Daemon health, queue size, last processed file
agora process <file>          # Process specific file (bypasses queue)
agora process --all           # Full recompile — reprocess all raw files
agora search <query>          # Search wiki content
agora lint                    # Run consistency checks
agora archive                 # Move stale/orphaned articles to wiki/_archive/
agora retract <file>          # Trace provenance, flag/rewrite affected articles
agora ask "<question>"        # Query the wiki
agora config                  # Show effective configuration
agora config set <key> <val>  # Update config value
agora stats                   # Wiki statistics
agora dry-run <file>          # Preview agent actions without writing
agora logs                    # Tail daemon log
```

## References

- [Karpathy's tweet on LLM Knowledge Bases](https://x.com/karpathy/status/2039805659525644595)
- [Architecture diagram by @himanshustwts](https://x.com/himanshustwts/status/2039811786602607052)
- [Breakdown by @DataChaz](https://x.com/DataChaz/status/2039963758790156555)
