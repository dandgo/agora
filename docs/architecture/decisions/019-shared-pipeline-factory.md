# ADR-019: Shared Pipeline Factory Pattern

**Status**: Accepted
**Date**: 2026-04-04
**Findings**: C-01

## Context

Both the daemon (`agora start`) and the CLI command (`agora process <file>`) need to instantiate the same processing pipeline: format conversion (S03) → chunking (S06a) → agent (S06) → wiki writer (S07). Without a shared factory, pipeline setup logic would be duplicated between S08's daemon loop and the `process` command.

## Decision

Define a pipeline factory that instantiates and wires all pipeline components:
- `LLMClient` (S06a) with config
- Converter registry (S03) with `LLMClient` injected into `VisionConverter`
- `WikiWriter` (S07) with config
- Agent (S06) with `LLMClient`, `WikiWriter`, and tool registry

Both the daemon and `agora process` use this factory. The daemon additionally wraps it with watchdog integration, signal handling, and the processing loop.

## Consequences

- Single source of truth for pipeline wiring — no divergence between daemon and CLI
- `WikiWriter` protocol (S07) is the abstraction point: `DryRunWriter` (S16) can be substituted via the factory for preview mode
- The factory is the natural place to inject test mocks (mock `LLMClient`, mock `WikiWriter`)
- Agent tool calls (`write_article`, `update_index`) delegate to `WikiWriter` immediately during the ReAct loop, not batched post-loop
