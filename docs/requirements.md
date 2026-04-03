# Agora — LLM Knowledge Base System

## Inspiration

Based on [Andrej Karpathy's approach](https://x.com/karpathy/status/2039805659525644595) to using LLMs to build personal knowledge bases. Core insight: **the LLM writes everything — you steer, and every answer accretes.**

## Vision

Raw research material (articles, papers, repos, datasets, images) is dropped into `raw/`. An LLM agent autonomously ingests it, structures it into interlinked markdown wiki articles, and cross-references it with existing knowledge. Over time the wiki becomes a self-maintaining knowledge base.

> **This is NOT a RAG system.** No vector database, no embeddings, no retrieval pipeline. The `.md` wiki files *are* the context. The agent reads markdown directly — indexes, summaries, and articles — to answer questions and maintain the knowledge base. When the agent needs information, it reads the index, follows wikilinks, and reads relevant articles. Plain files, plain text, no implicit retrieval layer.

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

- **Filesystem watcher**: monitors `raw/` for new files via `watchdog`
- **Duplicate detection**: SHA-256 content hash checked against SQLite state DB; identical files are skipped
- **Format normalization**: converts sources to markdown before LLM processing
- **Sidecar metadata**: optional `.meta.yaml` files provide hints (source URL, priority, notes — see Decision 16)
- Web clipping support (Obsidian Web Clipper or equivalent)

#### Supported Input Formats

| Tier | Formats | Conversion Strategy |
|------|---------|-------------------|
| **Tier 1 — Native** | `.md`, `.txt`, `.html` | Direct read or HTML tag stripping |
| **Tier 2 — Conversion** | `.pdf`, `.docx`, `.csv`, `.json`, `.ipynb` | Python libraries (`pypdf`, `python-docx`, `pandas`, `nbconvert`) |
| **Tier 3 — Vision** | `.png`, `.jpg`, `.svg` | Vision-capable LLM describes content, extracts concepts, maps to existing articles; description stored alongside original reference |
| **Tier 4 — Future** | `.epub`, git repos, audio | Repos: extract README/docs. Audio: transcription required |

### 2. ReAct Agent (Reason + Act Loop)

Central orchestrator for all knowledge operations. Implements a ReAct pattern:

1. **Observe** — detect new/changed files in `raw/`
2. **Think** — classify content, identify relationships to existing articles, extract novel concepts
3. **Act** — create/update wiki pages, update indexes, insert backlinks
4. **Reflect** — verify output consistency with the wiki

**Trigger flow** (fires on new content):
```
New file in raw/ → agent triggers → reads & classifies content →
queries index for related articles → creates/updates wiki pages →
updates index and backlinks → runs consistency check
```

Agent capabilities:
- Reads and comprehends raw source documents
- Extracts key concepts and named entities
- Writes structured markdown wiki articles
- Creates and maintains bidirectional backlinks
- Auto-maintains index files and summaries
- Persists Q&A outputs back into the wiki

### 3. Knowledge Store (Wiki)

A directory of `.md` files owned and maintained by the agent:

- **Articles**: one per concept/topic
- **Index files**: auto-generated listings with summaries
- **Backlinks**: bidirectional `[[wikilinks]]` between related articles
- **Categories**: hierarchical concept organization
- **Summaries**: per-source-document overviews

```
wiki/
  _index.md            # master index
  _categories.md       # category tree
  concepts/
    concept-a.md
    concept-b.md
  sources/
    summary-of-paper-x.md
    summary-of-article-y.md
```

### 4. Q&A System

- Accepts complex queries against the wiki
- Agent researches answers using wiki content
- Outputs rendered as markdown, Marp slides, or matplotlib charts
- Answers are persisted back into the wiki, accreting knowledge

### 5. Linting / Health Checks

Periodic LLM passes over the wiki to:
- Detect inconsistencies across articles
- Impute missing data (with web search if available)
- Discover cross-article connections as new article candidates
- Suggest follow-up questions
- Validate link integrity
- Sweep for missing backlinks (phase 2 of backlink maintenance — see Decision 19)

### 6. Tooling

- CLI search over wiki content
- Output renderers (markdown, Marp slides, matplotlib charts)

### 7. Dashboard (CLI/TUI)

User-facing panel via `rich`/`textual`:

- **Status**: daemon health, last processing time, pending file queue
- **Wiki stats**: article count, word count, recent additions, orphaned pages
- **Processing log**: real-time feed of agent actions with rationale
- **Manual triggers**: force recompile, run lint, start Q&A session
- **Search**: query wiki from the panel
- **Configuration**: switch LLM provider/model, adjust chunking params, set watched folders

## Requirements

### Functional Requirements

| ID | Requirement | Priority |
|----|------------|----------|
| FR-01 | Filesystem watcher on `raw/` triggers ingest pipeline | Must |
| FR-02 | Agent produces structured wiki `.md` files from raw content | Must |
| FR-03 | Bidirectional backlinks between related articles | Must |
| FR-04 | Auto-maintained master index with summaries | Must |
| FR-05 | Hierarchical concept categorization | Must |
| FR-06 | ReAct loop: agent reasons before acting | Must |
| FR-07 | Q&A interface against wiki content | Should |
| FR-08 | Q&A outputs persisted back into wiki | Should |
| FR-09 | Periodic lint passes for consistency | Should |
| FR-10 | CLI search over wiki content | Could |
| FR-11 | Output formats: Marp slides, matplotlib charts | Could |
| FR-13 | CLI/TUI dashboard: status, stats, processing logs | Should |
| FR-14 | Dashboard manual triggers: recompile, lint, Q&A | Should |
| FR-15 | Dynamic chunk sizing relative to active model's context window | Must |
| FR-16 | Token budget and cost guardrails (per-file, daily, session limits) | Must |
| FR-17 | Layered config: `~/.agora/settings.json` + project-level | Must |
| FR-18 | `agora init` scaffolds directory structure and default config | Must |
| FR-19 | `agora dry-run <file>` previews planned actions without writing | Should |
| FR-20 | Article quality tiers: stub → draft → complete, with incremental upgrades | Should |
| FR-21 | Optional sidecar `.meta.yaml` for raw file metadata | Could |
| FR-22 | Configurable wiki language — agent translates source material | Should |
| FR-23 | `agora stats` command | Could |
| FR-24 | SHA-256 duplicate detection — skip already-processed files | Must |
| FR-25 | `agora retract <file>` traces provenance and flags/rewrites affected articles | Should |
| FR-26 | Daemon startup catch-up: scan `raw/` for unprocessed files before entering watch mode | Must |
| FR-27 | File-based lock for CLI/daemon write coordination | Must |
| FR-28 | Unit tests, integration tests (mock LLM), golden-file tests for format conversion | Must |
| FR-29 | Structured metrics in SQLite: processing time, tokens, success/failure rates | Should |

### Non-Functional Requirements

| ID | Requirement | Priority |
|----|------------|----------|
| NFR-01 | Wiki is fully inspectable — plain markdown files | Must |
| NFR-02 | No vector DB or embeddings — `.md` files are the context | Must |
| NFR-03 | O(1) context per operation relative to wiki size — read index + relevant articles only | Must |
| NFR-04 | Human rarely touches wiki directly — LLM is the sole author | Must |
| NFR-05 | Compatible with Obsidian as viewer/frontend | Should |
| NFR-06 | Agent can use web search to fill knowledge gaps | Should |
| NFR-07 | Per-operation cost tracking: token usage and estimated USD | Should |
| NFR-08 | Offline resilience: queue files during LLM outage, health-check retry loop, resume on reconnect | Should |
| NFR-09 | Single-user — multi-user out of scope for v1 | Must |
| NFR-10 | Processing state tracked in SQLite | Must |
| NFR-11 | Atomic writes (temp file + rename) for file-sync compatibility (Obsidian Sync, Google Drive, Dropbox) | Should |
| NFR-12 | Agent context scales with task complexity, not wiki size | Must |
| NFR-13 | No article version history — old versions replaced on rewrite | Info |
| NFR-14 | Context window fallback: `litellm` → `llm.context_window_override` → 8K default | Must |
| NFR-15 | Schema forward-only — existing articles not retroactively migrated on schema change | Must |

## Tech Stack

| Component | Choice |
|-----------|--------|
| Language | Python |
| LLM provider | Multi-provider via `litellm` (LM Studio, Ollama, Anthropic, OpenAI, OpenRouter) |
| File watching | `watchdog` |
| Format conversion | `pypdf`, `beautifulsoup4`, `python-docx`, `pandas`, `nbconvert` |
| Viewer | Obsidian (or any markdown viewer) |
| Agent framework | Custom ReAct implementation |
| Installation | `pip install` / `pipx install` — single command, cross-platform |

## Decisions

### 1. LLM Provider — Multi-provider via `litellm`

Backends: **local** (LM Studio, Ollama), **Anthropic**, **OpenAI**, **OpenRouter**. Cheap local models for routine tasks (linting, indexing); cloud models for complex reasoning (Q&A, synthesis).

### 2. Agent Execution — Persistent daemon

Long-running daemon watches `raw/` and triggers processing automatically. Drop a file, the agent handles the rest.

### 3. Large Files — Context-window-aware chunking

Chunk size is dynamic, computed as a proportion of the model's context window:
- Available context = model window − system prompt − index overhead − output reserve
- Chunk size = available context × 0.6 (reserves 40% for reasoning + cross-references)

| Strategy | Use case |
|----------|----------|
| **Context-aware chunking** | Default. Chunk size adapts to model's context window |
| **Map-reduce** | Very large docs. Process chunks independently, aggregate results |
| **Hierarchical summarization** | Deeply structured docs (papers, textbooks). Recursive summarization |

**Context window discovery**: `litellm` → `llm.context_window_override` config → 8,192-token fallback.

### 4. Incremental vs Full Recompile

Incremental by default — only process new/changed files and update affected pages. Full recompile available as manual trigger (`agora process --all`) for post-model-change consistency.

### 5. Conflicting & Overlapping Information

| Strategy | Description |
|----------|-------------|
| **Canonical authority** | Most authoritative source is primary. Conflicts presented with attribution, not discarded |
| **Provenance tracking** | Every claim maps to its source. Articles include a "Sources" section with origin documents and dates |
| **Conflict markers** | Contradictions flagged explicitly (e.g., "Conflicting views" section) — never silently resolved |
| **Duplicate merging** | Overlapping sources merged into single concept articles. Contradictions annotated with source attribution |

Default to most recent, most authoritative source while preserving full provenance trail.

### 6. Wiki Format — Obsidian-native

- **Links**: `[[wikilinks]]` (not standard markdown links)
- **Frontmatter**: YAML properties block
- **Tags**: `#tag` format, declared in frontmatter
- **Folder structure**: Obsidian vault-compatible

### 7. Article Schema

```yaml
---
title: "Article Title"
status: stub | draft | complete        # quality tier — upgraded over time
tags: [tag1, tag2]
sources:
  - file: "raw/paper-x.pdf"
    date_ingested: 2026-04-03
categories: [parent/child]
related: ["[[Other Article]]"]
date_created: 2026-04-03
date_modified: 2026-04-03
confidence: high | medium | low        # agent's self-assessed accuracy
---
```

| Field | Required | Description |
|-------|----------|-------------|
| `title` | Yes | Human-readable title |
| `status` | Yes | `stub` (placeholder) / `draft` (partial) / `complete` (full article) |
| `tags` | Yes | Categorization tags |
| `sources` | Yes | Raw source files that contributed to this article |
| `categories` | Yes | Hierarchical category path(s) |
| `related` | No | Wikilinks to related articles |
| `date_created` | Yes | ISO date of creation |
| `date_modified` | Yes | ISO date of last modification |
| `confidence` | No | Defaults to `medium` |

Agent creates `stub` articles on first pass (fast, low-cost) and upgrades to `draft`/`complete` incrementally.

### 8. Error Handling & Recovery

- **Retry**: exponential backoff for transient LLM failures (timeouts, rate limits)
- **Atomic writes**: write to temp file, rename on success — no partial wiki corruption
- **Dead letter queue**: files failing 3+ attempts moved to `raw/_failed/` with error log
- **Processing state**: per-file in SQLite — `pending` | `processing` | `done` | `failed` with timestamps, token usage, error messages

### 9. Deployment & Process Management

- **Install**: `pip install agora-kb` or `pipx install agora-kb`
- **CLI**: `agora start` (daemon), `agora stop`, Ctrl+C for graceful shutdown
- **Daemon**: long-running Python process; no Docker, no OS-specific service managers required
- **Graceful shutdown**: finishes current file, then exits
- **Logging**: file-based with rotation
- Optional: docs for registering as a system service (systemd / launchd / Task Scheduler)

### 10. Deletion & Lifecycle

- Removing a file from `raw/` does **not** auto-delete wiki articles — knowledge persists
- Orphaned articles (source deleted) flagged during lint
- `agora archive` moves stale articles to `wiki/_archive/`

### 11. Security

- **Input sanitization**: validate file types, reject executables and unknown formats
- **Prompt injection defense**: raw content placed in user message with clear delimiters, never in system prompt
- **API key management**: environment variables or `.env`, never in wiki content
- **File permissions**: daemon runs with minimal privileges

### 12. Concurrency & Processing Order

Sequential FIFO processing (by file mtime) by default. Future: parallel processing with file-level locking for independent topics.

### 13. Token Budget & Cost Guardrails

| Guard | Description |
|-------|-------------|
| **Per-file budget** | Max tokens (input + output) per raw file. Exceeding pauses and flags for review |
| **Daily budget** | Max USD/tokens per 24h. Daemon pauses on exhaustion |
| **Session budget** | Max spend per daemon run (start → stop). Safety net for bulk imports |
| **Alert thresholds** | Warning at 80% of any limit (configurable) |

On budget exhaustion: daemon **pauses** (not shuts down), pending files stay queued, log explains which limit was hit. Resumes on budget reset or user override.

### 14. Configuration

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

Notable settings:
- `wiki.language`: ISO 639-1 code. Agent translates source material to this language
- `llm.context_window_override`: manual token count when `litellm` cannot detect the model's window. Falls back to 8,192
- `processing.health_check_interval_seconds`: retry interval during LLM provider outages

`agora init` creates directory structure and default `settings.json`.

### 15. Raw File Metadata (Sidecar Files)

Optional metadata via `raw/<filename>.meta.yaml`:

```yaml
source_url: "https://arxiv.org/abs/2401.12345"
source_type: "arxiv_paper"
priority: high          # high | normal | low — affects processing order
relates_to: ["machine learning", "transformers"]
notes: "Focus on section 3, the architecture comparison"
```

All fields optional. If absent, agent infers from content.

### 16. Versioning & Backup

- **No version history**: agent replaces articles on rewrite. Provenance tracked via frontmatter (`sources`, `date_modified`)
- **No built-in sync**: wiki is a plain folder compatible with Obsidian Sync, Google Drive, OneDrive, Dropbox, or git
- Atomic writes (temp file + rename) prevent sync conflicts from partial writes

### 17. Backlink Maintenance

Two-phase approach:

1. **On write**: scan new article for concepts matching existing titles → insert `[[wikilinks]]` and update `related` frontmatter in referenced articles
2. **Periodic sweep** (during lint): full-wiki scan for missing cross-references, catching links to articles created *after* the referrer

Avoids reading the entire wiki on every new file while maintaining link integrity over time.

### 18. Index Structure — Hierarchical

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
- [[article-y]] — Brief summary (2026-04-02)
- ... (last 20)

## By Category

### Machine Learning
- [[transformers]] — Architecture overview
- [[attention-mechanisms]] — Core concept
- ... (see [[_cat_machine-learning]] for all 45 articles)
```

When a category exceeds ~30 articles, the agent creates a category sub-index (`wiki/_cat_<category>.md`). Keeps the master index within context window limits.

### 19. Agent Context Strategy

The agent does **not** load the entire wiki into context. Per-operation context is O(1) relative to wiki size:

1. **Startup**: read `_index.md` + `_categories.md` to build an in-context index
2. **Per file**: read raw file → consult index for related articles → read only those articles
3. **Q&A**: read index → follow relevant links → read target articles

A 10,000-article wiki costs the same per-file as a 100-article wiki (assuming similar cross-reference density).

### 20. Source Retraction

`agora retract <file>`:

1. Looks up content hash and processing history in SQLite
2. Scans all wiki articles whose `sources` frontmatter references the file
3. **Single-source articles**: marks as `stub` with `[retracted source]` notice, flags for review
4. **Multi-source articles**: rewrites excluding retracted source's contributions
5. Updates `_index.md` and backlinks
6. Moves raw file to `raw/_retracted/`

### 21. Startup Catch-up

Before entering watch mode, the daemon:

1. Scans `raw/` (excluding `_failed/`, `_retracted/`)
2. Compares against SQLite state DB for `pending` or unseen files
3. Computes SHA-256 hashes to detect files modified while daemon was down
4. Queues unprocessed/modified files in FIFO order (by mtime)
5. Processes catch-up queue, then transitions to live watching

### 22. CLI/Daemon Locking

Write commands (`process`, `lint`, `retract`, `archive`) coordinate via file lock:

- Daemon holds `<wiki_path>/.agora.lock` during file processing
- CLI commands wait for lock release (configurable timeout)
- If no daemon running, CLI acquires lock directly
- Stale lock detection via PID stored in lock file

Read-only commands (`status`, `stats`, `search`, `config`, `dry-run`, `logs`) never acquire the lock.

### 23. Offline Resilience

When the LLM provider is unreachable:

1. Daemon detects failure on first API call
2. New files continue to be queued as `pending` in SQLite
3. Health-check retry loop pings provider every 60s (configurable)
4. On successful ping, resumes processing pending queue in FIFO order
5. Daemon does **not** shut down — logs warning on failure, notice on recovery

### 24. Observability & Metrics

Structured metrics in SQLite:

| Metric | Description |
|--------|-------------|
| `processing_time_ms` | Wall-clock time per raw file |
| `tokens_input` / `tokens_output` | Token counts per operation |
| `estimated_cost_usd` | Per-operation cost estimate |
| `success_count` / `failure_count` | Rolling counts, queryable by time range |
| `articles_created` / `articles_updated` | Per-operation and cumulative |
| `avg_article_word_count` | Updated on each write |

Surfaced via `agora stats` and the dashboard.

### 25. Testing Strategy

| Layer | Scope | Method |
|-------|-------|--------|
| **Unit** | Config loading, file hashing, chunking math, SQLite state, format conversion, lock acquisition | `pytest` — deterministic, no LLM calls |
| **Integration** | Full pipeline: raw file → wiki article, backlinks, index updates, retraction | Mock LLM with canned responses — tests orchestration |
| **Golden-file** | Format conversion (Tier 1–3): known inputs → expected markdown | Snapshot comparison for regression detection |

LLM output quality is non-deterministic — the lint system (FR-09) serves as the quality check.

### 26. CLI Command Surface

```
agora init                    # Scaffold directory structure + default config
agora start                   # Start daemon (watches raw/)
agora stop                    # Graceful shutdown (finishes current file)
agora status                  # Daemon health, queue size, last processed file
agora process <file>          # Process a specific file (bypasses queue)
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
