# S20 — Sidecar Metadata

## Summary

Implement optional `.meta.yaml` sidecar files for raw inputs. These provide hints to the agent (source URL, priority, related topics, notes) without modifying the raw file itself.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-32 | Optional sidecar `.meta.yaml` for raw file metadata | Could |

## Depends On

- **S06** — agent consumes sidecar data during ingestion
- **S03** — format conversion pipeline (sidecar loaded alongside raw file)

## Design References

- **Sidecar Metadata**: `docs/requirements.md` — Sidecar Metadata section (schema, all fields optional)

## Acceptance Criteria

- [ ] Detect `raw/<filename>.meta.yaml` alongside raw files
- [ ] Parse YAML with fields: `source_url`, `source_type`, `priority`, `relates_to`, `notes`
- [ ] All fields optional — absent sidecar means agent infers everything from content
- [ ] **Loading point**: Sidecar loaded during format conversion step (S03), before agent. Sidecar data merged into `ConversionResult.metadata` dict and passed to agent as part of the user message template (S06).
- [ ] Sidecar data passed to agent as additional context during ingestion
- [ ] `source_url` flows into article frontmatter `sources` field
- [ ] `priority` influences processing order (high before normal before low)
- [ ] `relates_to` hints used by agent for wikilink discovery
- [ ] Invalid YAML logged as warning, processing continues without sidecar
- [ ] Tests: unit tests for YAML parsing, integration test for sidecar → article flow

## NFRs Applied

None beyond general testing (FR-18).
