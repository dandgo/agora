# S06 — ReAct Agent & LLM Integration

## Summary

Implement the central ReAct (Reason+Act) agent that orchestrates the ingestion pipeline. Integrates with LLMs via `litellm`, implements dynamic chunk sizing relative to model context window, and follows the observe → think → act → reflect loop. The agent reads raw content, classifies it, extracts concepts, identifies relationships, and produces structured wiki articles.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-05 | Agent produces structured wiki `.md` from raw content | Must |
| FR-06 | ReAct loop: reason before acting | Must |
| FR-07 | Dynamic chunk sizing relative to model context window | Must |

## Depends On

- **S01** — config for LLM provider, model, API key, context window override
- **S02** — SQLite state for file tracking
- **S03** — format conversion (raw → markdown input)

## Design References

- **ReAct Agent**: `docs/requirements.md` — ReAct Agent section (observe/think/act/reflect loop, O(1) context)
- **Context-Aware Chunking**: `docs/requirements.md` — Context-Aware Chunking section (formula, strategies)
- **Conflict Resolution**: `docs/requirements.md` — Conflict Resolution section
- **Security**: `docs/requirements.md` — Security section (prompt injection defense)

## Architecture

### Tool Registry

The agent operates through a fixed set of tools. Each tool has a typed signature, defined return value, and explicit failure mode. The agent selects tools via LLM tool/function calling (not free-text parsing).

| Tool | Signature | Returns | On Failure |
|------|-----------|---------|------------|
| `read_index` | `() -> IndexContext` | Contents of `_index.md` + `_categories.md` | Fatal — agent cannot operate without index |
| `read_article` | `(path: str) -> ArticleContent` | Frontmatter + body of a wiki article | Return error message; agent decides whether to skip or retry |
| `search_wiki` | `(query: str, limit: int = 10) -> list[SearchResult]` | FTS5 results: path, title, snippet, score | Return empty list (no matches is valid) |
| `list_articles` | `(category: str \| None = None) -> list[ArticleSummary]` | Article paths + titles, optionally filtered by category | Return empty list |
| `write_article` | `(path: str, frontmatter: dict, body: str) -> WriteResult` | Confirmation with path written | Fatal for this file — escalate to error handler (S09) |
| `update_index` | `(entries: list[IndexEntry]) -> WriteResult` | Confirmation that `_index.md` and `_categories.md` updated | Fatal for this file — escalate to error handler |
| `finish` | `(summary: AgentResult) -> None` | Terminates the ReAct loop | N/A |

**Data types:**

```python
@dataclass
class IndexContext:
    index_content: str        # raw text of _index.md
    categories_content: str   # raw text of _categories.md
    total_articles: int

@dataclass
class ArticleContent:
    path: str
    frontmatter: dict
    body: str

@dataclass
class SearchResult:
    path: str
    title: str
    snippet: str
    score: float

@dataclass
class ArticleSummary:
    path: str
    title: str
    category: str

@dataclass
class IndexEntry:
    path: str
    title: str
    summary: str       # one-line summary for index listing
    category: str

@dataclass
class WriteResult:
    path: str
    action: str        # "created" | "updated"

@dataclass
class AgentResult:
    """Output contract — consumed by the wiki writer (S07) and state tracker (S02)."""
    articles_created: list[WriteResult]
    articles_updated: list[WriteResult]
    concepts_extracted: list[str]
    relationships: list[tuple[str, str]]  # (source_article, target_article)
    warnings: list[str]
```

### Stopping Conditions

The ReAct loop terminates when any of these conditions is met:

1. **Agent calls `finish`** — normal completion. The agent has processed the input, written articles, and produced an `AgentResult`.
2. **Max iterations reached** — hard limit of **10 iterations per file** (configurable via `processing.max_agent_iterations`). On limit hit: save any partial progress, log a warning, and return whatever `AgentResult` has been accumulated. The file is marked `done` (not `failed`) if at least one article was written, otherwise `failed`.
3. **Token budget exceeded** — the per-file token budget (S10) is checked before each iteration. If exceeded: call `finish` with partial results.
4. **Fatal tool error** — `write_article` or `update_index` failure escalates to S09 error handler. The loop terminates and the file is marked `failed`.

### Reflection Step

The "reflect" phase after each "act" verifies:

1. **Frontmatter validity** — all required fields present, correct types, valid `status`/`confidence` enum values
2. **Wikilink resolution** — every `[[wikilink]]` in the article body resolves to an existing article OR is explicitly a new article the agent is creating in this batch
3. **Non-empty body** — article body has substantive content (not just frontmatter)
4. **Index consistency** — any article written has a corresponding entry queued for `update_index`

If reflection fails, the agent gets one retry with the validation error fed back as context. If it fails again, the article is written as-is with a `"validation_warning"` field in the `AgentResult`.

### Article Matching Algorithm

When the agent extracts a concept from raw content, it determines whether to create a new article or update an existing one:

1. **Exact slug match**: slugify the concept title (`kebab-case`, lowercase, strip punctuation) and check if `wiki/concepts/<slug>.md` or `wiki/sources/<slug>.md` exists on disk.
2. **Index title search**: search `_index.md` for the concept title (case-insensitive substring match).
3. **FTS fuzzy match**: call `search_wiki(concept_title, limit=3)` and check if the top result has a score above the **match threshold** (configurable, default `0.8`).
4. **LLM confirmation**: if FTS returns a close match (score 0.5–0.8), ask the LLM: "Is concept X the same as existing article Y?" This costs one extra LLM call but prevents duplicate articles.
5. **Create new**: if no match found at any step, create a new article.

**Filename generation**: `kebab-case` slug of the title. Concept articles go to `wiki/concepts/<slug>.md`, source summaries to `wiki/sources/<slug>.md`. Collisions are resolved by appending a numeric suffix (`-2`, `-3`).

### Prompt Structure

**System prompt** (fixed, not user-configurable):

```
You are a knowledge base agent. You organize raw content into structured
wiki articles with YAML frontmatter, [[wikilinks]], and categorization.

You have access to tools. Use them to read the wiki index, search for
existing articles, and write new or updated articles.

Rules:
- Always check the index before creating a new article
- Use [[wikilinks]] for all cross-references
- Every claim must trace to a source via the `sources` frontmatter field
- Flag contradictions explicitly — never silently resolve them
- Prefer merging into existing articles over creating duplicates
- Call `finish` when you are done processing the current input
```

**User message template** (per file):

```
<input_metadata>
File: {filename}
Format: {original_format}
Converter warnings: {conversion_warnings}
</input_metadata>

<input_content>
{converted_markdown_content}
</input_content>

Process this content into wiki articles. Start by reading the index
to understand existing coverage, then create or update articles as needed.
```

Raw content is always placed in the **user message** with delimiters, never in the system prompt. This is the prompt injection defense boundary (NFR-12).

**Expected output format**: The agent does NOT produce free-text responses. It exclusively uses tool calls. Each turn is one or more tool calls, followed by observation of results, followed by more tool calls or `finish`.

## Acceptance Criteria

- [ ] LLM integration via `litellm` — supports Anthropic, OpenAI, Ollama, OpenRouter, LM Studio
- [ ] Context window resolution chain: `litellm` → `llm.context_window_override` → 8,192 fallback
- [ ] Dynamic chunk sizing: `available_tokens = context_window - system_prompt - index_overhead - output_reserve`, chunk = 60% of available
- [ ] Chunking strategies: context-aware (default), map-reduce (large docs), hierarchical summarization (structured docs)
- [ ] ReAct loop: observe (detect file) → think (classify, extract concepts) → act (create/update articles) → reflect (verify)
- [ ] O(1) context: loads `_index.md` + `_categories.md` at startup, reads only related articles per file
- [ ] Concept merging: consults `_index.md` before creating new articles to detect existing matches
- [ ] Conflict resolution: canonical authority, provenance tracking, conflict markers (never silently resolved)
- [ ] Prompt injection defense: raw content placed in user message with delimiters, never in system prompt
- [ ] Agent returns structured output: `AgentResult` with articles created/updated, concepts extracted, relationships identified
- [ ] **Tool registry**: all 7 tools implemented with typed signatures per the tool registry table
- [ ] **Stopping conditions**: `finish` tool, max 10 iterations (configurable), token budget check per iteration, fatal tool error exits loop
- [ ] **Reflection step**: validates frontmatter fields, wikilink resolution, non-empty body, index consistency; one retry on validation failure
- [ ] **Article matching**: 4-step algorithm (slug match → index search → FTS fuzzy → LLM confirmation) before creating new articles; match threshold configurable (default 0.8)
- [ ] **Filename generation**: `kebab-case` slug of title; concepts in `wiki/concepts/`, sources in `wiki/sources/`; numeric suffix for collisions
- [ ] **Prompt structure**: fixed system prompt, user message template with `<input_content>` delimiters, tool-call-only output (no free-text)
- [ ] **Output parsing**: agent uses LLM tool/function calling; malformed tool calls trigger a retry with error feedback; 2 consecutive parse failures → file marked `failed`
- [ ] Tests: integration tests with mock LLM returning canned tool call responses
- [ ] Tests: article matching algorithm tested with exact, fuzzy, and no-match scenarios
- [ ] Tests: reflection validation tested with valid and invalid frontmatter/wikilinks

## NFRs Applied

- **NFR-03** — O(1) context per operation relative to wiki size
- **NFR-04** — LLM is sole author
- **NFR-11** — Context window fallback chain
- **NFR-12** — Prompt injection defense (raw content in user message with delimiters, never system prompt)
