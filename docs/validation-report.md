# Spec Validation Report

**Date**: 2026-04-04
**Run by**: validate-specs agent

---

## Summary

| Metric | Count |
|--------|-------|
| Total checklist findings | 42 |
| Resolved | 8 |
| Open (need spec edits) | 2 |
| Wont-fix (not spec issues) | 32 |
| Script checks passing | 10/10 (0 failures) |
| Script warnings remaining | 24 (23 DEP-002 contextual refs + 1 COV-001 deferred NFR) |

---

## Fixes Applied

| Finding | What Changed | File(s) Modified |
|---------|-------------|-----------------|
| CR-01 | Added `retry_after` column to requirements.md `files` table schema | `docs/requirements.md` |
| CR-02 | Applied `@dataclass(slots=True)` to all 12 nested config dataclasses in S01 code block | `docs/specs/S01-project-scaffolding.md` |
| OV-01 | Updated S07 and S17 to reference `agora.util` (S01) as owner of `atomic_write()` | `docs/specs/S07-wiki-structure.md`, `docs/specs/S17-utility-commands.md` |
| OV-03 | Fixed S02 acceptance criteria: `file_articles` populated by S08's orchestrator, not S07 | `docs/specs/S02-sqlite-state.md` |
| TR-01 | Fixed validation script regex; added missing ADR citations to S06, S07, S08, S13, S14 | `scripts/validate_specs.py`, 5 spec files |
| TR-02 | Resolved by script regex fix | `scripts/validate_specs.py` |
| AR-10 | Already covered by existing spec text | No change needed |
| CL-07 | Already covered by existing spec text | No change needed |

---

## Open Items (need spec edits)

| ID | Title | Action |
|----|-------|--------|
| AR-01 | No FTS DELETE for retraction/archive | Add `DELETE FROM search_fts WHERE article_path = ?` to S14 and S15 acceptance criteria |
| AR-07 | ReChunkRequired fate of prior wiki writes | Document in S08 that prior chunk writes remain on disk and are overwritten by idempotent reprocessing |

---

## Script Results

```
10 checks | 0 failure(s) | 24 warning(s)

PASS: STRUCT-001, DEP-001, REF-001, ADR-001, SCHEMA-001, EXIT-001, OWN-001, XREF-001
WARN: DEP-002 (23 contextual refs), COV-001 (NFR-15 deferred)
```
