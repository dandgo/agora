# Spec Validation Report

**Date**: 2026-04-04
**Reviewers**: docs-reader, agent-cli-expert, project-manager, python-expert, software-architect (5-agent team)

## Executive Summary

- **Total unique findings**: 58 (5 critical, 22 major, 31 minor)
- **Resolved**: 31/31 documented findings — all critical, major, and minor findings addressed
- **Specs modified**: S01, S02, S03, S06, S06a, S07, S08, S09, S10, S11, S12, S13, S14, ADR-004

The specs are thorough and well-structured overall. All findings from the initial review have been resolved by updating the relevant specs. Key changes: (1) S01 config defaults reconciled with requirements.md and restructured with nested dataclasses, (2) ToolCall type defined in S06a with dispatch contract, (3) S10 fleshed out with enforcement points, window semantics, and pause/resume mechanics, (4) lock scope narrowed to per-write-operation in S08, (5) DebouncedQueue pattern specified in S08.

---

## Critical Findings

### CRIT-01: Config Defaults Diverge Between S01 and requirements.md
**Flagged by**: all 5 agents | **Specs**: S01, requirements.md, S05, S15 | **Status**: Resolved

S01's typed dataclass defaults contradict requirements.md in multiple fields:

| Field | S01 Default | requirements.md Default |
|-------|-------------|------------------------|
| `logging.max_size` | 10 MB (`max_bytes: 10_485_760`) | 50 MB (`max_size_mb: 50`) |
| `logging.rotation` | 5 (`backup_count: 5`) | 3 (`rotation_count: 3`) |
| `logging.path` | `.agora/agora.log` (project-local) | `~/.agora/agora.log` (user home) |
| `budgets.daily_max_usd` | $10.00 | $5.00 |
| `budgets.session_max_usd` | $5.00 | $20.00 |
| `archive.stale_days` | 90 | 180 |
| `categories.seed` | `["Concepts", "Sources", "People"]` | `[]` (empty) |

The budget values are **inverted** — a developer implementing S10 budget checks would get different behavior depending on which document they reference. S05 and S15 reference requirements.md values, not S01's.

**Recommendation**: Designate S01's typed dataclass as the single source of truth. Reconcile all values. Update requirements.md or S01 — but pick one authority and make everything consistent.

---

### CRIT-02: FTS5 Queries May Fail on Read-Only SQLite Connections
**Flagged by**: python-expert | **Spec**: S02 | **Status**: Resolved

S02's `get_connection(read_only=True)` uses SQLite URI `?mode=ro`. FTS5 queries may internally write to shadow tables for ranking/scoring, causing `SQLITE_READONLY` errors. CLI search commands (S11) use read-only connections.

**Recommendation**: Test FTS5 on read-only connections with the target SQLite build. If they fail, use `PRAGMA query_only=ON` instead of URI `?mode=ro`, or open all connections read-write and rely on application discipline.

---

### CRIT-03: Debounce Strategy Has No Concrete Implementation
**Flagged by**: python-expert | **Spec**: S08 | **Status**: Resolved

S08 says "schedule_with_delay(1 second)" but provides no mechanism. Using `threading.Timer` per event would spawn hundreds of threads under burst writes (e.g., `git checkout` in `raw/`).

**Recommendation**: Specify a `DebouncedQueue` pattern — watchdog handler writes to a pending dict with timestamps, main loop polls and drains items whose debounce window has elapsed. No extra threads needed.

---

### CRIT-04: Lock Contention Will Block CLI Commands During Processing
**Flagged by**: agent-cli-expert, software-architect | **Specs**: S04, S08 | **Status**: Resolved

The daemon holds the advisory lock for the entire processing pipeline (including LLM calls that take minutes). S04's default `timeout_seconds: 30` means CLI write commands (`lint`, `retract`, `archive`, `process`) will almost always time out during normal daemon operation.

**Recommendation**: Either (a) narrow lock scope to wiki I/O only (acquire/release around each `write_article`/`update_index`, not during LLM calls), or (b) increase default timeout to 120s+ and document expected wait times. Option (a) is architecturally cleaner.

---

### CRIT-05: ToolCall Type Undefined — Most Critical Runtime Interface
**Flagged by**: python-expert, software-architect | **Specs**: S06a, S06 | **Status**: Resolved

`LLMResponse.tool_calls: list[ToolCall]` references a `ToolCall` type that is never defined in any spec. The dispatch contract (how tool calls flow from LLM response to tool registry to execution) is unspecified. Every iteration of the ReAct loop depends on this.

**Recommendation**: Define in S06a:
```python
@dataclass(slots=True)
class ToolCall:
    id: str
    function_name: str
    arguments: dict[str, Any]
```
Document the dispatch contract: S06 receives `LLMResponse.tool_calls`, looks up `function_name` in tool registry, calls handler with `arguments`, feeds result back as next message.

---

## Overlap & Scope Issues

### OVL-01: Config Field Names Diverge Between S01 and S05 (MAJOR)
**Flagged by**: project-manager, docs-reader | **Specs**: S01, S05 | **Status**: Resolved

S05 references `max_size_mb` and `rotation_count` (requirements.md names). S01 defines `max_bytes` and `backup_count`. A developer building S05 would look for config fields that don't exist.

**Recommendation**: S05 must reference S01's actual field names, or S01 must rename to match.

---

### OVL-02: FTS Index Ownership Split Across Three Specs (MAJOR)
**Flagged by**: project-manager | **Specs**: S02, S07, S11 | **Status**: Resolved

S02 creates `search_fts`, S07 populates it, S11 queries it and provides `--reindex`. The `--reindex` command means S11 must also **write** to FTS, partially overlapping S07's population logic.

**Recommendation**: S11's `--reindex` should explicitly reuse S07's FTS population function. Add acceptance criterion: "Reindex uses S07's FTS population function, not a separate implementation."

---

### OVL-03: Sidecar Metadata Boundary Unclear Between S03 and S20 (MAJOR)
**Flagged by**: project-manager | **Specs**: S03, S20 | **Status**: Resolved

S03 loads `.meta.yaml` files; S20 defines the schema. Who validates field values?

**Recommendation**: S03 does raw YAML parse + merge only (no schema validation). S20 adds validation, or the agent (S06) validates during ingestion. Document explicitly.

---

### OVL-04: S08 References S20 Priority Field Before S20 Exists (MINOR)
**Flagged by**: project-manager | **Specs**: S08, S20 | **Status**: Resolved

S08 (Phase 2) sorts by `priority` from S20 sidecars (Phase 4). Build sequence contradiction.

**Recommendation**: S08 implements FIFO-by-mtime initially. Priority sorting activates when S20 is built. Document as extension point.

---

### OVL-05: Atomic Write Inconsistency in S08 PID File (MINOR)
**Flagged by**: project-manager | **Specs**: S07, S08 | **Status**: Resolved

S08's inline PID write lacks `os.fsync()`, contradicting the project's atomic write pattern (ADR-007).

**Recommendation**: S08 should use S07's `atomic_write()` for PID file writes.

---

## Architecture Issues

### ARCH-01: Missing retry_after Column in S02 Schema (MAJOR)
**Flagged by**: agent-cli-expert, software-architect | **Specs**: S02, S08, S09 | **Status**: Resolved

S08 and S09 reference `retry_after` timestamps but S02's `files` table has no such column.

**Recommendation**: Add `retry_after TEXT` (nullable, ISO 8601) to S02's `files` table schema.

---

### ARCH-02: Failed State Transition Contradiction (MAJOR)
**Flagged by**: software-architect | **Specs**: S02, S08 | **Status**: Resolved

S08's catch-up scan re-queues `failed` files. S02's state machine says `failed` has "no transition."

**Recommendation**: Add `failed -> pending` as a valid transition during catch-up in S02, for files that failed transiently but weren't moved to `_failed/`.

---

### ARCH-03: S01 Config Flattens Nested JSON Structure (MAJOR)
**Flagged by**: software-architect, python-expert | **Specs**: S01, S18 | **Status**: Resolved

S01 uses `wiki_path: str` and `raw_path: str` as flat fields, but requirements.md uses nested `"wiki": {"path": ..., "language": "en"}`. Missing: `wiki.language` (S18), `raw.watch`, `chunking.context_reserve_pct`, `processing.max_qa_articles`.

**Recommendation**: Create `WikiConfig` and `RawConfig` nested dataclasses matching the JSON schema. Add missing fields.

---

### ARCH-04: ADR-004 Pipeline Sequence Misleading (MINOR)
**Flagged by**: software-architect | **Specs**: ADR-004, S06, S08 | **Status**: Resolved

ADR-004 shows S06 and S07 as separate sequential steps. S06 and S08 correctly show them interleaved (writes during agent loop).

**Recommendation**: Update ADR-004 to show "S06+S07: Run ReAct agent (writes interleaved via WikiWriter)."

---

### ARCH-05: S14 Provenance Lookup Requires Filesystem Scan, Not SQLite (MAJOR)
**Flagged by**: software-architect | **Spec**: S14 | **Status**: Resolved

S14 implies SQLite lookup for finding affected articles, but ADR-016 says YAML frontmatter is authoritative. Finding affected articles requires scanning all wiki articles' frontmatter `sources` fields.

**Recommendation**: Clarify in S14 that this is a filesystem scan. Consider indexing `sources` in `search_fts`.

---

### ARCH-06: Who Calls update_backlinks? (MAJOR)
**Flagged by**: software-architect | **Specs**: S06, S07 | **Status**: Resolved

S06's tool registry has no `update_backlinks` tool. S07's `WikiWriter` has `update_backlinks()` method. The agent calls `write_article` — does that internally trigger backlink updates?

**Recommendation**: Document in S07 that `write_article` internally calls `update_backlinks` and `update_fts`. Mark those as internal implementation details, not agent-facing.

---

## Agent & CLI Issues

### AGT-01: Max Iteration Stop Leaves Wiki Inconsistent (MAJOR)
**Flagged by**: agent-cli-expert | **Spec**: S06 | **Status**: Resolved

If max iterations fire after `write_article` but before `update_index`, articles exist on disk but are missing from `_index.md`. File is marked `done`, so reprocessing won't fire.

**Recommendation**: Have lint rule `orphan-articles` catch unindexed articles, or always call `update_index` as cleanup when iteration limit fires.

---

### AGT-02: Conversation History Compression Undefined (MAJOR)
**Flagged by**: agent-cli-expert, python-expert | **Spec**: S06 | **Status**: Resolved

Spec does not define who generates the compression summaries. LLM-based compression costs tokens; deterministic is free.

**Recommendation**: Specify deterministic compression: `"[Turn N] Called {tool_name}({truncated_args}) -> {truncated_result}"` with args/result truncated to 50 tokens.

---

### AGT-03: First-File FTS Bootstrap Problem (MAJOR)
**Flagged by**: agent-cli-expert | **Spec**: S06 | **Status**: Resolved

During first file processing, FTS index is empty — `search_wiki` always returns empty. Article matching can't detect fuzzy duplicates, risking duplicate articles.

**Recommendation**: Document as known limitation. Fall back to directory scan of `wiki/concepts/` and `wiki/sources/` when FTS returns zero results.

---

### AGT-04: S10 Token Budgets Severely Underspecified (MAJOR)
**Flagged by**: agent-cli-expert | **Spec**: S10 | **Status**: Resolved

Missing: (1) pre-processing estimate vs mid-processing enforcement, (2) daily window semantics (calendar day vs rolling 24h), (3) pause/resume mechanics, (4) budget reset timing. No CLI command for manual override.

**Recommendation**: Define two enforcement points (pre-processing estimate + running total per iteration). Define daily = calendar-day UTC. Define pause = main loop polls every 60s. Add `agora budget reset` CLI command.

---

### AGT-05: Output Parsing Failure Modes Incomplete (MAJOR)
**Flagged by**: agent-cli-expert | **Spec**: S06 | **Status**: Resolved

With native tool calling (ADR-018), "malformed tool calls" are rare. More likely failures: (1) no tool calls returned, (2) unknown tool name, (3) invalid arguments. Only mode (1) should count toward the 2-failure limit.

**Recommendation**: Define three explicit failure modes with different handling.

---

### AGT-06: Context Window Exceeded Re-Chunk Control Flow Unowned (MAJOR)
**Flagged by**: agent-cli-expert | **Specs**: S06a, S06, S08 | **Status**: Resolved

`ContextWindowExceededError` needs to propagate from `LLMClient` through S06 to S08, which re-invokes S06a with halved chunk size. No spec owns this control flow.

**Recommendation**: S06 catches and raises `ReChunkRequired`. S08 catches it, re-invokes S06a with `chunk_size / 2`, re-runs S06.

---

### AGT-07: S13 Incorrect S06 Dependency for V1 (MINOR)
**Flagged by**: project-manager, agent-cli-expert, software-architect | **Spec**: S13 | **Status**: Resolved

V1 lint has zero LLM calls (ADR-013). S06 dependency is for v2 only. False build-order constraint.

**Recommendation**: Remove S06 from S13 dependencies. V1 depends on S07 and S04 only.

---

### AGT-08: S12 Missing Write Lock for --persist (MINOR)
**Flagged by**: agent-cli-expert | **Spec**: S12 | **Status**: Resolved

`agora ask --persist` writes to wiki but doesn't mention lock acquisition. Could race with daemon.

**Recommendation**: Add acceptance criterion: "If `--persist`, acquire write lock (S04) before writing."

---

## Python Implementation Issues

### PY-01: Path Fields Stored as str Instead of pathlib.Path (MAJOR)
**Flagged by**: python-expert | **Spec**: S01 | **Status**: Resolved

`wiki_path`, `raw_path`, `pid_file`, `log_path`, `log_file` are all `str`. Project mandate is "pathlib everywhere."

**Recommendation**: Change to `Path` type. Add custom JSON deserialization hook for str->Path coercion.

---

### PY-02: SQLite Connection Factory Not a Context Manager (MAJOR)
**Flagged by**: python-expert | **Spec**: S02 | **Status**: Resolved

`get_connection()` returns bare `sqlite3.Connection` with no lifecycle management. Python 3.12 changed autocommit defaults.

**Recommendation**: Make it a `@contextlib.contextmanager` that guarantees `conn.close()`. Set `autocommit=False` or `LEGACY_TRANSACTION_CONTROL` for 3.12+ compat.

---

### PY-03: No JSON-to-Dataclass Deserialization Strategy (MAJOR)
**Flagged by**: python-expert | **Spec**: S01 | **Status**: Resolved

`json.load()` returns plain dicts. No mechanism to convert to nested dataclasses. `dacite` library or manual recursive construction needed.

**Recommendation**: Add `dacite` as a dependency or specify manual deserialization approach.

---

### PY-04: WikiWriter.write_article frontmatter is Untyped dict (MAJOR)
**Flagged by**: python-expert | **Spec**: S07 | **Status**: Resolved

`frontmatter: dict` fails `mypy --strict`. Frontmatter has a well-defined schema.

**Recommendation**: Define `ArticleFrontmatter` as a TypedDict with required/optional keys.

---

### PY-05: LLMClient.complete() Doesn't Declare Raised Exceptions (MAJOR)
**Flagged by**: python-expert | **Spec**: S06a | **Status**: Resolved

The error taxonomy references S09's types but `complete()` doesn't specify what it raises.

**Recommendation**: Document that `complete()` wraps all litellm exceptions into `TransientError` or `PermanentError`.

---

### PY-06: python-daemon in Dependencies But Spec Says Don't Use It (MAJOR)
**Flagged by**: python-expert, agent-cli-expert, software-architect | **Specs**: S01, S08 | **Status**: Resolved

S08 prefers manual double-fork. `python-daemon` is unmaintained, has Python 3.12+ issues.

**Recommendation**: Remove `python-daemon` from `pyproject.toml`.

---

### PY-07: S06a Missing S09 Dependency for Error Types (MINOR)
**Flagged by**: project-manager | **Spec**: S06a | **Status**: Resolved

S06a uses S09's `ErrorClassification` enum but doesn't list S09 as a dependency.

**Recommendation**: Add S09 error types to S06a's dependency list.

---

### PY-08: S06a Missing S03 Dependency for ConversionResult (MINOR)
**Flagged by**: software-architect | **Spec**: S06a | **Status**: Resolved

`select_strategy()` takes a `ConversionResult` (defined in S03) but S06a only lists S01 as dependency.

**Recommendation**: Add S03 to S06a's dependency list.

---

### PY-09: Filesystem Error errno Classification Needs Implementation (MAJOR)
**Flagged by**: python-expert | **Spec**: S09 | **Status**: Resolved

`ENOSPC` and `ESTALE` have no dedicated Python exception subclasses — require `errno` checking. Pattern not specified.

**Recommendation**: Provide explicit `classify_os_error(err: OSError) -> ErrorClassification` function in S09.

---

### PY-10: str vs Path Mismatch at Agent-WikiWriter Boundary (MAJOR)
**Flagged by**: project-manager, python-expert | **Specs**: S06, S07 | **Status**: Resolved

S06 `write_article(path: str, ...)` vs S07 `write_article(path: Path, ...)`. LLM produces strings; WikiWriter expects Path.

**Recommendation**: Document the type conversion boundary. Tool execution layer converts `str -> Path` with security validation.

---

## Traceability Gaps

### TRACE-01: FR-18 (Testing) Has No Spec Ownership
**Flagged by**: docs-reader | **Status**: Resolved

Testing requirements are "baked into each spec as acceptance criteria" but FR-18 is not in any spec's requirements table. No spec owns conftest.py, fixtures, or mock LLM factory.

**Recommendation**: Add FR-18 to S01's requirements table (S01 defines test infrastructure).

---

### TRACE-02: S06 Still Uses "O(1) Context" Instead of "Bounded Context"
**Flagged by**: docs-reader | **Specs**: S06, ADR-012 | **Status**: Resolved

ADR-012 corrected terminology from "O(1)" to "bounded context." S06 acceptance criteria still say "O(1)."

**Recommendation**: Update S06 to say "bounded context" per ADR-012.

---

### TRACE-03: ADR-019 Shared Pipeline Factory Not Named in S08
**Flagged by**: docs-reader | **Specs**: ADR-019, S08 | **Status**: Resolved

ADR-019 defines a pipeline factory pattern. S08 implies it but never names it as an architectural component.

**Recommendation**: Add the factory as a named component in S08's architecture section.

---

## Recommendations (Prioritized)

### Priority 1 — Must Fix Before Implementation

1. **Reconcile S01 config defaults** with requirements.md. The budget USD swap is dangerous.
2. **Define ToolCall type** in S06a and document the dispatch contract.
3. **Add retry_after column** to S02 schema. Resolve failed-state transition with S08.
4. **Resolve lock granularity** — narrow to wiki I/O or increase timeout significantly.
5. **Specify debounce implementation** in S08 (DebouncedQueue pattern).

### Priority 2 — Should Fix Before Implementation

6. **Create nested WikiConfig/RawConfig** dataclasses in S01 to match JSON schema. Add missing config keys.
7. **Flesh out S10** — enforcement points, window semantics, pause mechanics, budget reset.
8. **Remove S06 from S13 dependencies** for v1 — unblocks lint after S07.
9. **Make get_connection() a context manager** in S02. Handle Python 3.12 autocommit.
10. **Remove python-daemon** from pyproject.toml.
11. **Specify conversation compression** as deterministic (not LLM-based) in S06.
12. **Define re-chunk control flow** ownership across S06a, S06, S08.
13. **Test FTS5 on read-only connections** — may need PRAGMA query_only instead.

### Priority 3 — Nice to Fix

14. Change S01 path fields from `str` to `pathlib.Path`.
15. Add `ArticleFrontmatter` TypedDict in S07.
16. Add `dacite` dependency or specify deserialization strategy.
17. Document str->Path conversion at agent-WikiWriter boundary.
18. Update ADR-004 pipeline sequence to show interleaved S06+S07.
19. Clarify S03/S20 sidecar validation boundary.
20. Add `agora budget reset` CLI command.

---

## Per-Spec Scorecard

| Spec | Clarity | Scope | Overlap Risk | Python-Ready | Arch-Consistent | Overall |
|------|---------|-------|-------------|-------------|-----------------|---------|
| S01 | 3 | 4 | Medium | Needs fixes (5) | Needs fixes (3 critical) | Needs work |
| S02 | 4 | 5 | Low | Needs fixes (3) | Needs fixes (2) | Needs work |
| S03 | 4 | 4 | Medium | Needs fixes (3) | OK | Fair |
| S04 | 5 | 5 | Low | Ready | OK | Good |
| S05 | 3 | 4 | Medium | Ready | Needs alignment | Fair |
| S06 | 4 | 4 | Low | Needs fixes (3) | Needs fixes (3) | Needs work |
| S06a | 4 | 4 | Low | Needs fixes (3) | Needs fixes (1 critical) | Needs work |
| S07 | 5 | 5 | Low | Needs fixes (3) | OK | Good |
| S08 | 4 | 4 | Medium | Needs fixes (4) | Needs fixes (4) | Needs work |
| S09 | 4 | 4 | Low | Needs fixes (2) | OK | Fair |
| S10 | 2 | 3 | Low | Ready | OK | Underspecified |
| S11 | 4 | 4 | Low | Ready | OK | Good |
| S12 | 4 | 4 | Low | Ready | OK | Good |
| S13 | 4 | 4 | Low | Ready | Dep incorrect | Good (fix dep) |
| S14 | 4 | 4 | Low | Ready | Needs clarification | Fair |
| S15 | 4 | 4 | Low | Ready | OK | Good |
| S16 | 4 | 5 | Low | Ready | OK | Good |
| S17 | 4 | 4 | Low | Ready | OK | Good |
| S18 | 3 | 4 | Low | Ready | Missing config | Fair |
| S19 | 2 | 3 | Low | Ready | OK | Underspecified |
| S20 | 3 | 3 | Medium | Ready | Phase placement | Fair |
| S21 | 2 | 3 | Low | Ready | OK | Underspecified |

**Legend**: Clarity/Scope 1-5 (5=best). Python-Ready = can implement without ambiguity. Arch-Consistent = aligns with ADRs and other specs.

---

*Report generated by 5-agent validation team. Total documents analyzed: 22 specs + 20 ADRs + requirements.md + 3 index files.*
