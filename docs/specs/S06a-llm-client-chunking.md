# S06a — LLM Client & Chunking Engine

## Summary

Implement the LLM client wrapper around `litellm` and the chunking engine that splits large documents for processing within model context windows. This is a foundational module consumed by S06 (ReAct Agent), S12 (Q&A), S13 (Lint), and S18 (Wiki Language). It owns all direct LLM communication, context window management, and document splitting strategies.

Extracted from S06 to reduce scope and enable independent testing of LLM integration and chunking logic.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-07 | Dynamic chunk sizing relative to model context window | Must |

## Depends On

- **S01** — config for LLM provider, model, API key, context window override
- **S03** — `ConversionResult` type used by `select_strategy()`
- **S01** — `agora.errors` module provides `ErrorClassification` enum and exception hierarchy (`AgoraError`, `TransientError`, `PermanentError`)

## Design References

- **Context-Aware Chunking**: `docs/requirements.md` — Context-Aware Chunking section (formula, strategies)
- **Tech Stack**: `docs/requirements.md` — `litellm` for LLM routing

## Architecture

### LLM Client

A thin wrapper around `litellm.completion()` that handles model selection, fallback strategy, configuration, context window resolution, and response normalization.

```python
class LLMClient:
    """Single entry point for all LLM calls in Agora."""

    def __init__(self, config: LLMConfig): ...

    def complete(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        temperature: float = 0.0,
        task: str | None = None,  # For task-specific model overrides
    ) -> LLMResponse:
        """Passes config.llm.timeout_seconds to litellm.completion(timeout=...).
        Raises: TransientError, PermanentError (from agora.errors).
        All litellm exceptions are caught and wrapped — callers never see
        raw litellm types."""
        ...

    def complete_vision(
        self,
        image_path: Path,
        prompt: str,
    ) -> LLMResponse: ...

    @property
    def context_window(self) -> int: ...

    @property
    def model_id(self) -> str: ...
```

**Model selection strategy:**

1. **Task-specific override**: If `task` parameter provided (e.g., `task="lint"`), check `config.tasks.<task>.model`. If set, use that model.
2. **Primary model**: Otherwise, use `config.llm.model`.
3. **Fallback on permanent error**: If the primary (or task-specific) model fails with a permanent error (`AuthenticationError`, `BadRequestError`, `NotFoundError`), try the next model in `config.llm.fallback_models`.
4. **All models exhausted**: If all models in the fallback list fail, raise the original error (propagate to S09 error handler).

**Vision model selection**:
- Use `config.llm.vision_model` if set
- Fall back to primary `config.llm.model` if not set
- No fallback list for vision (assume if vision model is configured, it works)

**Context window resolution chain** (checked once at init):

1. Query `litellm.get_model_info(model)["max_input_tokens"]`
2. If unavailable or raises, use `config.llm.context_window_override`
3. If not set, fall back to **8,192 tokens**

**Response and tool call types:**

```python
@dataclass(slots=True)
class ToolCall:
    id: str                       # unique ID from the LLM response
    function_name: str            # name of the tool to invoke
    arguments: dict[str, Any]     # parsed arguments for the tool

@dataclass(slots=True)
class LLMResponse:
    content: str | None           # text content (if any)
    tool_calls: list[ToolCall]    # tool/function calls (if any)
    tokens_input: int             # actual input tokens used
    tokens_output: int            # actual output tokens used
    model: str                    # model ID that responded
    cost_usd: float               # estimated cost via litellm.completion_cost()
```

**P-06 note**: `slots=True` on `ToolCall` and `LLMResponse` prevents adding attributes at runtime (no monkey-patching). This is the correct trade-off for high-frequency response objects. Test fixtures should construct instances normally via the constructor, not via dynamic attribute assignment.

**Dispatch contract:** S06 receives `LLMResponse.tool_calls`, iterates each `ToolCall`, looks up `function_name` in the tool registry, calls the handler with `arguments`, and feeds the result back as the next assistant message. Unknown `function_name` values are logged as errors and count toward the failure limit.

**Vision support**: `complete_vision()` uses the model configured in `config.llm.vision_model` (falls back to `config.llm.model`). It encodes the image as base64 and sends it as a content block per the litellm multimodal API.

**Cost estimation**: uses `litellm.completion_cost()` post-call for actual cost. Local models (Ollama, LM Studio) return `0.0`. Pre-call estimation uses input token count only (output is unknowable a priori) — this is the conservative estimate used by S10 budget guards.

**Local model limitation:** Since local models (Ollama, LM Studio) return `$0.0` for cost, USD-based budget guards (`daily_max_usd`, `session_max_usd`) are ineffective. Token-based daily/session caps (`daily_max_tokens`, `session_max_tokens`) provide guardrails for local model users. S10 enforces both USD and token caps.

**Error classification**: the client catches `litellm` exceptions and classifies them for S09:

| Exception | Classification | Behavior |
|-----------|---------------|----------|
| `RateLimitError` | Transient | Retry with backoff |
| `ServiceUnavailableError` | Transient | Retry with backoff |
| `Timeout` | Transient | Retry with backoff |
| `APIConnectionError` | Transient | Retry with backoff |
| `AuthenticationError` | Permanent | Fail immediately |
| `BadRequestError` | Permanent | Fail immediately |
| `NotFoundError` (model) | Permanent | Fail immediately |
| `ContextWindowExceededError` | Permanent | Re-chunk and retry (see chunking) |
| All other exceptions | Permanent | Fail immediately, log full traceback |

**Error taxonomy:** The transient/permanent classification above uses a shared `ErrorClassification` enum defined in `agora.errors` (built as part of S01, Phase 0). S06a classifies and tags `litellm` exceptions; S09 provides the retry logic and dead-letter handling. This avoids a circular dependency between S06a and S09.

### Chunking Engine

The chunking engine splits documents that exceed the available context window. It is a pure function layer — no LLM calls, no side effects.

**Token budget components** (concrete values):

| Component | Size | How Computed |
|-----------|------|-------------|
| `context_window` | Model-dependent | Resolved by LLM client (see above) |
| `system_prompt` | ~300 tokens | Measured once at startup from the fixed system prompt (S06) via `litellm.token_counter()` |
| `index_overhead` | ~500 tokens (bounded) | Measured from `_index.md` + `_categories.md` content. Capped at 2,000 tokens — if indexes exceed this, load only the category-level index, not per-category listings. |
| `output_reserve` | 25% of context window | Reserved for the model's response (tool calls, reasoning) |
| `available_tokens` | Computed | `context_window - system_prompt - index_overhead - output_reserve` |
| `chunk_size` | 60% of available | `available_tokens × 0.6` — remaining 40% reserved for related articles and cross-reference context |

**Strategy selection** — deterministic, based on document characteristics:

```python
def select_strategy(doc: ConversionResult, chunk_size: int) -> Strategy:
    token_count = count_tokens(doc.content)

    if token_count <= chunk_size:
        return Strategy.SINGLE_PASS      # fits in one chunk, no splitting needed

    if has_heading_structure(doc.content, min_depth=2):
        return Strategy.HIERARCHICAL     # structured doc → recursive summarization

    return Strategy.MAP_REDUCE           # flat/unstructured large doc → parallel chunks
```

| Strategy | When Selected | Algorithm |
|----------|--------------|-----------|
| **Single-pass** | `token_count <= chunk_size` | No splitting. Send entire document to agent. |
| **Context-aware chunking** | Always applied within other strategies | Split on paragraph boundaries, respecting heading hierarchy. Never break mid-sentence. Each chunk includes a header with document title and chunk position (`[chunk 3/7]`). |
| **Map-reduce** | `token_count > chunk_size` AND no heading structure (depth < 2) | Split into chunks of `chunk_size`. Process each chunk independently through the agent. **Aggregation pass**: receives only article summaries (title, slug, one-line description) from each chunk — not full article text. The agent reviews summaries, merges duplicates by slug, and produces the final `AgentResult`. If summaries exceed `chunk_size`, apply recursive summarization. Total iterations: N chunks + 1 aggregation. |
| **Hierarchical summarization** | `token_count > chunk_size` AND has heading structure (depth >= 2) | Split by top-level headings. Summarize each section independently (one LLM call per section producing a summary paragraph). **Synthesis pass**: receives all section summaries (not full section content) for final article generation. If summaries exceed `chunk_size`, apply recursive summarization. Preserves document structure. Total iterations: N sections + 1 synthesis. |

**Chunk boundary rules:**
1. Never split mid-sentence (find nearest sentence boundary: `.`, `!`, `?` followed by whitespace)
2. Prefer splitting at paragraph boundaries (double newline)
3. Prefer splitting at heading boundaries (`# `, `## `, etc.)
4. Each chunk includes overlap of the last 100 tokens from the previous chunk for continuity
5. Each chunk is prefixed with: `[Document: {title}, Chunk {n}/{total}]`

**Re-chunk depth limit:** If a `ContextWindowExceededError` occurs during processing, the chunking engine re-chunks with a smaller `chunk_size` (halved). Maximum re-chunk depth: **2**. If re-chunking at depth 2 still triggers `ContextWindowExceededError`, the file is classified as a permanent error (too large or too complex for the current model's context window).

**`has_heading_structure()`**: returns `True` if the document has at least 3 headings at depth >= 2 (`##` or deeper). This is a simple regex count, not an LLM call.

### Token Counting

All token counting uses `litellm.token_counter(model, text)` for accuracy per model tokenizer. This is a local operation (no API call).

## Acceptance Criteria

- [ ] `LLMClient` class wraps `litellm.completion()` with typed `LLMResponse` return
- [ ] **Model selection**: `complete()` accepts optional `task` parameter; resolves to model via task override or primary model (S01)
- [ ] **Fallback strategy**: On permanent error, try next model in `config.llm.fallback_models`; if all fail, raise original error
- [ ] **Task-specific overrides**: `config.tasks.<task>.model` respected (lint, search, ask, etc.); falls back to primary if not set
- [ ] **Vision model routing**: `complete_vision()` uses `config.llm.vision_model`; falls back to primary model if not set
- [ ] Context window resolution: `litellm.get_model_info()` → `context_window_override` → 8,192 fallback
- [ ] Vision support via `complete_vision()` using `llm.vision_model` config with fallback to `llm.model`
- [ ] Cost estimation: `litellm.completion_cost()` post-call; input-only estimate pre-call; local models return $0
- [ ] **LLM call timeout**: `config.llm.timeout_seconds` (default: 120) passed to `litellm.completion(timeout=...)`. Prevents permanent hangs when a provider is unresponsive.
- [ ] Error classification: all `litellm` exceptions mapped to transient/permanent per the table above
- [ ] `ContextWindowExceededError` triggers re-chunking (not immediate failure)
- [ ] Token budget components computed with concrete values: system_prompt measured, index_overhead capped at 2,000 tokens, output_reserve = 25% of context window
- [ ] Strategy selection: single-pass / map-reduce / hierarchical based on token count and heading structure
- [ ] Map-reduce: chunks processed independently, results aggregated with deduplication, final consistency pass
- [ ] Hierarchical: split by top-level headings, section summaries fed into synthesis pass
- [ ] Chunk boundaries: never mid-sentence, prefer paragraph/heading breaks, 100-token overlap
- [ ] All token counting uses `litellm.token_counter()` for model-specific accuracy
- [ ] Tests: unit tests for context window resolution chain (all 3 fallback levels)
- [ ] Tests: unit tests for strategy selection (single-pass, map-reduce, hierarchical triggers)
- [ ] Tests: unit tests for chunk boundary splitting (sentence, paragraph, heading boundaries)
- [ ] Tests: unit tests for error classification (each litellm exception type)
- [ ] Tests: integration test with mock litellm for complete/complete_vision round-trip
- [ ] Tests: unit tests for model selection (task-specific override, primary fallback)
- [ ] Tests: unit tests for fallback strategy (simulate permanent errors, verify next model tried)
- [ ] Tests: unit tests for vision model routing (explicit model, fallback to primary)

## NFRs Applied

- **NFR-11** — Context window fallback chain
- **NFR-13** — Token budget guardrails (budget components defined here, enforcement in S10)
- Per **ADR-001** — LLM client split from agent
- Per **ADR-009** — model fallback strategy
