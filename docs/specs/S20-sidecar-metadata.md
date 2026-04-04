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
- **S08** — daemon lifecycle (S20's `priority` field requires S08's queue to sort by priority)

## Design References

- **Sidecar Metadata**: `docs/requirements.md` — Sidecar Metadata section (schema, all fields optional)

## Acceptance Criteria

- [ ] Detect `raw/<filename>.meta.yaml` alongside raw files
- [ ] Parse YAML with fields: `source_url`, `source_type`, `priority`, `relates_to`, `notes`
- [ ] All fields optional — absent sidecar means agent infers everything from content
- [ ] **Loading point**: Sidecar loaded by S03's sidecar metadata hook (see S03 Sidecar Metadata Hook section). S03 checks for `<filename>.meta.yaml`, parses it, and merges fields into `ConversionResult.metadata`. This data is then passed to the agent as part of the user message template (S06). S20 defines the schema and field semantics; S03 handles the loading mechanics.
- [ ] Sidecar data passed to agent as additional context during ingestion
- [ ] `source_url` flows into article frontmatter `sources` field
- [ ] `priority` influences processing order (high before normal before low). S08's processing queue sorts by priority first, then FIFO by mtime within the same priority level. Default priority is `normal` when no sidecar is present.
- [ ] `relates_to` hints used by agent for wikilink discovery
- [ ] Invalid YAML logged as warning, processing continues without sidecar
- [ ] **Sidecar field validation**: After S03 merges sidecar fields into `ConversionMetadata`, S20 validates field values before they reach the agent (S06) or S08's queue:
  - `priority`: must be one of `"high"`, `"normal"`, `"low"`. Invalid values logged as warning and defaulted to `"normal"`.
  - `source_type`: must be a non-empty string if present. No enum restriction in v1.
  - `relates_to`: must be a list of strings if present. Non-list values logged as warning and ignored.
  - `source_url`: must be a non-empty string if present. No URL format validation in v1.
  - Validation happens in S03's sidecar loading hook (after YAML parse, before merge into `ConversionMetadata`). This keeps validation close to the data source.
- [ ] **S08 queue modification**: When S20 is integrated, S08's processing queue sorts by `priority` (high > normal > low) first, then FIFO by mtime within the same priority level. This requires adding priority-aware sorting to S08's `DebouncedQueue.drain_ready()` output.
- [ ] Tests: unit tests for YAML parsing, integration test for sidecar → article flow

## NFRs Applied

None beyond general testing (FR-18).
