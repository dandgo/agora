# ADR-001: Split LLM Client from ReAct Agent

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: C-05, M-03, M-04

## Context

The original S06 spec covered the ReAct agent loop, LLM client wrapper, three chunking strategies, conflict resolution, and prompt injection defense — realistically 3-4 implementation units in a single spec. This was the highest-risk spec in the project and the most likely to cause implementation delays.

## Decision

Split S06 into two specs:
- **S06** — ReAct Agent Orchestration: agent loop, tool definitions, prompt structure, article matching, output contract
- **S06a** — LLM Client & Chunking Engine: litellm wrapper, context window resolution, chunking strategies, token counting

All LLM communication goes through S06a's `LLMClient`. S06 has no direct `litellm` imports.

## Consequences

- Each spec is independently testable with clear boundaries
- S06a can be built and validated before the agent logic
- Other consumers (S12 Q&A, S13 Lint, S18 Wiki Language) depend on S06a, not the full agent
- Slight indirection cost: agent calls go through the client wrapper rather than directly to litellm
