# Spec Validation Report

**Date**: 2026-04-04
**Reviewers**: docs-reader, agent-cli-expert, project-manager, python-expert, software-architect

---

## Executive Summary

- **Total findings**: 48 (2 critical, 16 major, 30 minor)
- **Specs needing immediate attention**: S09 (retry_after schema gap), S01 (slots + error hierarchy), S07 (WikiWriter protocol + FTS lifecycle), S08 (dependency ordering + concurrent safety)
- **Key risks**: (1) FTS index has no DELETE mechanism — retraction and archive leave stale search entries; (2) retry_after column missing from requirements.md schema; (3) S08/S09 circular dependency blocks the stated build sequence; (4) WikiWriter protocol mixes public and internal methods

---

## Critical Findings

### CR-01: `retry_after` column missing from `requirements.md` `files` table schema
- **Status**: OPEN
- **Source**: agent-cli-expert (5.1), software-architect (4.1)
- **Specs**: S09, S02, `requirements.md`
- **Detail**: S09 specifies `retry_after` timestamp for backoff scheduling. S02 defines the column (line 139). S08's main loop skips files whose `retry_after` is in the future. But `requirements.md` (lines 349-361) does not include `retry_after` in the `files` table schema. Additionally, S08's catch-up scan does not clear `retry_after` when re-queuing failed files, and S02's state machine diagram omits the `failed -> pending` transition.
- **Impact**: Schema inconsistency between authoritative documents; catch-up scan may skip files still under backoff.
- **Recommendation**: (1) Add `retry_after TEXT` to the `files` table in `requirements.md`. (2) Specify that catch-up scan sets `retry_after = NULL` when re-queuing. (3) Add `failed -> pending` to S02's state machine diagram.

### CR-02: `slots=True` not applied to nested config dataclasses in code blocks
- **Status**: OPEN
- **Source**: python-expert (X01)
- **Spec**: S01 (lines 227-309 vs. line 314)
- **Detail**: `AgoraConfig` uses `@dataclass(slots=True)` but the code blocks for nested dataclasses (`LLMConfig`, `ProcessingConfig`, etc.) do not include `slots=True`. A prose note (line 314) mentions it but is easily missed by implementers copying code blocks.
- **Impact**: Copy-paste implementation defeats stated performance goal; mixed slot/non-slot composition can cause `TypeError` if inheritance is later introduced.
- **Recommendation**: Update all nested config dataclass code blocks to include `@dataclass(slots=True)`.

---

## Overlap & Scope Issues

### OV-01: `atomic_write()` ownership ambiguity between S01 and S07
- **Status**: OPEN
- **Source**: docs-reader (5.4.1), project-manager (M-01), python-expert (X03), software-architect (1.1)
- **Specs**: S01, S07, S17, ADR-007
- **Detail**: S01 defines `atomic_write()` in `agora.util`. S07's NFR section claims "S07 provides `atomic_write()` as a shared utility." ADR-007 also attributes it to S07. S17 references "S07's `atomic_write`". The specs CLAUDE.md correctly says S01 owns it.
- **Recommendation**: (1) Remove ownership claim from S07's NFR section. (2) Update ADR-007 to reference `agora.util` (S01). (3) Change S17 reference to `agora.util.atomic_write()`.

### OV-02: FTS ownership split across S02, S07, S11 with coupling issues
- **Status**: OPEN
- **Source**: project-manager (M-02), software-architect (1.3, 6.1)
- **Specs**: S02, S07, S11
- **Detail**: S02 creates `search_fts` table and provides `query_fts()`. S07 populates it via `update_fts()`. S11 provides `--reindex` calling S07's `update_fts()`. This creates a function-level dependency from S11 to S07's implementation class. Additionally, `update_fts()` takes `str` for tags/categories but frontmatter defines `list[str]` — no serialization contract specified.
- **Recommendation**: (1) Extract FTS population into a standalone function in S02. (2) Specify join strategy for `list[str]` → `str` (space-delimited for FTS5 tokenizer compatibility).

### OV-03: `file_articles` table population ownership contradiction
- **Status**: OPEN
- **Source**: project-manager (m-03), software-architect (1.4)
- **Specs**: S02 (line 309), S07 (line 168), S08 (lines 213-227)
- **Detail**: S02 says "Populated by S07 on article write." S07 and S08 both say "S08's orchestrator (not WikiWriter) populates it."
- **Recommendation**: Fix S02 line 309 to: "Populated by S08 orchestrator after agent execution."

### OV-04: S14 declares dependency on S06 but only uses S06a
- **Status**: OPEN
- **Source**: docs-reader (5.4.2), project-manager (C-01), software-architect (1.6)
- **Specs**: S14 (lines 18, 29)
- **Detail**: S14's "Depends On" lists S06, but acceptance criteria explicitly state "S06's agent loop is not invoked." S14 uses only S06a's `LLMClient`.
- **Recommendation**: Change S14's dependency from S06 to S06a.

### OV-05: S03 dependency on S02 is indirect
- **Status**: OPEN
- **Source**: project-manager (m-02)
- **Specs**: S03 (line 18)
- **Detail**: S03 lists S02 as a dependency "for recording conversion failures," but S03 produces `ConversionResult` objects — S08 translates failures into SQLite updates.
- **Recommendation**: Clarify that S03's dependency on S02 is indirect (via S08's pipeline orchestration).

---

## Architecture Issues

### AR-01: No FTS DELETE mechanism — retraction and archive leave stale entries
- **Status**: OPEN
- **Source**: software-architect (2.2, 6.1)
- **Specs**: S02, S07, S14, S15
- **Detail**: No spec defines a mechanism to DELETE rows from `search_fts`. When articles are archived (S15), retracted/demoted (S14), or renamed, old FTS entries persist. Archived articles remain searchable, returning results pointing to non-existent paths.
- **Recommendation**: Add `delete_fts(article_path: Path)` to the `WikiWriter` protocol. Require S14 and S15 to call it when modifying or removing articles.

### AR-02: `WikiWriter` Protocol mixes public and internal methods
- **Status**: OPEN
- **Source**: python-expert (P01)
- **Spec**: S07 (lines 112-118)
- **Detail**: The protocol exposes `write_article`, `update_index`, `update_categories`, `update_backlinks`, `update_fts`. Only `write_article` and `update_index` are called externally (by S06 tools). The rest are internal. This forces `DryRunWriter` (S16) and any future writer to implement internal-only methods.
- **Recommendation**: Split into a public `WikiWriter` protocol (consumed by S06) with only `write_article` and `update_index`, and keep internal methods as concrete implementation details on `FileSystemWikiWriter`.

### AR-03: `Pipeline.process_file()` return type cannot signal per-file budget rejection
- **Status**: OPEN
- **Source**: software-architect (1.5)
- **Specs**: S08 (line 249), S09 (lines 83-86)
- **Detail**: Path 3 budget rejection marks file `failed` without raising an exception, but `Pipeline.process_file()` returns `AgentResult` with no field to indicate rejection. The caller cannot distinguish budget rejection from success.
- **Recommendation**: Either add `rejected: bool` field to `AgentResult`, define a `FileRejectedError`, or return `AgentResult | None` where `None` means rejected.

### AR-04: S08/S09 circular dependency blocks sequential build
- **Status**: OPEN
- **Source**: project-manager (M-03)
- **Specs**: S08, S09
- **Detail**: S08's pipeline references S09 for error handling. S09 depends on S08 for daemon integration. The sequential `S08 -> S09` build order requires stubbing.
- **Recommendation**: Split S09 into two tiers: (1) error classification and retry logic (pure functions, buildable alongside S08), (2) daemon integration (dead-letter, health checks, depends on S08).

### AR-05: S10 integration requires S06 + S08, not just S01/S02
- **Status**: OPEN
- **Source**: project-manager (M-04)
- **Specs**: S10, CLAUDE.md
- **Detail**: CLAUDE.md says S10 "core logic builds after S01/S02" but integration needs S06 (cooperative budget signal) and S08 (pause/resume). Parallel build is overstated.
- **Recommendation**: Document S10 as two phases: (1) core budget logic (S01/S02), (2) pipeline integration (S06+S08).

### AR-06: Phase 3 "start after S07" is overstated for S12
- **Status**: OPEN
- **Source**: project-manager (M-05)
- **Specs**: CLAUDE.md, S12
- **Detail**: S12 (Q&A) depends on S06 + S11. S11 depends on S07. So S12 needs S07 + S11 complete, not just S07.
- **Recommendation**: Refine Phase 3 start criteria per-spec: "S11, S13, S14, S15 after S07. S12 after S11. S16 after S06+S07."

### AR-07: `ReChunkRequired` does not specify fate of prior wiki writes
- **Status**: OPEN
- **Source**: agent-cli-expert (1.3)
- **Specs**: S06 (line 117), S08 (lines 230-231)
- **Detail**: When `ContextWindowExceededError` triggers re-chunking mid-agent-loop, some articles may already be written to disk. The spec does not state whether they are preserved or rolled back.
- **Recommendation**: Specify that prior writes are preserved and the re-run is idempotent via slug matching (per ADR-008).

### AR-08: `agora process --force` can cause logical article conflicts with daemon
- **Status**: OPEN
- **Source**: software-architect (5.4)
- **Spec**: S08 (lines 361-363)
- **Detail**: Atomic conditional update prevents two processes from claiming the same file, but two files can merge into the same wiki article. S04's per-write lock prevents byte-level interleaving but not logical conflicts (stale backlinks, overwritten content).
- **Recommendation**: Document this logical conflict risk in S08's `--force` acceptance criteria as an accepted trade-off.

### AR-09: Bidirectional import dependency between S06 and S07 types
- **Status**: OPEN
- **Source**: software-architect (1.2)
- **Specs**: S06, S07
- **Detail**: `WriteResult`/`IndexEntry` defined in S06, imported by S07. `ArticleFrontmatter`/`SourceEntry`/`ArticleStatus`/`ConfidenceLevel` defined in S07, imported by S06. This creates a circular import risk.
- **Recommendation**: Consider extracting shared types into `agora.types` module.

### AR-10: `wiki/qa/` not in S06's default allowed path prefixes
- **Status**: OPEN
- **Source**: software-architect (6.3)
- **Specs**: S06 (lines 51-53), S12 (line 33)
- **Detail**: S12 requires persisting Q&A answers to `wiki/qa/`, but S06's default path validation only allows `wiki/concepts/` and `wiki/sources/`.
- **Recommendation**: Add `wiki/qa/` to S06's default allowed prefix list.

---

## Python Implementation Issues

### PY-01: `Converter.supported_extensions()` should be class-level, not instance method
- **Status**: OPEN
- **Source**: python-expert (P02)
- **Spec**: S03 (lines 66-68)
- **Detail**: `supported_extensions()` returns a constant `set[str]` — calling it per instance is non-Pythonic for what is effectively a class attribute.
- **Recommendation**: Use `extensions: ClassVar[set[str]]` or `@property`.

### PY-02: `ConversionMetadata.dimensions` typed as `tuple[int,int]` but YAML produces lists
- **Status**: OPEN
- **Source**: python-expert (T02)
- **Spec**: S03 (lines 38-57)
- **Detail**: YAML parsers produce `list[int]`, not `tuple[int,int]`. No coercion step specified.
- **Recommendation**: Use `list[int]` or specify post-parse coercion.

### PY-03: `dacite` pre-processing for `tasks` may produce already-constructed objects
- **Status**: OPEN
- **Source**: python-expert (S01)
- **Spec**: S01 (lines 214-216)
- **Detail**: Pre-processing constructs `TaskConfig` instances before `dacite.from_dict()`, which expects raw dicts.
- **Recommendation**: Handle `tasks` separately from the dacite call, or inject after construction.

### PY-04: Error hierarchy missing `LockTimeoutError`, `StateTransitionError`, `ValidationError`
- **Status**: OPEN
- **Source**: python-expert (E01)
- **Spec**: S01 (lines 36-63)
- **Detail**: S04 uses `filelock.Timeout` which leaks a third-party type. S02 state machine violations and S07 frontmatter validation failures have no typed exceptions.
- **Recommendation**: Add `LockTimeoutError(AgoraError)`, `StateTransitionError(AgoraError)`, `ValidationError(AgoraError)`.

### PY-05: `ReChunkRequired` should not inherit from `AgoraError`
- **Status**: OPEN
- **Source**: python-expert (E02)
- **Spec**: S01 (line 59)
- **Detail**: It is a control flow signal, not an error. A broad `except AgoraError` would catch it incorrectly.
- **Recommendation**: Inherit from `Exception` directly, not `AgoraError`.

### PY-06: `AgentResult` is mutable accumulator and output contract simultaneously
- **Status**: OPEN
- **Source**: python-expert (P05)
- **Spec**: S06 (lines 96-107)
- **Recommendation**: Use `@dataclass(frozen=True)` and build at loop end, or document mutability lifecycle.

### PY-07: `write_article` tool uses bare `dict` instead of `ArticleFrontmatter`
- **Status**: OPEN
- **Source**: python-expert (T03)
- **Spec**: S06 (line 41)
- **Recommendation**: Type as `ArticleFrontmatter` with a coercion/validation note.

### PY-08: `SearchResult.score` name conflicts with FTS5 rank semantics
- **Status**: OPEN
- **Source**: python-expert (T04)
- **Spec**: S06 (line 75)
- **Detail**: FTS5 `bm25()` returns negative values (more negative = better). Field name `score` suggests higher = better.
- **Recommendation**: Rename to `rank` or negate BM25 value at the query helper layer.

### PY-09: `LLMResponse.cost_usd` should allow `None` for local models
- **Status**: OPEN
- **Source**: python-expert (T05)
- **Spec**: S06a (line 98)
- **Recommendation**: Use `float | None` where `None` = unknown/not applicable.

### PY-10: No stated convention for TypedDict vs dataclass usage
- **Status**: OPEN
- **Source**: python-expert (P04)
- **Specs**: S03, S06, S07
- **Recommendation**: Add convention to S01 or CLAUDE.md: `TypedDict` for dict-shaped data serialized to/from JSON/YAML; `@dataclass` for in-memory domain objects.

### PY-11: NFR-03 bounded context integration test under-specified
- **Status**: OPEN
- **Source**: python-expert (TS01)
- **Spec**: S06 (lines 220-221)
- **Recommendation**: Specify programmatic article generator, exact operation being measured, and precise token counting method.

### PY-12: No `PipelineFactory` wiring integration test
- **Status**: OPEN
- **Source**: python-expert (TS02)
- **Spec**: S08
- **Recommendation**: Add integration test verifying component call order through the factory.

---

## Agent & CLI Issues

### CL-01: Exit code 4 overloaded for daemon lifecycle and mutual exclusion
- **Status**: OPEN
- **Source**: agent-cli-expert (2.1), project-manager (m-04)
- **Specs**: S01 (line 410), S08 (line 361)
- **Recommendation**: Either split into two codes or document that the exit message is the disambiguation mechanism.

### CL-02: `--json` flag not specified for `agora ask` and `agora dry-run`
- **Status**: OPEN
- **Source**: agent-cli-expert (2.2)
- **Specs**: S01, S12, S16
- **Recommendation**: Add `--json` to S12 and S16 acceptance criteria.

### CL-03: No bounded shutdown timeout for hung LLM calls
- **Status**: OPEN
- **Source**: agent-cli-expert (3.1)
- **Spec**: S08 (lines 289-290)
- **Detail**: A hung LLM call below litellm's timeout can prevent graceful shutdown indefinitely.
- **Recommendation**: Add daemon-level shutdown timeout (configurable, default: 5 minutes) or document max expected time as `max_retries * timeout_seconds`.

### CL-04: Token truncation fallback chain is fragile
- **Status**: OPEN
- **Source**: agent-cli-expert (1.1)
- **Spec**: S06 (lines 137-138)
- **Detail**: Three-tier fallback (`litellm.encode` → `tiktoken` → character heuristic) with uncertainty about API availability.
- **Recommendation**: Pick one canonical method. Use `tiktoken` (litellm's underlying tokenizer) and drop the character fallback.

### CL-05: Pre-processing budget estimate uses input-only but per-file limit is input+output
- **Status**: OPEN
- **Source**: agent-cli-expert (4.1)
- **Spec**: S10 (lines 31, 54)
- **Recommendation**: Apply a multiplier to pre-processing estimate, or document it as a coarse filter.

### CL-06: Dead-letter file move not atomic with SQLite state update
- **Status**: OPEN
- **Source**: agent-cli-expert (5.2)
- **Spec**: S09 (line 67)
- **Detail**: Crash between file move and SQLite update leaves inconsistent state. Catch-up scan does not handle files missing from disk.
- **Recommendation**: Define operation order (SQLite first, then move) and recovery path for missing-from-disk files.

### CL-07: `agora process --all` described as "all pending" but means "full recompile"
- **Status**: OPEN
- **Source**: agent-cli-expert (6.1)
- **Specs**: S08 (line 366), `requirements.md` (line 222)
- **Recommendation**: S08 should state that `--all` transitions all `done` files to `pending` (ADR-020) then processes them.

### CL-08: `.agora/current` not cleaned up on crash; stale state in `agora status`
- **Status**: OPEN
- **Source**: agent-cli-expert (3.2)
- **Spec**: S08 (line 323)
- **Recommendation**: `agora status` should cross-reference with daemon PID liveness. Startup should delete stale `.agora/current`.

### CL-09: Session budget scope undefined for `agora process` invocations
- **Status**: OPEN
- **Source**: agent-cli-expert (4.2)
- **Spec**: S10 (line 56)
- **Recommendation**: Specify that each `agora process` invocation is its own session.

### CL-10: `agora logs --follow` poll interval unspecified
- **Status**: OPEN
- **Source**: agent-cli-expert (2.3)
- **Spec**: S17 (line 36)
- **Recommendation**: Specify poll interval (e.g., 0.5s).

### CL-11: `budget reset` SQL operation (zero vs. delete) unspecified
- **Status**: OPEN
- **Source**: agent-cli-expert (2.4)
- **Specs**: S17, S10
- **Recommendation**: Specify the operation explicitly.

### CL-12: Health-check probe mechanism unspecified
- **Status**: OPEN
- **Source**: agent-cli-expert (5.3)
- **Spec**: S09 (lines 70-73)
- **Recommendation**: Specify probe as `litellm.get_model_info()` or lightweight non-token-consuming call.

### CL-13: `metrics` table lacks `model` column for cost audit
- **Status**: OPEN
- **Source**: agent-cli-expert (4.4)
- **Spec**: `requirements.md` (lines 362-373)
- **Recommendation**: Add `model TEXT` column.

---

## Traceability Gaps

### TR-01: Several ADRs implemented but not formally cited in NFRs Applied sections
- **Status**: OPEN
- **Source**: docs-reader (5.2)
- **ADRs affected**: ADR-005 (S07), ADR-007 (S07/S08), ADR-008 (S07), ADR-011 (S01), ADR-013 (S13), ADR-017 (S03), ADR-018 (S06)
- **Impact**: Documentation hygiene, not coverage gap.
- **Recommendation**: Add formal ADR citations to each spec's NFRs Applied section.

### TR-02: S09 and S10 have no ADR citations
- **Status**: OPEN
- **Source**: docs-reader (5.3)
- **Detail**: S09 implements patterns related to ADR-008 (idempotent reprocessing). S10 interacts with ADR-004 (pipeline) and ADR-009 (cost optimization).
- **Recommendation**: Add relevant ADR references.

### TR-03: S01 compiled defaults incomplete vs requirements.md config schema
- **Status**: OPEN
- **Source**: software-architect (6.2)
- **Specs**: S01 (lines 127-169), `requirements.md` (lines 547-551)
- **Detail**: `max_retries`, `retry_backoff_base_seconds`, `health_check_interval_seconds` present in requirements.md but missing from S01's compiled defaults block.
- **Recommendation**: Add missing defaults to S01's compiled defaults code block.

### TR-04: `check_same_thread=False` rationale cites watchdog but watchdog does no SQLite reads
- **Status**: OPEN
- **Source**: software-architect (5.1)
- **Specs**: S02 (lines 39-42), S08 (lines 126-150)
- **Recommendation**: Correct the rationale to reference the actual cross-thread access pattern.

---

## Recommendations

### Priority 1 — Fix before implementation begins
1. **CR-01**: Add `retry_after` to requirements.md schema; add `failed -> pending` to S02 state diagram
2. **CR-02**: Add `slots=True` to all nested config dataclass code blocks
3. **AR-01**: Add `delete_fts()` to WikiWriter protocol; require S14/S15 to call it
4. **OV-01**: Resolve `atomic_write` ownership — S01 owns it, update ADR-007 and S07/S17 references
5. **OV-03**: Fix `file_articles` ownership contradiction in S02
6. **OV-04**: Change S14 dependency from S06 to S06a
7. **PY-04**: Add missing error types to hierarchy
8. **PY-05**: Make `ReChunkRequired` inherit from `Exception`, not `AgoraError`

### Priority 2 — Fix before implementing the affected spec
9. **AR-02**: Split WikiWriter protocol (public vs internal methods)
10. **AR-03**: Define Pipeline return type for budget rejection signaling
11. **AR-04**: Document S08/S09 co-development strategy
12. **AR-07**: Document ReChunkRequired preserves prior writes (per ADR-008)
13. **AR-10**: Add `wiki/qa/` to S06 default path prefixes
14. **OV-02**: Extract FTS population function; specify serialization contract
15. **CL-06**: Define dead-letter operation order and missing-file recovery
16. **CL-07**: Clarify `--all` semantics in S08

### Priority 3 — Improve during implementation
17. All remaining minor findings (CL-01 through CL-13, PY-01 through PY-12, TR-01 through TR-04)

---

## Per-Spec Scorecard

| Spec | Clarity | Scope | Overlap Risk | Python-Ready | Arch-Consistent | Overall |
|------|---------|-------|-------------|-------------|----------------|---------|
| S01  | Good    | Good  | Low         | **Needs work** (CR-02, PY-04, PY-05) | Good | **Needs fixes** |
| S02  | Good    | Good  | **Medium** (OV-03) | Good | **Minor gaps** (CR-01, TR-04) | **Needs fixes** |
| S03  | Good    | **Fair** (OV-05) | Low | **Fair** (PY-01, PY-02) | Good | Minor fixes |
| S04  | Good    | Good  | Low         | Good        | Good           | **Good** |
| S05  | Fair    | Good  | Low         | Good        | Good           | **Good** |
| S06  | **Good** | Good | Low         | **Fair** (PY-06, PY-07, PY-08, CL-04) | **Fair** (AR-10) | **Needs fixes** |
| S06a | Good    | Good  | Low         | **Fair** (PY-09) | Good | Minor fixes |
| S07  | Good    | **Fair** (OV-01, OV-02) | **High** (OV-01) | **Needs work** (AR-01, AR-02, OV-02) | **Fair** (1.3) | **Needs fixes** |
| S08  | **Good** | **Fair** | **Medium** (AR-04, AR-08) | **Fair** (PY-12) | **Fair** (AR-07, CL-03) | **Needs fixes** |
| S09  | **Fair** | Good  | Low         | Good        | **Needs work** (CR-01, CL-06) | **Needs fixes** |
| S10  | Good    | Good  | Low         | Good        | **Fair** (CL-05, CL-09) | Minor fixes |
| S11  | Good    | Good  | **Medium** (OV-02) | Good | Good | Minor fixes |
| S12  | Good    | Good  | Low         | Good        | **Fair** (AR-10) | Minor fixes |
| S13  | Good    | Good  | Low         | Good        | Good           | **Good** |
| S14  | Good    | Good  | **Medium** (OV-04) | Good | Good | Minor fixes |
| S15  | Good    | Good  | Low         | Good        | **Fair** (AR-01) | Minor fixes |
| S16  | Good    | Good  | Low         | Good        | Good           | **Good** |
| S17  | Good    | Good  | Low (OV-01) | Good        | Good           | Minor fixes |
| S18  | Good    | Good  | Low         | Good        | Good           | **Good** |
| S19  | **Fair** | Fair  | Low         | Fair        | Fair           | Needs expansion |
| S20  | Good    | Good  | Low         | Good        | **Fair** (2.3) | Minor fixes |
| S21  | Good    | **Fair** | Low       | Good        | Good           | Minor fixes |
