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
                                 wikilinks               ~N articles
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
- **Identity**: file path (`files.path` in SQLite). SHA-256 hash detects content changes — same path + different hash triggers re-ingest; same hash across any path is a duplicate and skipped
- **Normalization**: convert to markdown before LLM processing
- **Sidecar metadata**: optional `.meta.yaml` per raw file (see [Sidecar Metadata](#sidecar-metadata))
- **Web clipping**: Obsidian Web Clipper or equivalent

#### Supported Input Formats

| Tier | Formats | Strategy |
|------|---------|----------|
| **1 — Native** | `.md`, `.txt`, `.html` | Direct read / HTML tag stripping |
| **2 — Conversion** | `.pdf`, `.docx`, `.csv`, `.json`, `.ipynb` | Python libraries (`pypdf`, `python-docx`, `csv` stdlib, `nbformat`) |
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

#### Core Pipeline

| ID | Requirement | Priority |
|----|------------|----------|
| FR-01 | Daemon start/stop with graceful shutdown (finishes current file) | Must |
| FR-02 | Filesystem watcher on `raw/` triggers ingest | Must |
| FR-03 | Daemon catch-up: scan `raw/` for unprocessed files before entering watch mode | Must |
| FR-04 | SHA-256 change detection — skip unchanged files, re-ingest modified, deduplicate identical content | Must |
| FR-05 | Agent produces structured wiki `.md` from raw content | Must |
| FR-06 | ReAct loop: reason before acting. Testable: each tool call is preceded by a logged reasoning step (S06 emits structured log with classification and plan before each action). | Must |
| FR-07 | Dynamic chunk sizing relative to model context window | Must |
| FR-08 | Configurable retry with exponential backoff for transient LLM failures | Must |
| FR-09 | Dead-letter queue: files failing max retries moved to `raw/_failed/` with error log | Must |

#### Wiki Structure

| ID | Requirement | Priority |
|----|------------|----------|
| FR-10 | Bidirectional `[[wikilinks]]` between related articles | Must |
| FR-11 | Auto-maintained master index with summaries | Must |
| FR-12 | Hierarchical concept categorization | Must |
| FR-13 | Article quality tiers: stub → draft → complete | Should |

#### Infrastructure

| ID | Requirement | Priority |
|----|------------|----------|
| FR-14 | Layered config: `~/.agora/settings.json` + project-level | Must |
| FR-15 | `agora init` scaffolds directory structure and default config | Must |
| FR-16 | Token budget and cost guardrails (per-file, daily, session) | Must |
| FR-17 | File-based lock for CLI/daemon write coordination | Must |
| FR-18 | Unit, integration (mock LLM), and golden-file tests | Must |
| FR-19 | Structured metrics in SQLite: processing time, tokens, success/failure | Should |

#### Features

| ID | Requirement | Priority |
|----|------------|----------|
| FR-20 | Q&A interface against wiki content | Should |
| FR-21 | Q&A outputs persisted into wiki | Should |
| FR-22 | CLI search over wiki content | Should |
| FR-23 | Periodic lint passes for consistency | Should |
| FR-24 | `agora archive` — move stale/orphaned articles to `wiki/_archive/` | Should |
| FR-25 | `agora retract <file>` traces provenance, flags/rewrites affected articles | Should |
| FR-26 | `agora dry-run <file>` previews actions without writing | Should |
| FR-27 | Configurable wiki language — agent translates source material | Should |
| FR-28 | CLI/TUI dashboard: status, stats, processing logs | Should |
| FR-29 | Dashboard manual triggers: recompile, lint, Q&A | Should |
| FR-30 | `agora config` — show effective configuration and update values | Should |
| FR-31 | Output formats: Marp slides, matplotlib charts | Could |
| FR-32 | Optional sidecar `.meta.yaml` for raw file metadata | Could |
| FR-33 | `agora stats` command | Could |
| FR-34 | `agora logs` — tail daemon log | Could |

### Non-Functional

#### Architecture

| ID | Requirement | Priority |
|----|------------|----------|
| NFR-01 | Wiki is fully inspectable — plain markdown files | Must |
| NFR-02 | No vector DB or embeddings — `.md` files are the context | Must |
| NFR-03 | Bounded context per operation: context tokens must not exceed `index_overhead` (≤2,000 tokens) + related articles (≤5 articles) regardless of wiki size. Testable: measure context tokens for a 10-article wiki vs. a 1,000-article wiki; difference must be <10%. See S06 acceptance criteria for the NFR-03 integration test. | Must |
| NFR-04 | LLM is sole author — all wiki writes go through the agent's write path (S07 `WikiWriter`). Testable: no direct `open()` writes to wiki files outside of `WikiWriter`. | Must |
| NFR-05 | Compatible with Obsidian as viewer | Should |
| NFR-06 | No article version history — old versions replaced on rewrite | Info |

#### Operational

| ID | Requirement | Priority |
|----|------------|----------|
| NFR-07 | Single-user only (multi-user out of scope for v1) | Must |
| NFR-08 | Processing state tracked in SQLite | Must |
| NFR-09 | Atomic writes (temp file + rename) for file-sync compatibility | Must |
| NFR-10 | Schema forward-only — no retroactive migration | Must |
| NFR-11 | Context window fallback: `litellm` → config override → 8K default | Must |

#### Quality & Safety

| ID | Requirement | Priority |
|----|------------|----------|
| NFR-12 | Input sanitization (allowlisted file types, reject executables) and prompt injection defense | Must |
| NFR-13 | Per-operation cost tracking (tokens + estimated USD) | Should |
| NFR-14 | Offline resilience: queue during outage, health-check retry, resume on reconnect | Should |
| NFR-15 | Agent can use web search to fill knowledge gaps | Should (deferred to v2 — no spec covers this in v1) |
| NFR-16 | File-based structured logging with rotation | Should |

## Tech Stack

| Component | Choice |
|-----------|--------|
| Language | Python |
| LLM routing | `litellm` (LM Studio, Ollama, Anthropic, OpenAI, OpenRouter) |
| File watching | `watchdog` |
| Format conversion | `pypdf`, `beautifulsoup4`, `python-docx`, `csv` (stdlib), `nbformat` |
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

### Content Update Strategy

When the daemon detects a modified raw file (SHA-256 mismatch):

| Scenario | Behavior |
|----------|----------|
| **Raw file modified** | Full re-ingest. Single-source articles overwritten; multi-source articles rewritten with all current sources. |
| **Raw file deleted** | No automatic action. Use `agora retract <file>` for controlled removal. |
| **Model changed** | `agora process --all` for full recompile. |

No incremental merge — the LLM rewrites the full article each time. This keeps the pipeline idempotent.

### Conflict Resolution

- **Canonical authority**: most authoritative source is primary; conflicts attributed, not discarded
- **Provenance**: every claim traces to its source via frontmatter `sources`
- **Conflict markers**: contradictions flagged explicitly — never silently resolved
- **Deduplication**: overlapping sources merged into single articles with attribution
- **Concept merging**: when multiple raw files map to the same concept, the agent merges into a single article with all files in `sources`. The agent consults `_index.md` before creating new articles to detect existing matches.
- **A-01 note**: Cross-references between articles are expressed through `[[wikilinks]]` in article bodies, not a separate relationship data structure. S07 derives backlinks deterministically from wikilinks (ADR-005). There is no explicit `relationship_hints` output from the agent.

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

**Confidence scoring**:
- `high` — peer-reviewed source, consistent with existing articles, unambiguous
- `medium` (default) — credible source but unverified, or minor ambiguity
- `low` — informal source (tweet, forum post), contradicts existing articles, or speculative

The agent upgrades confidence when additional sources corroborate a claim.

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

**Category management**: categories are emergent — the agent creates them during ingestion. `agora init` seeds from `categories.seed` config (default: empty). The agent must consult `_categories.md` before creating a new category and prefer existing parents. Lint (FR-23) flags categories with fewer than 2 articles for potential merge.

### Backlink Maintenance

1. **On write**: scan new article for concept matches → insert `[[wikilinks]]`, update `related` frontmatter in both directions
2. **Periodic sweep** (lint): full scan for missing cross-references (catches links to articles created *after* the referrer)

### Search vs. Ask

**`agora search <query>`** — deterministic, no LLM call:
1. SQLite FTS5 virtual table over article frontmatter (`title`, `tags`, `categories`) and body text
2. FTS index rebuilt incrementally on each article write
3. Returns ranked list: title, matched snippet, relevance score
4. Supports prefix queries and boolean operators (`AND`, `OR`, `NOT`)

**`agora ask "<question>"`** — LLM-powered Q&A:
1. FTS narrows candidate articles (top N by relevance)
2. Agent reads candidates, follows `[[wikilinks]]` as needed
3. LLM synthesizes answer with source citations
4. Answer optionally persists into the wiki (FR-21)

Key difference: `search` is instant local lookup; `ask` is an LLM reasoning pass over search results.

### Error Handling & Recovery

- **Retry**: exponential backoff for transient LLM failures (configurable max retries + base delay)
- **Atomic writes**: temp file + `os.replace()` (with `os.fsync()` before rename) — no partial corruption, file-sync safe, cross-platform
- **Dead-letter queue**: files failing max retries → `raw/_failed/` with error log
- **State machine**: per-file in SQLite (`pending` → `processing` → `done` | `failed`) with timestamps, token counts, error messages

### SQLite State Schema

Single database at `<project>/.agora/state.db`. Forward-only — no retroactive migrations (NFR-10).

**`files`** — per-file processing state and deduplication:

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `path` | TEXT UNIQUE | Relative path under `raw/` |
| `sha256` | TEXT NOT NULL | Content hash for deduplication |
| `status` | TEXT NOT NULL | `pending` / `processing` / `done` / `failed` |
| `error` | TEXT | Last error message (if `failed`) |
| `retries` | INTEGER DEFAULT 0 | Attempt count |
| `retry_after` | TEXT | Nullable ISO 8601 timestamp for retry scheduling (S08, S09) |
| `created_at` | TEXT | ISO 8601 — first seen |
| `updated_at` | TEXT | ISO 8601 — last state change |

**`metrics`** — per-operation observability (FR-19):

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `file_id` | INTEGER FK | References `files.id` |
| `tokens_input` | INTEGER | Input tokens consumed |
| `tokens_output` | INTEGER | Output tokens consumed |
| `estimated_cost_usd` | REAL | Estimated cost |
| `processing_time_ms` | INTEGER | Wall-clock duration |
| `articles_created` | INTEGER | Count |
| `articles_updated` | INTEGER | Count |
| `timestamp` | TEXT | ISO 8601 |

**`budgets`** — rolling budget tracking:

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `scope` | TEXT NOT NULL | `daily` / `session` |
| `window_start` | TEXT | ISO 8601 |
| `tokens_used` | INTEGER | Cumulative tokens |
| `cost_usd` | REAL | Cumulative cost |

**`search_fts`** — FTS5 virtual table (rebuilt incrementally on article write):

Columns: `article_path`, `title`, `tags`, `categories`, `body`. Tokenizer: `porter unicode61`.

Indexes: `files(sha256)`, `files(status)`, `metrics(file_id)`, `budgets(scope, window_start)`.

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

### Archive

`agora archive` moves stale or orphaned articles to `wiki/_archive/`:

| Criterion | Definition |
|-----------|------------|
| **Stale** | `status: stub` and not updated in N days (default: 180 via `archive.stale_days`) |
| **Orphaned** | Every source in frontmatter has been retracted or deleted from `raw/` |

Behavior:
1. Scan all articles; evaluate stale/orphan criteria
2. Move matched articles to `wiki/_archive/` (preserving subdirectory structure)
3. Remove from `_index.md` and `_categories.md`
4. Strip `[[wikilinks]]` to archived articles from remaining articles; leave `<!-- archived: title -->` comment
5. `--dry-run` lists candidates without moving

Archived articles are not deleted — restore by moving back to `wiki/`.

### Startup Catch-up

Before entering watch mode, the daemon reconciles state:
1. Scan `raw/` (excluding `_failed/`, `_retracted/`)
2. For each file, look up `path` in SQLite:
   - **Not found** → new file, queue for processing
   - **Found, status `pending`/`processing`/`failed`** → incomplete, re-queue (regardless of hash)
   - **Found, status `done`, hash matches** → unchanged, skip
   - **Found, status `done`, hash differs** → modified while daemon was down, queue for re-ingest
3. Queue ordered FIFO by `mtime`
4. Drain catch-up queue, then enter watch mode

### CLI/Daemon Write Coordination

Write commands (`process`, `lint`, `retract`, `archive`) coordinate via advisory file lock (`.agora/agora.lock`):
- Daemon holds lock during writes; CLI blocks until release (configurable timeout)
- CLI acquires lock directly if no daemon is running
- Stale lock detection via PID stored in lock file

Read-only commands (`status`, `stats`, `search`, `config`, `dry-run`, `logs`) bypass the lock.

**Lock timeout**: CLI waits up to `lock.timeout_seconds` (default: 30). On expiry, the command exits non-zero with a message identifying the lock holder (PID, start time). The lock is never forcibly broken — the user retries or runs `agora stop`.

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
| `success_count` / `failure_count` | Derived from `files` table counts (`status = 'done'` / `'failed'`), not stored in `metrics` |
| `articles_created` / `articles_updated` | Per-operation and cumulative |
| `avg_article_word_count` | Derived on demand by scanning wiki articles at display time |

### Testing Strategy

| Layer | Scope | Method |
|-------|-------|--------|
| **Unit** | Config, hashing, chunking, SQLite state, format conversion, locking | `pytest` — deterministic, no LLM |
| **Integration** | Full pipeline: raw → wiki article, backlinks, index updates, retraction | Mock LLM with canned responses |
| **Golden-file** | Format conversion (Tier 1-3): known inputs → expected markdown | Snapshot comparison |

LLM output is non-deterministic — lint (FR-23) serves as the runtime quality gate.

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
    "provider": "anthropic | openai | ollama | openrouter",
    "model": "your-model-id",
    "api_key_env": "LLM_API_KEY",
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
  "archive": {
    "stale_days": 180
  },
  "lock": {
    "timeout_seconds": 30
  },
  "categories": {
    "seed": []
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
agora start                   # Start daemon (watches raw/, daemonizes)
agora start --foreground      # Foreground mode (no daemonize; stdout logging)
agora stop                    # Graceful shutdown (finishes current file)
agora status                  # Daemon health, queue size, last processed file
agora process <file>          # Process specific file (bypasses queue)
agora process --all           # Full recompile — reprocess all raw files
agora process --dry-run <file> # Alias for `agora dry-run <file>`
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
agora budget reset            # Reset token/cost budget counters
```

## References

- [Karpathy's tweet on LLM Knowledge Bases](https://x.com/karpathy/status/2039805659525644595)
- [Architecture diagram by @himanshustwts](https://x.com/himanshustwts/status/2039811786602607052)
- [Breakdown by @DataChaz](https://x.com/DataChaz/status/2039963758790156555)
