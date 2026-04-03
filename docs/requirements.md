# Agora — LLM Knowledge Base System

## Inspiration

Based on [Andrej Karpathy's approach](https://x.com/karpathy/status/2039805659525644595) to using LLMs to build personal knowledge bases. Core insight: **the LLM writes everything — you steer, and every answer accretes.**

## Vision

Raw research material (articles, papers, repos, datasets, images) is dropped into `raw/`. An LLM agent autonomously ingests, structures, and cross-references it into interlinked markdown wiki articles. Over time the wiki becomes a self-maintaining knowledge base.

> **This is NOT a RAG system.** No vector database, no embeddings, no retrieval pipeline. The `.md` wiki files *are* the context. The agent reads markdown directly — indexes, summaries, and articles — to locate and synthesize information. Plain files, plain text, no implicit retrieval layer.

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

**Trigger**: filesystem watcher (`watchdog`) monitors `raw/` for new files.

**Deduplication**: SHA-256 content hash checked against SQLite state DB; identical files are skipped.

**Normalization**: sources converted to markdown before LLM processing.

**Sidecar metadata**: optional `.meta.yaml` files provide hints (source URL, priority, notes).

**Web clipping**: Obsidian Web Clipper or equivalent.

#### Supported Input Formats

| Tier | Formats | Strategy |
|------|---------|----------|
| **1 — Native** | `.md`, `.txt`, `.html` | Direct read / HTML tag stripping |
| **2 — Conversion** | `.pdf`, `.docx`, `.csv`, `.json`, `.ipynb` | Python libraries (`pypdf`, `python-docx`, `pandas`, `nbconvert`) |
| **3 — Vision** | `.png`, `.jpg`, `.svg` | Vision LLM describes content, extracts concepts, maps to existing articles |
| **4 — Future** | `.epub`, git repos, audio | Repos: extract README/docs. Audio: transcription |

### 2. ReAct Agent

Central orchestrator implementing Reason+Act:

1. **Observe** — detect new/changed files in `raw/`
2. **Think** — classify content, identify relationships, extract concepts
3. **Act** — create/update wiki pages, update indexes, insert backlinks
4. **Reflect** — verify output consistency

**Trigger flow**:
```
New file in raw/ → agent reads & classifies →
queries index for related articles → creates/updates wiki pages →
updates index and backlinks → consistency check
```

**Capabilities**: concept/entity extraction, structured article generation, bidirectional backlinking, index maintenance, Q&A with wiki persistence.

### 3. Knowledge Store (Wiki)

A directory of `.md` files owned and maintained solely by the agent:

```
wiki/
  _index.md            # master index
  _categories.md       # category tree
  concepts/
    concept-a.md
  sources/
    summary-of-paper-x.md
```

- **Articles**: one per concept/topic
- **Index files**: auto-generated listings with summaries
- **Backlinks**: bidirectional `[[wikilinks]]`
- **Categories**: hierarchical concept organization

### 4. Q&A System

- Accepts queries against the wiki
- Agent researches answers using wiki content
- Outputs: markdown, Marp slides, or matplotlib charts
- Answers persisted back into the wiki (knowledge accretion)

### 5. Linting / Health Checks

Periodic LLM passes to:
- Detect cross-article inconsistencies
- Impute missing data (with web search if available)
- Discover new cross-article connections
- Validate link integrity and sweep for missing backlinks
- Suggest follow-up questions

### 6. Dashboard (CLI/TUI via `rich`/`textual`)

- **Status**: daemon health, last processing time, pending queue
- **Wiki stats**: article count, word count, recent additions, orphans
- **Processing log**: real-time agent actions with rationale
- **Manual triggers**: recompile, lint, Q&A
- **Search**: query wiki from the panel
- **Configuration**: LLM provider/model, chunking params, watched folders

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

### Agent Context Strategy

The agent does **not** load the entire wiki into context. Per-operation context is O(1) relative to wiki size:

1. **Startup**: read `_index.md` + `_categories.md` (in-memory index)
2. **Per file**: read raw file → consult index for related articles → read only those articles
3. **Q&A**: read index → follow relevant links → read target articles

A 10,000-article wiki costs the same per-operation as a 100-article wiki.

### Context-Aware Chunking

Chunk size is dynamic, computed as a proportion of the model's context window:

- Available context = model window − system prompt − index overhead − output reserve
- Chunk size = available context × 0.6 (40% reserved for reasoning + cross-references)

**Context window discovery**: `litellm` → `llm.context_window_override` config → 8,192-token fallback.

| Strategy | Use case |
|----------|----------|
| **Context-aware chunking** | Default — adapts to model context window |
| **Map-reduce** | Very large docs — process chunks independently, aggregate |
| **Hierarchical summarization** | Deeply structured docs (papers, textbooks) — recursive |

### Incremental Processing

Incremental by default — only new/changed files and affected pages. Full recompile via `agora process --all` for post-model-change consistency.

### Conflict Resolution

- **Canonical authority**: most authoritative source is primary; conflicts presented with attribution, not discarded
- **Provenance tracking**: every claim maps to its source via "Sources" section
- **Conflict markers**: contradictions flagged explicitly — never silently resolved
- **Duplicate merging**: overlapping sources merged into single concept articles with source attribution

### Wiki Format — Obsidian-Native

- **Links**: `[[wikilinks]]` (not standard markdown links)
- **Frontmatter**: YAML properties block
- **Tags**: `#tag` format, declared in frontmatter
- **Structure**: Obsidian vault-compatible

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
| `date_created` | Yes | ISO date |
| `date_modified` | Yes | ISO date |
| `confidence` | No | Defaults to `medium` |

### Index Structure

Master index (`wiki/_index.md`):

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

When a category exceeds ~30 articles, a sub-index (`wiki/_cat_<category>.md`) is created to keep the master index within context window limits.

### Backlink Maintenance

Two-phase approach:
1. **On write**: scan new article for concepts matching existing titles → insert `[[wikilinks]]` and update `related` frontmatter in referenced articles
2. **Periodic sweep** (lint): full-wiki scan for missing cross-references, catching links to articles created *after* the referrer

### Error Handling & Recovery

- **Retry**: exponential backoff for transient LLM failures
- **Atomic writes**: temp file + rename — no partial wiki corruption
- **Dead letter queue**: files failing 3+ attempts → `raw/_failed/` with error log
- **Processing state**: per-file in SQLite (`pending` | `processing` | `done` | `failed`) with timestamps, tokens, errors

### Offline Resilience

When the LLM provider is unreachable:
1. New files queued as `pending` in SQLite
2. Health-check retry loop pings provider every 60s (configurable)
3. Resumes processing on successful ping
4. Daemon does **not** shut down — logs warning on failure, notice on recovery

### Token Budget & Cost Guardrails

| Guard | Behavior |
|-------|----------|
| **Per-file** | Max tokens (input + output) per raw file |
| **Daily** | Max USD/tokens per 24h |
| **Session** | Max spend per daemon run (start → stop) |
| **Alerts** | Warning at 80% of any limit (configurable) |

On exhaustion: daemon **pauses** (not exits), pending files stay queued, log explains which limit was hit. Resumes on budget reset or user override.

### Source Retraction

`agora retract <file>`:
1. Look up content hash and processing history in SQLite
2. Scan wiki articles whose `sources` frontmatter references the file
3. **Single-source articles**: mark as `stub` with `[retracted source]` notice
4. **Multi-source articles**: rewrite excluding retracted source
5. Update `_index.md` and backlinks
6. Move raw file to `raw/_retracted/`

### Startup Catch-up

Before entering watch mode:
1. Scan `raw/` (excluding `_failed/`, `_retracted/`)
2. Compare against SQLite state for `pending` or unseen files
3. Compute SHA-256 hashes to detect modifications while daemon was down
4. Queue unprocessed/modified files FIFO by mtime
5. Process catch-up queue, then transition to live watching

### CLI/Daemon Locking

Write commands (`process`, `lint`, `retract`, `archive`) coordinate via file lock:
- Daemon holds `<wiki_path>/.agora.lock` during processing
- CLI commands wait for lock release (configurable timeout)
- CLI acquires lock directly if no daemon running
- Stale lock detection via PID in lock file

Read-only commands (`status`, `stats`, `search`, `config`, `dry-run`, `logs`) never acquire the lock.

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

- **Input sanitization**: validate file types, reject executables
- **Prompt injection defense**: raw content in user message with clear delimiters, never in system prompt
- **API key management**: environment variables or `.env`, never in wiki
- **File permissions**: daemon runs with minimal privileges

### Deployment

- **Install**: `pip install agora-kb` or `pipx install agora-kb`
- **CLI**: `agora start` (daemon), `agora stop`, Ctrl+C for graceful shutdown
- **Daemon**: long-running Python process; no Docker or OS service managers required
- **Graceful shutdown**: finishes current file, then exits
- **Logging**: file-based with rotation

### Versioning & Backup

- No built-in version history — agent replaces articles on rewrite
- Provenance tracked via frontmatter (`sources`, `date_modified`)
- No built-in sync — wiki is a plain folder compatible with Obsidian Sync, Google Drive, git, etc.
- Atomic writes prevent sync conflicts from partial writes

### Processing Order

Sequential FIFO by file mtime. Future: parallel processing with file-level locking.

### Observability

Structured metrics in SQLite:

| Metric | Description |
|--------|-------------|
| `processing_time_ms` | Wall-clock time per raw file |
| `tokens_input` / `tokens_output` | Per-operation token counts |
| `estimated_cost_usd` | Per-operation cost estimate |
| `success_count` / `failure_count` | Rolling counts by time range |
| `articles_created` / `articles_updated` | Per-operation and cumulative |
| `avg_article_word_count` | Updated on each write |

Surfaced via `agora stats` and the dashboard.

### Testing Strategy

| Layer | Scope | Method |
|-------|-------|--------|
| **Unit** | Config, hashing, chunking, SQLite state, format conversion, locking | `pytest` — deterministic, no LLM |
| **Integration** | Full pipeline: raw → wiki article, backlinks, index updates, retraction | Mock LLM with canned responses |
| **Golden-file** | Format conversion (Tier 1–3): known inputs → expected markdown | Snapshot comparison |

LLM output quality is non-deterministic — the lint system (FR-09) serves as the quality check.

## Configuration

Layered: `~/.agora/settings.json` (user defaults) → `.agora/settings.json` (project overrides) → CLI flags.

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
