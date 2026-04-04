# S18 — Wiki Language Translation

## Summary

Implement configurable wiki language — the agent translates source material into the configured language during ingestion. Controlled by `wiki.language` config (default: `en`).

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-27 | Configurable wiki language — agent translates source material | Should |

## Depends On

- **S01** — config for `wiki.language`
- **S06** — agent prompts need language instruction

## Design References

- **Configuration**: `docs/requirements.md` — `wiki.language` setting

## Acceptance Criteria

- [ ] `wiki.language` config setting (default: `en`)
- [ ] Agent system prompt includes language instruction when language is set
- [ ] Source material in any language is translated to target language during ingestion
- [ ] Article frontmatter, index, and categories all written in target language
- [ ] No translation when source language matches target language
- [ ] Tests: integration test with mock LLM verifying language instruction is included in prompt

## NFRs Applied

None beyond general testing (FR-18).
