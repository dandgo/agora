# ADR-011: Typed Config with Dataclasses

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-28

## Context

Without a typed config model, configuration access is raw dict lookups (`config["llm"]["model"]`) which are typo-prone and have no IDE support.

## Decision

Use Python `dataclasses` for the config hierarchy (`AgoraConfig`, `LLMConfig`, `ProcessingConfig`, `TaskConfig`). All config access goes through typed attributes.

**Why dataclasses over pydantic:** No additional dependency. Dataclasses provide type safety and IDE autocomplete. Validation is explicit via a `validate()` method. If pydantic becomes a dependency for other reasons, it can replace dataclasses.

## Consequences

- Type-safe config access with IDE autocomplete
- No additional dependency (dataclasses are stdlib since Python 3.7)
- Validation is explicit rather than pydantic's implicit `__init__` validation
- Slightly more boilerplate than pydantic for complex validation rules
