# ADR-009: Model Fallback and Task-Specific Overrides

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-07

## Context

The original design had a single `llm.model` config field with no fallback strategy, no vision model routing, and no way to use cheaper models for less demanding tasks (lint, search).

## Decision

Three-tier model selection:

1. **Task-specific override** (`tasks.<task>.model`): Lint, search, ask can each use a different model. Cheaper models for simpler tasks.
2. **Primary model** (`llm.model`): Default for agent processing.
3. **Fallback list** (`llm.fallback_models`): On permanent error (auth failure, model not found), try next model in list.

Vision model is separate (`llm.vision_model`) with fallback to primary model.

The `LLMClient.complete()` method accepts an optional `task` parameter for routing.

## Consequences

- Cost optimization: lint can use a cheaper model (e.g., Sonnet vs. Opus)
- Resilience: if primary provider is down, fallback to another
- Complexity: model selection logic in LLMClient rather than in each consumer
- Config is richer but all fields are optional with sensible defaults
