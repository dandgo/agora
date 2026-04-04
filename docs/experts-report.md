# Experts Review Report

**Date:** 2026-04-03
**Status:** Open — 40 findings pending resolution

## Review Panel

| Role | Focus Areas |
|------|-------------|
| Requirements Analyst | Traceability, coverage matrix, gaps, overlaps, precision of acceptance criteria |
| Agent/CLI Expert | ReAct agent design, LLM integration, CLI consistency, daemon robustness |
| Project Manager | Dependencies, build sequence, scope creep, risk register, estimation |
| Python Expert | Pythonic patterns, packaging, SQLite usage, file I/O, error hierarchies |
| Software Architect | Coherence, interface contracts, data flow, failure modes, ADR consistency |

## Overall Assessment

The spec suite is **strong overall** — coherent architecture, good separation of concerns, and well-reasoned ADRs. All 34 FRs and 16 NFRs are traced to at least one spec (sole intentional gap: NFR-15, deferred to v2). The 22 specs and 15 ADRs describe a consistent system. However, the review surfaced **40 findings** across 4 severity levels that must be addressed before implementation begins.

---

## Progress Tracker

### Summary

| Severity | Total | Done | Remaining |
|----------|-------|------|-----------|
| Critical | 6 | 0 | 6 |
| High | 9 | 0 | 9 |
| Medium | 15 | 0 | 15 |
| Low | 10 | 0 | 10 |
| **Total** | **40** | **0** | **40** |

---

## Critical Findings

> Must fix before implementation begins. These are contradictions, missing specs, or incorrect claims that would cause conflicting implementations.

### C-01: `write_article` Tool Semantics — Write-During-Loop vs. Write-After-Loop

- **Status:** [ ] Open
- **Affected Specs:** S06, S07, S08
- **Found By:** Agent/CLI Expert, Software Architect, Project Manager

**Problem:** S06's tool registry says `write_article` returns "confirmation with path written" (immediate write). S08's pipeline shows S07 writing articles *after* the agent finishes (batch write). These directly contradict each other.

**Resolution:** Clarify that `write_article` performs immediate writes via `WikiWriter` during the ReAct loop (the agent needs feedback in the reflect step). Update S08's pipeline diagram to show S07 writes as interleaved with S06 execution, not sequential after it.

**Files to modify:**
- `docs/specs/S06-react-agent.md` — clarify `write_article` delegates to `WikiWriter`
- `docs/specs/S08-daemon-lifecycle.md` — update pipeline call graph to show S07 writes during S06
- `docs/specs/S07-wiki-structure.md` — confirm `WikiWriter` is called per-tool-call

---

### C-02: Incomplete `AgoraConfig` Dataclass

- **Status:** [ ] Open
- **Affected Specs:** S01, and every downstream spec
- **Found By:** Software Architect, Python Expert

**Problem:** S01's typed config model covers ~40% of the actual config surface. Missing nested dataclasses: `BudgetConfig`, `ArchiveConfig`, `LockConfig`, `LoggingConfig`, `DaemonConfig`. Every downstream spec depends on config — an incomplete model cascades ambiguity everywhere.

**Resolution:** Add all missing nested config dataclasses to S01 to match the full JSON schema in `requirements.md`.

**Files to modify:**
- `docs/specs/S01-project-scaffolding.md` — add missing config dataclasses

---

### C-03: FTS Index 4-Way Ownership Conflict

- **Status:** [ ] Open
- **Affected Specs:** S02, S07, S08, S11
- **Found By:** Requirements Analyst, Project Manager, Software Architect, Agent/CLI Expert

**Problem:** Four specs touch the FTS index with contradictory ownership:
- S02 creates the `search_fts` table (DDL)
- S07 claims "S07 owns the FTS population trigger"
- S08's pipeline shows "S11: Update FTS index" as a separate step
- S11 queries it and provides `--reindex`

S07 and S08 directly contradict each other on who populates the index.

**Resolution:** S07 populates FTS inline during article writes. Change S08's pipeline label from "S11: Update FTS index" to "S07: Update FTS index." S11 only queries and provides `--reindex`.

**Files to modify:**
- `docs/specs/S08-daemon-lifecycle.md` — fix pipeline call graph label
- `docs/specs/S11-cli-search.md` — clarify S11 only queries/reindexes, does not populate

---

### C-04: Agent Conversation History Management Unspecified

- **Status:** [ ] Open
- **Affected Specs:** S06, S06a
- **Found By:** Agent/CLI Expert

**Problem:** The ReAct loop runs up to 10 iterations. Each iteration produces tool calls and results. There is no specification for whether conversation history accumulates, is pruned, or summarized. With 10 iterations the history could easily exceed context window limits, especially if `read_article` returns large articles.

**Resolution:** Add a "Conversation History Strategy" section to S06. Options: sliding window keeping last N turns plus system prompt, token cap triggering summarization, or compressed tool results after observation.

**Files to modify:**
- `docs/specs/S06-react-agent.md` — add conversation history management section

---

### C-05: Phase 1 Is NOT Fully Parallelizable

- **Status:** [ ] Open
- **Affected Specs:** S01, S02, S03, S04, S05, CLAUDE.md
- **Found By:** Project Manager, Python Expert

**Problem:** CLAUDE.md states "Phase 1 is fully parallelizable." This is incorrect:
- S02-S05 all depend on S01 (config provides paths, settings)
- S03 also depends on S02 (records failures in SQLite)
- S03 Tier 3 (Vision) depends on S06a (Phase 2)

**Resolution:** Correct CLAUDE.md to show the actual dependency graph:
```
Phase 0: S01 (1-2 days)
Phase 1: S02, S04, S05 (parallel); S03 Tiers 1-2 (parallel, needs S02)
S03 Tier 3: deferred to Phase 2 (needs S06a)
```

**Files to modify:**
- `CLAUDE.md` — fix build sequence section
- `docs/specs/S03-format-conversion.md` — mark Tier 3 as deferred to Phase 2
- `docs/specs/CLAUDE.md` — update phase description

---

### C-06: Missing `done → pending` State Transition

- **Status:** [ ] Open
- **Affected Specs:** S02, S08
- **Found By:** Software Architect

**Problem:** S02's state machine diagram shows "no reverse transitions," but file re-ingestion on content change requires `done → pending`. The catch-up scan (S08) implicitly resets files but S02's state machine forbids it.

**Resolution:** Document `done → pending` as a legitimate transition triggered by hash mismatch detection during catch-up scan or watch-mode re-detection.

**Files to modify:**
- `docs/specs/S02-sqlite-state.md` — add `done → pending` transition to state machine diagram

---

## High Findings

> Should fix before implementation. These are missing interfaces, security gaps, or architectural issues that would cause significant rework.

### H-01: No Path Validation on `write_article` Tool

- **Status:** [ ] Open
- **Affected Specs:** S06, S07
- **Found By:** Agent/CLI Expert

**Problem:** The agent's `write_article` tool accepts any `path: str`. A malformed or adversarial LLM response could write outside the wiki directory (e.g., `../../etc/passwd`).

**Resolution:** Add path validation: must be under `wiki/concepts/` or `wiki/sources/`, no `..` components, valid slug format. Reject with tool error if violated.

**Files to modify:**
- `docs/specs/S06-react-agent.md` — add path validation to `write_article` tool spec

---

### H-02: No Custom Exception Hierarchy

- **Status:** [ ] Open
- **Affected Specs:** S09, S06a, S08
- **Found By:** Python Expert

**Problem:** No `AgoraError` base class or typed exception hierarchy. Without it, every `except` block catches raw library exceptions, coupling error handling to `litellm`/`watchdog`/`sqlite3` internals.

**Resolution:** Define exception hierarchy in S09: `AgoraError` base, with `TransientError`, `PermanentError`, `BudgetExhaustedError`, `ConfigError`, `DaemonError` subclasses.

**Files to modify:**
- `docs/specs/S09-error-handling.md` — add exception class hierarchy

---

### H-03: `python-daemon` Unconditional Dependency Fails on Windows

- **Status:** [ ] Open
- **Affected Specs:** S01, S08
- **Found By:** Python Expert, Agent/CLI Expert

**Problem:** `python-daemon` is Unix-only and largely unmaintained. `pip install agora-kb` would fail on Windows.

**Resolution:** Either make it platform-conditional (`sys_platform != 'win32'`), or drop it in favor of `--foreground` mode with `systemd`/`launchd`/`nohup` for backgrounding.

**Files to modify:**
- `docs/specs/S01-project-scaffolding.md` — conditional dependency or removal
- `docs/specs/S08-daemon-lifecycle.md` — update daemonization approach

---

### H-04: `atomic_write` Missing `encoding='utf-8'`

- **Status:** [ ] Open
- **Affected Specs:** S07
- **Found By:** Python Expert

**Problem:** `os.fdopen(fd, 'w')` uses system default encoding. On Windows with CP-1252 default, this would produce corrupted wiki articles.

**Resolution:** Use `os.fdopen(fd, 'w', encoding='utf-8')`.

**Files to modify:**
- `docs/specs/S07-wiki-structure.md` — fix `atomic_write` code sample

---

### H-05: Map-Reduce Aggregation Pass Underspecified

- **Status:** [ ] Open
- **Affected Specs:** S06a
- **Found By:** Agent/CLI Expert, Project Manager

**Problem:** The "final pass" for aggregating multi-chunk results isn't concrete. If the document was too large for single-pass, how do N chunk results fit in one aggregation? No max re-chunk depth — risk of infinite re-chunking loop on `ContextWindowExceededError`.

**Resolution:** Specify that aggregation receives only article summaries (not full text) from each chunk. Add max re-chunk depth (e.g., 2). If still failing, classify as permanent error.

**Files to modify:**
- `docs/specs/S06a-llm-client-chunking.md` — detail aggregation pass and add re-chunk depth limit

---

### H-06: `WikiWriter` Protocol Never Defined

- **Status:** [ ] Open
- **Affected Specs:** S07, S16
- **Found By:** Requirements Analyst, Project Manager, Software Architect

**Problem:** S16 (Dry-Run) introduces `DryRunWriter` implementing S07's `WikiWriter` interface, but S07 never defines this protocol.

**Resolution:** Add `WikiWriter` protocol to S07 with `write_article()`, `update_index()`, `update_categories()` methods.

**Files to modify:**
- `docs/specs/S07-wiki-structure.md` — add `WikiWriter` protocol definition

---

### H-07: No SQLite Connection Factory

- **Status:** [ ] Open
- **Affected Specs:** S02
- **Found By:** Python Expert

**Problem:** No `get_connection()` function that applies all pragmas. Every call site must remember the pragma sequence independently — guaranteed to diverge.

**Resolution:** Define `get_connection(path: Path, read_only: bool = False) → sqlite3.Connection` that applies all pragmas and sets `row_factory = sqlite3.Row`.

**Files to modify:**
- `docs/specs/S02-sqlite-state.md` — add connection factory function spec

---

### H-08: S03/S20 Sidecar Loading Gap

- **Status:** [ ] Open
- **Affected Specs:** S03, S20
- **Found By:** Requirements Analyst, Software Architect

**Problem:** S20 says sidecars load "during format conversion step (S03)." S03 has no mention of sidecar files or `.meta.yaml`.

**Resolution:** Either add a sidecar loading hook to S03's converter protocol, or have S20 own loading independently as a step between S03 and S06 in the pipeline.

**Files to modify:**
- `docs/specs/S03-format-conversion.md` — add sidecar hook (if S03 owns it)
- `docs/specs/S20-sidecar-metadata.md` — clarify loading responsibility

---

### H-09: S08/S09 Circular Dependency

- **Status:** [ ] Open
- **Affected Specs:** S06a, S08, S09
- **Found By:** Requirements Analyst, Project Manager, Software Architect

**Problem:** S08 needs S09's error classification to handle pipeline failures. S09 declares dependency on S08. S06a also references S09's taxonomy. This is a circular reference.

**Resolution:** Extract the error classification enum (transient/permanent) into a shared module that S06a, S09, and S03 all import. S09 provides retry logic and dead-letter handling; S08 orchestrates.

**Files to modify:**
- `docs/specs/S09-error-handling.md` — extract taxonomy as standalone type
- `docs/specs/S06a-llm-client-chunking.md` — reference shared taxonomy

---

## Medium Findings

> Important quality and consistency issues. Should be addressed before or during implementation.

### M-01: `_shutdown_requested` Should Be `threading.Event`

- **Status:** [ ] Open
- **Affected Specs:** S08
- **Found By:** Python Expert

**Problem:** Bare `bool` flag is fragile and non-idiomatic for thread signaling. `threading.Event` provides `.wait(timeout)` for the main loop and is the standard Python pattern.

**Resolution:** Change `_shutdown_requested` to `threading.Event` in S08's pseudocode.

---

### M-02: No stdout/stderr Separation Convention

- **Status:** [ ] Open
- **Affected Specs:** S01, S17, all CLI commands
- **Found By:** Agent/CLI Expert

**Problem:** No cross-cutting convention for which output goes to stdout vs. stderr. Prevents piping and scripting.

**Resolution:** Add convention: data output to stdout (parseable), progress/warnings/errors to stderr. Add global `--quiet` and `--verbose` flags.

---

### M-03: Config Reload Mechanism Contradictory

- **Status:** [ ] Open
- **Affected Specs:** S17, S08
- **Found By:** Agent/CLI Expert, Project Manager

**Problem:** S17 says "daemon re-reads config on next file processing cycle." S08's daemon loop never mentions re-reading config.

**Resolution:** Either specify daemon re-reads `settings.json` before processing each file, or document that restart is required.

---

### M-04: USD Budget Guards Useless for Local Models

- **Status:** [ ] Open
- **Affected Specs:** S06a, S10
- **Found By:** Agent/CLI Expert

**Problem:** Cost estimation returns $0 for local models. `daily_max_usd` and `session_max_usd` are ineffective for Ollama/LM Studio users.

**Resolution:** Add token-based daily/session caps alongside USD caps so local model users also have guardrails.

---

### M-05: `litellm` Version Pin Too Broad

- **Status:** [ ] Open
- **Affected Specs:** S01
- **Found By:** Python Expert

**Problem:** `litellm>=1.40,<2` allows breaking changes within minors (historically common with litellm).

**Resolution:** Tighten to `>=1.40,<1.50` and update deliberately.

---

### M-06: WAL Mode Cannot Be Tested with `:memory:` Databases

- **Status:** [ ] Open
- **Affected Specs:** S02
- **Found By:** Python Expert

**Problem:** The `state_db` test fixture uses in-memory SQLite, but WAL mode is not supported for `:memory:` databases.

**Resolution:** Split fixture: `state_db` for unit tests (in-memory, no WAL), `state_db_wal` for integration tests (file-backed, with WAL).

---

### M-07: FTS5 Match Threshold "0.8" Meaningless for BM25 Scores

- **Status:** [ ] Open
- **Affected Specs:** S06
- **Found By:** Requirements Analyst

**Problem:** FTS5 `rank` values are negative BM25 scores. A threshold of "0.8" is not meaningful without normalization.

**Resolution:** Define the normalization method or switch to rank-based filtering (e.g., top-N results above a minimum rank).

---

### M-08: S12 Q&A Persistence Schema Underspecified

- **Status:** [ ] Open
- **Affected Specs:** S12
- **Found By:** Requirements Analyst

**Problem:** "Optionally writes answer back into wiki" — but no schema for persisted answers. Which directory? What frontmatter? Regular article or special type?

**Resolution:** Define answer article structure, directory (`wiki/concepts/` or `wiki/answers/`), and frontmatter fields.

---

### M-09: S20 Priority vs. S08 FIFO Ordering Interaction Unspecified

- **Status:** [ ] Open
- **Affected Specs:** S08, S20
- **Found By:** Requirements Analyst

**Problem:** S20 defines a `priority` field (high/normal/low). S08 processes files FIFO by mtime. No spec for how these interact.

**Resolution:** Document that priority overrides mtime ordering within the processing queue.

---

### M-10: Retry Needs Re-Queue, Not Blocking Sleep

- **Status:** [ ] Open
- **Affected Specs:** S09, S08
- **Found By:** Python Expert

**Problem:** If the daemon's main loop calls `time.sleep()` for backoff, it blocks the entire daemon. Other files can't be processed during the wait.

**Resolution:** Re-queue files with a `retry_after` timestamp. Main loop skips files whose `retry_after` is in the future.

---

### M-11: Watchdog Observer Thread Crash Goes Undetected

- **Status:** [ ] Open
- **Affected Specs:** S08
- **Found By:** Agent/CLI Expert

**Problem:** If the watchdog `Observer` thread dies from an unhandled exception, the daemon continues but stops detecting new files. No health check exists.

**Resolution:** Add `observer.is_alive()` check in main loop. If dead, log CRITICAL and either restart the observer or initiate shutdown.

---

### M-12: Converter Protocol Needs Construction-Time Dependency Injection

- **Status:** [ ] Open
- **Affected Specs:** S03
- **Found By:** Software Architect

**Problem:** The `Converter` protocol's `convert(path: Path) → ConversionResult` takes no config. `VisionConverter` needs `LLMClient` injected at construction, but the protocol doesn't accommodate this.

**Resolution:** Either add an `__init__` pattern to the protocol or document that the registry initializes converters with config/dependencies at construction time.

---

### M-13: S13 Summary Misleading — Says "LLM Sweeps" but v1 Is Deterministic

- **Status:** [ ] Open
- **Affected Specs:** S13
- **Found By:** Requirements Analyst

**Problem:** S13's summary describes "periodic LLM sweeps" and "impute missing data" but the actual v1 scope (per ADR-013) is 5 deterministic rules with no LLM calls.

**Resolution:** Update S13 summary to accurately reflect v1 scope.

---

### M-14: `~30` Article Threshold in S07 Is Untestable

- **Status:** [ ] Open
- **Affected Specs:** S07
- **Found By:** Requirements Analyst

**Problem:** "Categories exceeding ~30 articles spill into sub-indexes." The tilde makes this untestable.

**Resolution:** Use an exact threshold (e.g., `> 30 articles`).

---

### M-15: Requirements.md Lists `pandas` and `nbconvert` but Specs Use `csv`/`nbformat`

- **Status:** [ ] Open
- **Affected Specs:** `docs/requirements.md`
- **Found By:** Software Architect

**Problem:** Requirements doc was not updated after spec decisions to use lighter dependencies.

**Resolution:** Update `requirements.md` to reflect: `csv` (stdlib) instead of `pandas`, `nbformat` instead of `nbconvert`, lock file at `.agora/agora.lock` not `<wiki_path>/.agora.lock`.

---

## Low Findings

> Nice-to-have improvements. Address during implementation or in follow-up.

### L-01: `AgentResult.relationships` Redundant with Wikilink Extraction

- **Status:** [ ] Open
- **Affected Specs:** S06, S07
- **Found By:** Agent/CLI Expert

**Problem:** S07 already extracts relationships from `[[wikilinks]]` deterministically (ADR-005). The `relationships` field in `AgentResult` is redundant unless it serves a distinct purpose.

**Resolution:** Clarify whether `relationships` is informational (logging/metrics) or operational. If informational only, document it. If redundant, remove it.

---

### L-02: Add `slots=True` to High-Frequency Dataclasses

- **Status:** [ ] Open
- **Affected Specs:** S01, S02, S06, S06a
- **Found By:** Python Expert

**Resolution:** Add `@dataclass(slots=True)` to frequently instantiated types (`SearchResult`, `LLMResponse`, `ConversionResult`, etc.).

---

### L-03: Use `charset-normalizer` Over `chardet`

- **Status:** [ ] Open
- **Affected Specs:** S01, S03
- **Found By:** Python Expert

**Resolution:** Swap `chardet` for `charset-normalizer` (modern replacement, faster, used by `requests`).

---

### L-04: Add `pytest-timeout` to Dev Dependencies

- **Status:** [ ] Open
- **Affected Specs:** S01
- **Found By:** Python Expert

**Resolution:** Add `pytest-timeout>=2.0` to prevent integration tests from hanging in CI.

---

### L-05: Type `metadata: dict[str, Any]` Not Bare `dict`

- **Status:** [ ] Open
- **Affected Specs:** S03
- **Found By:** Python Expert

**Resolution:** Change `metadata: dict` to `metadata: dict[str, Any]` in `ConversionResult`.

---

### L-06: Add `--json` Flag to Read Commands

- **Status:** [ ] Open
- **Affected Specs:** S11, S17, S08
- **Found By:** Agent/CLI Expert

**Resolution:** Add `--json` as a global option or at least to `search`, `status`, `stats`, and `lint` for scriptability.

---

### L-07: `os.unlink` in `atomic_write` Except Block Needs Guard

- **Status:** [ ] Open
- **Affected Specs:** S07
- **Found By:** Python Expert

**Resolution:** Use `contextlib.suppress(FileNotFoundError)` around the `os.unlink(tmp_path)` in the exception handler.

---

### L-08: Consider ADR for Provenance Dual-Authority Model

- **Status:** [ ] Open
- **Affected Specs:** S02
- **Found By:** Software Architect

**Problem:** SQLite is authoritative for file processing state, YAML frontmatter for article provenance. This dual-authority model with startup reconciliation is a non-obvious decision.

**Resolution:** Write ADR-016 documenting the provenance dual-authority model and its crash recovery implications.

---

### L-09: Consider ADR for Agent Tool-Call-Only Output Constraint

- **Status:** [ ] Open
- **Affected Specs:** S06
- **Found By:** Software Architect

**Problem:** The decision that the agent uses exclusively tool calls (no free-text) excludes some LLM providers and shapes the entire agent implementation.

**Resolution:** Write ADR-018 documenting this constraint, its implications, and which providers it excludes.

---

### L-10: Add Pipeline Integration Test Milestone

- **Status:** [ ] Open
- **Affected Specs:** S08, CLAUDE.md
- **Found By:** Project Manager

**Problem:** First time the full pipeline (S03 → S06a → S06 → S07 → S02) runs together is during S08. No explicit integration test milestone.

**Resolution:** Add an integration test milestone after S07 and before Phase 3 in the build sequence.

---

## Missing ADRs

| ADR | Topic | Triggered By | Status |
|-----|-------|-------------|--------|
| ADR-016 | Provenance dual-authority model (SQLite + YAML frontmatter) | L-08 | [ ] Open |
| ADR-017 | `nbformat`/`csv` over `nbconvert`/`pandas` (dependency minimization) | M-15 | [ ] Open |
| ADR-018 | Agent tool-call-only output constraint | L-09 | [ ] Open |
| ADR-019 | Shared pipeline factory pattern | C-01 | [ ] Open |
| ADR-020 | `done → pending` state transition for modified files | C-06 | [ ] Open |

---

## Estimation Notes

Phase 2 bottom-up estimate from the Project Manager review:

| Spec | CLAUDE.md Implied | Reviewed Estimate | Risk Level |
|------|-------------------|-------------------|------------|
| S06a | ~1 week | 1.5 weeks | Medium |
| S06 | ~2 weeks | 2-3 weeks | **High** (most integration points) |
| S07 | ~1 week | 1.5 weeks | Medium |
| S08 | ~1 week | 1.5 weeks | Medium |
| S09 | ~0.5 weeks | 0.5-1 week | Low |
| S10 | ~0.5 weeks | 0.5-1 week | Low |
| **Total** | **7-8 weeks** | **9-10 weeks** | |

The 7-8 week estimate is achievable only if S06 (agent) goes smoothly. S06 is the highest-risk spec — prompt engineering, tool-calling reliability, article matching heuristics, and reflection validation are all areas where iteration is likely. **9-10 weeks is the realistic estimate.**
