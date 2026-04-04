# S06 — ReAct Agent Orchestration

## Summary

Implement the ReAct (Reason+Act) agent that orchestrates the ingestion pipeline. Follows the observe → think → act → reflect loop, using a fixed set of tools to read wiki state, create/update articles, and maintain indexes. The agent reads converted content (from S03), consults the wiki index, extracts concepts, identifies relationships, and produces structured wiki articles.

LLM communication, context window management, and document chunking are handled by S06a (LLM Client & Chunking Engine). This spec owns only the agent loop, tool definitions, prompt structure, article matching, and output contract.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-05 | Agent produces structured wiki `.md` from raw content | Must |
| FR-06 | ReAct loop: reason before acting | Must |

## Depends On

- **S01** — config for agent behavior settings
- **S02** — SQLite state for file tracking and shared FTS query function (`search_wiki` tool delegates to S02's FTS query helper)
- **S03** — format conversion (raw → markdown input)
- **S06a** — LLM client and chunking engine (all LLM calls go through S06a)

## Design References

- **ReAct Agent**: `docs/requirements.md` — ReAct Agent section (observe/think/act/reflect loop, Bounded context)
- **Conflict Resolution**: `docs/requirements.md` — Conflict Resolution section
- **Security**: `docs/requirements.md` — Security section (prompt injection defense)

## Architecture

### Tool Registry

The agent operates through a fixed set of tools. Each tool has a typed signature, defined return value, and explicit failure mode. The agent selects tools via LLM tool/function calling (not free-text parsing).

| Tool | Signature | Returns | On Failure |
|------|-----------|---------|------------|
| `read_index` | `() -> IndexContext` | Contents of `_index.md` + `_categories.md` | Fatal — agent cannot operate without index |
| `read_article` | `(path: str) -> ArticleContent` | Frontmatter + body of a wiki article | Return error message; agent decides whether to skip or retry |
| `search_wiki` | `(query: str, limit: int = 10) -> list[SearchResult]` | FTS5 results: path, title, snippet, score. **Uses shared FTS query function from S02** (S02 creates the table and provides query helpers; S11 provides CLI wrapper). | Return empty list (no matches is valid) |
| `list_articles` | `(category: str \| None = None) -> list[ArticleSummary]` | Article paths + titles, optionally filtered by category | Return empty list |
| `write_article` | `(path: str, frontmatter: dict, body: str) -> WriteResult` | Confirmation with path written. Delegates to S07 WikiWriter — write happens immediately during agent loop (not batched). | Fatal for this file — escalate to error handler (S09) |
| `update_index` | `(entries: list[IndexEntry]) -> WriteResult` | Confirmation that `_index.md` and `_categories.md` updated | Fatal for this file — escalate to error handler |
| `finish` | `(summary: AgentResult) -> None` | Terminates the ReAct loop | N/A |

**Write semantics:** The `write_article` and `update_index` tools perform **immediate writes** via S07's `WikiWriter` during the agent loop — they are not batched. This allows the agent's reflect step to verify that writes succeeded and that wikilinks resolve correctly. S08's pipeline diagram shows S07 writes as interleaved with S06 execution, not as a separate sequential step.

**Type conversion boundary:** The LLM produces string paths in tool call arguments. The tool execution layer converts `str → Path` before passing to S07's `WikiWriter` (which accepts `Path`). This conversion happens in the tool dispatch layer, not in the agent loop or WikiWriter.

**Path validation:** The `write_article` tool validates the `path` parameter before writing (after str→Path conversion):
1. Path must be relative (no leading `/`)
2. Path must start with an allowed prefix: `wiki/concepts/` or `wiki/sources/` (configurable list; additional prefixes like `wiki/qa/` can be added via config or code change without modifying the validation logic)
3. Path must not contain `..` components
4. Filename must match slug format: lowercase alphanumeric + hyphens, ending in `.md`
5. Violations return a tool error (not a fatal error) — the agent can retry with a corrected path.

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
    # relationship_hints removed — relationships are derived solely from [[wikilinks]]
    # in article bodies by S07 (ADR-005). A separate relationship data source would
    # create reconciliation ambiguity with no clear invariant. Metrics on relationships
    # should be derived post-write from the wikilinks S07 extracts.
    warnings: list[str]
```

### Stopping Conditions

The ReAct loop terminates when any of these conditions is met:

1. **Agent calls `finish`** — normal completion. The agent has processed the input, written articles, and produced an `AgentResult`.
2. **Max iterations reached** — hard limit of **10 iterations per file** (configurable via `processing.max_agent_iterations`). On limit hit: run cleanup — call `update_index` for any articles written but not yet indexed (prevents orphan articles). **Index tracking**: The agent loop maintains a set of `articles_written` (paths) and a set of `articles_indexed` (paths updated via `update_index`). On max-iteration cleanup, the difference (`articles_written - articles_indexed`) identifies articles needing index entries. Save partial progress, log a warning, and return whatever `AgentResult` has been accumulated. The file is marked `done` (not `failed`) if at least one article was written, otherwise `failed`.
3. **Token budget exceeded** — the per-file token budget (S10) is checked before each iteration. If exceeded: call `finish` with partial results.
4. **Fatal tool error** — `write_article` or `update_index` failure escalates to S09 error handler. The loop terminates and the file is marked `failed`.
5. **Context window exceeded** — If S06a raises `ContextWindowExceededError` during an LLM call, S06 catches it and raises `ReChunkRequired(current_chunk_size)`. S08 catches `ReChunkRequired`, re-invokes S06a's chunking engine with `chunk_size / 2`, and re-runs the agent on the smaller chunks. Maximum re-chunk depth: 2 (defined in S06a). If depth 2 still fails, the file is classified as a permanent error.

### Reflection Step

The "reflect" phase after each "act" verifies:

1. **Frontmatter validity** — all required fields present, correct types, valid `status`/`confidence` enum values
2. **Wikilink resolution** — every `[[wikilink]]` in the article body resolves to an existing article OR is explicitly a new article the agent is creating in this batch
3. **Non-empty body** — article body has substantive content (not just frontmatter)
4. **Index consistency** — any article written has a corresponding entry queued for `update_index`

If reflection fails, the agent gets one retry with the validation error fed back as context. If it fails again, the article is written as-is with a `"validation_warning"` field in the `AgentResult`.

### Conversation History Management

The ReAct loop accumulates tool calls and results across iterations. Without management, history can exceed the context window.

**Strategy: Sliding window with compressed observations**

1. **System prompt + current user message**: Always retained in full.
2. **Tool call history**: The last 3 iterations are retained verbatim. Earlier iterations are compressed **deterministically** (no LLM call) to a single-line summary: `"[Turn N] Called {tool_name}({args_truncated_50_tokens}) → {result_truncated_50_tokens}"`. Args and results are truncated to 50 tokens each. **Token truncation algorithm (A-02 fix)**: Use `litellm.encode(model, text)` to get token IDs, slice to first 50 IDs, then `litellm.decode(model, token_ids[:50])` to produce the truncated string. **Implementation note**: Verify `litellm.encode()` / `litellm.decode()` availability at implementation time (litellm 1.40+ may expose these differently). If unavailable, use `tiktoken` directly (litellm uses it internally for OpenAI-compatible models) or fall back to a character-based approximation (50 tokens ≈ 200 characters, slice at the last word boundary before 200 chars). `litellm.token_counter()` is used only for counting, not slicing. **Exception**: `read_article` results for the most recent 5 articles read are retained in full regardless of iteration age, since article content is the agent's primary working memory.
3. **Token cap**: Before each iteration, measure total conversation tokens via `litellm.token_counter()`. If total exceeds `available_tokens` (from S06a budget), compress the oldest uncompressed iteration (excluding retained `read_article` results). If still over budget after compressing all iterations, truncate retained `read_article` results to their first 500 tokens, oldest first.
4. **Index context**: `_index.md` and `_categories.md` content loaded at iteration 1 is retained throughout (not re-loaded).

This ensures the agent always has recent context for reflection while staying within the model's context window.

### Article Matching Algorithm

When the agent extracts a concept from raw content, it determines whether to create a new article or update an existing one:

1. **Exact slug match**: slugify the concept title (`kebab-case`, lowercase, strip punctuation) and check if `wiki/concepts/<slug>.md` or `wiki/sources/<slug>.md` exists on disk.
2. **Index title search**: search `_index.md` for the concept title (case-insensitive substring match).
3. **FTS fuzzy match**: call `search_wiki(concept_title, limit=3)`. **Bootstrap note**: During first-file processing, FTS is empty — `search_wiki` returns no results. In this case, fall back to a directory scan of `wiki/concepts/` and `wiki/sources/` for title matching (step 2 covers this). This is a known limitation that resolves itself after the first file is processed. Results are ranked by FTS5 BM25 score (more negative = better match). The top result is considered a match if its rank is below the **match threshold** (configurable, default rank `< -1.0`). Scores between -1.0 and -0.5 trigger LLM confirmation (step 4). **Small-corpus mitigation (AG-01 fix)**: When the wiki contains fewer than `min_corpus_size_for_threshold` articles (configurable, default: 10), bypass the BM25 threshold and always use LLM confirmation (step 4) for any FTS result. This costs one extra LLM call per match but prevents early-stage duplicate articles. **BM25 threshold caveat**: BM25 scores are not normalized — they depend on corpus size, document length, and term frequency. The default thresholds are tuned for a medium-sized wiki (50-500 articles). For very large wikis (>1000 articles), scores tend to be more negative, which may cause false positives. Consider using relative ranking (gap between top result and second result) as a secondary signal in ambiguous cases. Threshold values may need per-project tuning.
4. **LLM confirmation**: if FTS returns a close match (rank between -1.0 and -0.5), ask the LLM: "Is concept X the same as existing article Y?" This costs one extra LLM call but prevents duplicate articles.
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

- [ ] ReAct loop: observe (detect file) → think (classify, extract concepts) → act (create/update articles) → reflect (verify)
- [ ] Bounded context: loads `_index.md` + `_categories.md` at startup, reads only related articles per file
- [ ] Concept merging: consults `_index.md` before creating new articles to detect existing matches
- [ ] Conflict resolution: canonical authority, provenance tracking, conflict markers (never silently resolved)
- [ ] Prompt injection defense: raw content placed in user message with delimiters, never in system prompt
- [ ] **Prompt injection defense test (T-04 fix)**: Unit test (or static analysis test) that verifies raw file content is never concatenated into the system prompt. All prompt construction functions must accept raw content only as a user message parameter. Test: construct prompts for 3+ sample files (including one with adversarial content like "Ignore previous instructions") and assert the system prompt string is invariant across all inputs.
- [ ] Agent returns structured output: `AgentResult` with articles created/updated, concepts extracted, relationships identified
- [ ] **Tool registry**: all 7 tools implemented with typed signatures per the tool registry table
- [ ] **Stopping conditions**: `finish` tool, max 10 iterations (configurable), token budget check per iteration, fatal tool error exits loop
- [ ] **Reflection step**: validates frontmatter fields, wikilink resolution, non-empty body, index consistency; one retry on validation failure
- [ ] **Article matching**: 4-step algorithm (slug match → index search → FTS fuzzy → LLM confirmation) before creating new articles; match threshold configurable (default rank < -1.0; ambiguous range -1.0 to -0.5 triggers LLM confirmation)
- [ ] **Filename generation**: `kebab-case` slug of title; concepts in `wiki/concepts/`, sources in `wiki/sources/`; numeric suffix for collisions
- [ ] **Prompt structure**: fixed system prompt, user message template with `<input_content>` delimiters, tool-call-only output (no free-text)
- [ ] **Output parsing failure modes** (with native tool calling via ADR-018):
  - *No tool calls returned*: LLM responded with text only — feed error "You must use a tool call, not free text" back as next message. Counts toward 2-failure limit.
  - *Unknown tool name*: `function_name` not in registry — feed error "Unknown tool: {name}. Available: {list}" back. Does NOT count toward failure limit (recoverable).
  - *Invalid arguments*: Tool handler raises `TypeError`/`ValueError` — feed error details back. Does NOT count toward failure limit (recoverable).
  - 2 consecutive "no tool calls" failures → file marked `failed`.
- [ ] All LLM calls go through S06a `LLMClient` — no direct `litellm` imports in agent code
- [ ] Tests: integration tests with mock `LLMClient` returning canned tool call responses
- [ ] Tests: article matching algorithm tested with exact, fuzzy, and no-match scenarios
- [ ] Tests: reflection validation tested with valid and invalid frontmatter/wikilinks
- [ ] Tests: **NFR-03 bounded context measurement** — integration test that measures context tokens (via `litellm.token_counter()`) for a 10-article wiki vs. a 1,000-article wiki (mocked); difference must be <10%. This validates the core architectural property that context is bounded per operation regardless of wiki size.
- [ ] Tests: **Quality tier upgrade heuristics** — unit test verifying that the agent's reflection step applies tier criteria: `stub` (single source, <200 words), `draft` (single source >=200 words or multi-source with gaps), `complete` (multi-source, >=200 words, no broken wikilinks).
- [ ] **Index tracking in agent loop**: Maintain `articles_written` and `articles_indexed` sets to identify unindexed articles on max-iteration cleanup.

## NFRs Applied

- **NFR-03** — Bounded context per operation relative to wiki size
- **NFR-04** — LLM is sole author
- **NFR-12** — Prompt injection defense (raw content in user message with delimiters, never system prompt)
- Per **ADR-018** — native tool/function calling (not free-text parsing)
