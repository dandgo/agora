# S01 — Project Scaffolding & Config

## Summary

Establish the foundational project structure: layered configuration system (CLI flags > project > user defaults), `agora init` command that scaffolds directories and default config, and the CLI entry point with argument parsing. This is the first ticket — everything else depends on it.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-14 | Layered config: `~/.agora/settings.json` + project-level | Must |
| FR-15 | `agora init` scaffolds directory structure and default config | Must |

## Depends On

None — this is the root of the dependency graph.

## Design References

- **Configuration**: `docs/requirements.md` — Configuration section (layered precedence, full JSON schema)
- **CLI Commands**: `docs/requirements.md` — CLI Commands section (`agora init`)
- **Directory structure**: `docs/requirements.md` — Knowledge Store section (`wiki/`, `raw/`)
- **LLM configuration**: model selection, fallback strategy, task-specific overrides (S06a)

## Architecture

### Configuration Structure

Configuration is stored as JSON at two levels:
- **User level**: `~/.agora/settings.json` (applies to all projects)
- **Project level**: `.agora/settings.json` in the project root (overrides user config)

**Precedence**: CLI flag > project config > user config > compiled defaults

**Compiled defaults** are built-in (no config file needed):
```json
{
  "processing": {
    "max_file_size_mb": 50,
    "max_agent_iterations": 10
  },
  "llm": {
    "model": "claude-opus-4-6",
    "vision_model": null,
    "fallback_models": ["claude-opus-4-6", "claude-sonnet-4-6"],
    "context_window_override": null,
    "temperature": 0.0
  },
  "tasks": {
    "lint": {
      "model": "claude-sonnet-4-6"
    },
    "search": {
      "model": "claude-sonnet-4-6"
    }
  },
  "wiki": {
    "path": "wiki"
  },
  "raw": {
    "path": "raw"
  },
  "categories": {
    "seed": ["Concepts", "Sources", "People"]
  }
}
```

### LLM Configuration

**Primary model** (`llm.model`): The default LLM for ReAct agent processing. Examples: `claude-opus-4-6`, `gpt-4-turbo`, `ollama/llama2`.

**Vision model** (`llm.vision_model`): Optional. For Tier 3 image conversion (S03). If not set, falls back to primary `llm.model`.

**Fallback models** (`llm.fallback_models`): List of models to try if the primary fails. Order matters: first model is tried first. When a model fails with a permanent error (authentication, model not found), the next model in the list is tried. If all models fail, the file is marked as failed.

Example fallback strategy for cost optimization:
```json
"fallback_models": [
  "claude-sonnet-4-6",    // Try cheaper model first
  "claude-opus-4-6"       // Fall back to more capable model if sonnet fails
]
```

**Task-specific overrides** (`tasks.<task>.model`): For specific operations (lint, search, ask), use a different model. Useful for cost optimization or capability matching. If not set, uses `llm.model`.

Example:
```json
"tasks": {
  "lint": {
    "model": "claude-sonnet-4-6"  // Lint doesn't need full Opus
  },
  "ask": {
    "model": "claude-opus-4-6"    // Q&A benefits from best model
  }
}
```

**Context window override** (`llm.context_window_override`): If the LLM's reported context window is incorrect, override it here (in tokens). S06a uses this during chunking calculation.

### Config Loading and Validation

1. **Default config** loaded from compiled defaults (schema above)
2. **User config** (`~/.agora/settings.json`) merged (overrides defaults)
3. **Project config** (`.agora/settings.json`) merged (overrides user config)
4. **CLI flags** override all (not detailed here, but precedence established)
5. **Validation**: All required top-level keys present (config is strict, not permissive)

**Missing files are silently skipped** — if `~/.agora/settings.json` doesn't exist, no error; use user defaults.

### agora init

`agora init` scaffolds a new project:

1. Create directories: `raw/`, `wiki/`, `.agora/`
2. Write `.agora/settings.json` with defaults (merged with any existing config)
3. Write `.agora/daemon.log` (empty, for future logging)
4. **Idempotency**: Running `agora init` twice is safe. Existing config is not overwritten unless explicitly merged.

## Acceptance Criteria

- [ ] `agora init` creates `raw/`, `wiki/`, `.agora/` directories
- [ ] `agora init` writes default `.agora/settings.json` with all keys (including LLM config)
- [ ] **LLM config**: `llm.model` (primary), `llm.vision_model` (vision, optional), `llm.fallback_models` (list), `llm.context_window_override` (optional)
- [ ] **Task-specific overrides**: `tasks.<task_name>.model` for lint, search, ask (optional, falls back to `llm.model`)
- [ ] **Fallback strategy**: If primary model fails with permanent error, try next in `fallback_models` list
- [ ] **Vision model routing**: S03 uses `llm.vision_model`; if not set, falls back to `llm.model`
- [ ] Config loader resolves: CLI flags > `.agora/settings.json` > `~/.agora/settings.json` > compiled defaults
- [ ] Missing config files are silently skipped (not errors)
- [ ] `agora init` is idempotent — running twice doesn't overwrite existing config (merge only)
- [ ] CLI entry point (`agora`) parses subcommands and routes to handlers
- [ ] Config validation: all required top-level keys present; unknown keys are rejected
- [ ] Compiled defaults include all keys (users override only what they need)
- [ ] Tests: unit tests for config layering, precedence, missing files, and init idempotency
- [ ] Tests: unit tests for LLM config loading (primary, vision, fallback, task-specific)
- [ ] Tests: unit tests for fallback model resolution (simulate API failures)

## NFRs Applied

- **NFR-07** — Single-user only (no multi-user config concerns)
