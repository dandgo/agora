# ADR-018: Agent Tool-Call-Only Output

**Status**: Accepted
**Date**: 2026-04-04
**Findings**: L-09

## Context

LLM agents can communicate via free-text responses, tool/function calls, or a mix of both. Free-text parsing is fragile (regex-based extraction, format drift). Tool calling provides structured, typed output that is machine-parseable by design.

## Decision

The ReAct agent exclusively uses tool/function calls for all actions. It does NOT produce free-text responses that are parsed for actions. Each agent turn is one or more tool calls, followed by observation of results, followed by more tool calls or `finish`.

Any text content the LLM produces alongside tool calls is logged as reasoning but not parsed for actions.

## Consequences

- **Requires tool-calling support**: The LLM provider must support tool/function calling. This excludes some providers (older Ollama models, some local models without tool-call support).
- **Structured output**: All agent actions are typed and validated. No regex parsing, no format drift.
- **Simpler implementation**: Tool execution is a dispatch table, not a text parser.
- **Provider compatibility**: Claude, GPT-4, Gemini, and most modern models support tool calling. LM Studio and newer Ollama models also support it via litellm.
- **Fallback**: If a model does not support tool calling, it cannot be used as the primary agent model. It may still be used for task-specific overrides (lint, search) that don't require the full tool registry.
