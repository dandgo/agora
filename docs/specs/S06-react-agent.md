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
- [ ] Agent returns structured output: list of articles created/updated, concepts extracted, relationships identified
- [ ] Tests: integration tests with mock LLM returning canned responses

## NFRs Applied

- **NFR-03** — O(1) context per operation relative to wiki size
- **NFR-04** — LLM is sole author
- **NFR-11** — Context window fallback chain
- **NFR-12** — Prompt injection defense
