# Experts Review Report — Agora Specification Validation

> **Date**: 2026-04-03
> **Reviewers**: Requirements Analyst, Agent/CLI Expert, Project Manager, Python Expert, Software Architect
> **Scope**: `docs/requirements.md` + `docs/specs/S01`–`S21` + `CLAUDE.md`

## Review Panel Summary

| Reviewer             | Critical | Major | Minor | Total |
|----------------------|----------|-------|-------|-------|
| Requirements Analyst | 2        | 14    | 14    | 30    |
| Agent/CLI Expert     | 4        | 8     | 6     | 18    |
| Project Manager      | 3        | 7     | 7     | 17    |
| Python Expert        | 2        | 12    | 9     | 23    |
| Software Architect   | 2        | 9     | 4     | 15    |

After deduplication across reviewers, the findings below represent **73 unique issues**.

---

## Progress Tracker

| Severity | Total | Fixed | Remaining |
|----------|-------|-------|-----------|
| CRITICAL | 10    | 10    | 0         |
| MAJOR    | 34    | 34    | 0         |
| MINOR    | 29    | 4     | 25        |
| **Total**| **73**| **48**| **25**    |

---

## CRITICAL Findings

### S03 — Format Conversion

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| C-01   | S03 is an empty file (0 bytes). The entire format conversion pipeline — PDF, DOCX, HTML, CSV, images via vision LLM — has no specification. S06 depends on it. Blocks the critical path for the full ingest pipeline. | S03 | All 5 reviewers | `[x]` DONE |

### S06 — ReAct Agent

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| C-02   | Agent tool definitions are missing. No tool registry with signatures, return types, or failure modes. The agent's "act" step is a black box. Without defined tools, implementers will either over-engineer or under-engineer. | S06 | Agent/CLI | `[x]` DONE |
| C-03   | No stopping condition or max-iteration limit. No `finish` action, no max loop count, no definition of what "reflect" verifies. A confused LLM can loop indefinitely, burning tokens. | S06 | Agent/CLI, PM | `[x]` DONE |
| C-04   | Article creation vs. update decision logic not specified. "Consults `_index.md`" but no algorithm for matching (exact title? fuzzy? tag overlap?), no merge protocol, no filename generation rules. This is the most important behavioral contract and it's delegated entirely to the LLM with no guardrails. | S06 | Agent/CLI | `[x]` DONE |
| C-05   | S06 scope is too broad for a single spec. Covers LLM client, chunking engine (3 strategies), ReAct loop, conflict resolution, and prompt injection defense — realistically 3–4 implementation units. Highest risk spec in the project. | S06 | PM, Architect | `[x]` DONE |

### S02 — SQLite State

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| C-06   | No WAL mode specified. Daemon writes while CLI commands read — without `PRAGMA journal_mode=WAL`, this causes `SQLITE_BUSY` errors. The single most common SQLite pitfall in long-running Python processes. | S02 | Python, Architect | `[x]` DONE |

### S08 — Daemon Lifecycle

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| C-07   | Daemon concurrency model is completely undefined. No spec defines whether the daemon uses threading, asyncio, or a simple synchronous loop. Watchdog spawns its own thread. Health-check polling (S09) needs concurrency. The interaction between these components is unspecified. | S08 | Python, Architect | `[x]` DONE |

### NFR-12 — Input Sanitization

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| C-08   | NFR-12 (input sanitization) only partially covered. S06 covers prompt injection defense, but file-type allowlisting and executable rejection have no owner. This security-critical behavior needs explicit acceptance criteria — likely in S03 (format conversion entry point). | S03, S06 | Req Analyst, PM | `[x]` DONE |

### Cross-cutting

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| C-09   | No pipeline orchestration owner. The sequence "detect file → convert → check budget → run agent → write wiki → update FTS → update SQLite" is split across S06/S07/S08/S09/S10 with no single spec owning the call graph. | S08 | Architect | `[x]` DONE |
| C-10   | Agent-to-wiki-writer interface undefined. The most critical data handoff in the system — what the agent returns that the wiki writer consumes — has no typed contract, no schema, no data structure. | S06, S07 | Architect, Agent/CLI | `[x]` DONE |

---

## MAJOR Findings

### S06 — ReAct Agent

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-01   | Prompt templates not specified. No system prompt skeleton, no user message template, no expected response format (JSON? Markdown? Tool calls?). This is the most important implementation detail for an LLM-powered agent. | S06 | Agent/CLI | `[x]` DONE |
| M-02   | No structured output parsing strategy. No format defined, no parsing/validation layer, no retry on malformed output. The agent "returns structured output" but the structure is never defined. | S06 | Agent/CLI | `[x]` DONE |
| M-03   | Chunking strategy selection undefined. Three strategies listed (context-aware, map-reduce, hierarchical) but no heuristics for when each is used, no thresholds, no concrete definitions for map-reduce or hierarchical. | S06 | Agent/CLI, Req Analyst | `[x]` DONE |
| M-04   | Chunk sizing formula references undefined component sizes. `system_prompt`, `index_overhead`, and `output_reserve` are used in the formula but never given concrete values or computation methods. | S06 | Req Analyst | `[x]` DONE |
| M-05   | S06 acceptance criteria lack measurable thresholds. "O(1) context" has no concrete ceiling. "Only related articles" has no maximum count. "Never silently resolved" is unverifiable without exhaustive testing. | S06 | PM | `[x]` DONE |
| M-06   | Backlink bidirectionality maintenance is fragile. Writing one article triggers N updates to other articles. No failure/recovery strategy if updating the "other direction" fails. No separation between LLM suggestion and deterministic validation. | S06, S07 | Agent/CLI | `[x]` DONE |
| M-07   | No model fallback or multi-model strategy. Single `llm.model` config field. No vision model routing for Tier 3 images. No fallback list when a provider is down. No task-specific model overrides (cheaper model for lint). | S06, S01 | Agent/CLI | `[x]` DONE |
| M-08   | Cost estimation mechanics unclear. Pre-estimation "rejects before processing if estimate exceeds" but estimating output tokens is unknowable a priori. Local model pricing ($0) not explicit. No reference to litellm's `completion_cost()`. | S10 | Agent/CLI | `[x]` DONE |
| M-09   | LLM garbage output handling incomplete. S09 covers LLM *API* failures but not LLM *output* failures. No validation layer between LLM response and file writes (malformed YAML, hallucinated wikilinks, empty body). | S06, S09 | Agent/CLI | `[x]` DONE |

### S02 — SQLite State

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-10   | No connection management strategy. No specification of single long-lived connection (daemon) vs. per-request (CLI). No mention of `check_same_thread=False`. No context manager pattern for cleanup. | S02 | Python | `[x]` DONE |
| M-11   | No schema version tracking. "Forward-only migrations" policy but no `PRAGMA user_version` or `_meta` table. No way to know if the database needs DDL updates on a new release. | S02 | Python | `[x]` DONE |
| M-12   | Dual source of truth for article provenance. Tracked in both SQLite `files` table and YAML frontmatter `sources` field. No reconciliation mechanism if they diverge after a crash. | S02, S07 | Architect | `[x]` DONE |
| M-13   | SQLite corruption and locking unhandled. No integrity check on startup. No recovery or rebuild-from-filesystem fallback. No busy_timeout specified. | S02 | Architect | `[x]` DONE |

### S07 — Wiki Structure

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-14   | FTS index update ownership ambiguous. S02 creates the `search_fts` table. S11 says "rebuilt incrementally on each article write." S07 does writes but never mentions FTS. No single owner for the population trigger. | S02, S07, S11 | PM, Architect | `[x]` DONE |
| M-15   | Cross-file write atomicity missing. Agent writes article + updates `_index.md` + updates `_categories.md` + updates backlinks. Atomic writes are per-file only. A crash mid-operation leaves the system inconsistent. No transactional batch mechanism. | S07 | Architect | `[x]` DONE |
| M-16   | Crash recovery gap between wiki write and SQLite state update. File stays `processing` in SQLite after articles are on disk. Reprocessing is idempotent (safe) but metrics/cost double-count. | S07, S02 | Architect | `[x]` DONE |

### S08 — Daemon Lifecycle

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-17   | Daemonization mechanism unspecified. No mention of `python-daemon`, double-fork, systemd, or PID file location. Cross-platform daemon behavior is notoriously tricky. | S08 | Req Analyst, PM, Python | `[x]` DONE |
| M-18   | Daemon PID file management not specified. `agora stop` needs a PID to send signals. S04 covers the write lock but not the daemon's own PID storage and checking. | S08 | Req Analyst | `[x]` DONE |
| M-19   | Race condition: catch-up scan completes before watchdog starts. Files added to `raw/` in the gap are missed entirely. Watchdog should start *before* catch-up scan. | S08 | Python | `[x]` DONE |
| M-20   | Watchdog event deduplication/debouncing not specified. `watchdog` fires multiple events per file save. Without debouncing, same file enqueued multiple times. Mid-write hashing produces incorrect hashes. | S08 | Python | `[x]` DONE |
| M-21   | Phase 2 is sequential, not parallel. Dependency chain is S06→S07→S08→S09. Only S10 can run in parallel. The phase diagram implies parallelism that does not exist. | S08, S09 | PM | `[x]` DONE |

### S09 — Error Handling

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-22   | S09 error classification underspecified. Lists examples (network, rate limit = transient; invalid key = permanent) but no complete taxonomy. No mapping of litellm exception types (`RateLimitError`, `AuthenticationError`, etc.) to categories. | S09 | PM, Agent/CLI, Python | `[x]` DONE |
| M-23   | S09 depends on S08 but both are Phase 2. S08 must be built first, making S09 effectively the last Phase 2 spec. | S09 | PM | `[x]` DONE |

### S03 — Format Conversion

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-24   | Vision LLM pipeline (Tier 3 images) completely unspecified. No spec addresses how to detect a vision model is needed, which endpoint to use, or how the description flows into the ReAct loop. Blurs S03/S06 boundary. | S03 | Req Analyst, Architect | `[x]` DONE |
| M-25   | Format conversion has no plugin/registry architecture. No converter registry pattern (extension→handler mapping). Adding `.epub` support would require modifying core pipeline code. | S03 | Architect | `[x]` DONE |

### S01 — Project Scaffolding

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-26   | No `pyproject.toml` specification. No build backend, entry points, Python version constraint (>=3.11 recommended), or dependency version ranges. | S01 | Python | `[x]` DONE |
| M-27   | No dependency version constraints anywhere. Libraries like `pypdf` (renamed from PyPDF2) and `nbconvert` have had breaking API changes across major versions. | S01 | Python | `[x]` DONE |
| M-28   | No typed config model specified. No pydantic `BaseModel` or dataclass for config. Risks raw dict access with typo-prone key lookups and no validation. | S01 | Python | `[x]` DONE |

### S04 — File Locking

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-29   | Custom PID-based lock instead of `filelock` library. Reinvents the wheel. `filelock` (PyPI) handles cross-platform advisory locking, atomic acquire/release, and timeout natively. | S04 | Python | `[x]` DONE |

### S07 — Atomic Writes

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-30   | Atomic write pattern incomplete. No `os.fsync()` before rename (required for durability). No same-filesystem guarantee for temp file. Uses `os.rename()` which fails on Windows if target exists — should be `os.replace()`. | S07 | Python | `[x]` DONE |

### CLI — Cross-cutting

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-31   | Exit codes not defined for any CLI command. No POSIX-standard codes. Blocks scripting and CI integration. | S01 | Agent/CLI | `[x]` DONE |
| M-32   | Stdin/stdout/stderr conventions not defined. No `--json` flag for scriptable output. No specification of data-to-stdout vs. status-to-stderr. | S01 | Agent/CLI | `[x]` DONE |
| M-33   | `agora process <file>` / `agora process --all` not specified. Mentioned in requirements but no spec owns this command. Unclear if it needs the daemon, acquires the lock, or respects budgets. | S08 or new | Req Analyst, Agent/CLI | `[x]` DONE |

### Testing

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-34   | No test infrastructure specification. FR-18 says "unit, integration, golden-file tests" but no spec defines: test directory structure, `conftest.py` fixtures, LLM mock strategy, CI config, or coverage targets. | S01 | Python, Req Analyst | `[x]` DONE |

### Requirements.md

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-35   | Cross-reference error: line ~334 says "FR-08" but should be FR-21 (answer persists into wiki). | requirements.md | Req Analyst | `[x]` DONE |
| M-36   | Cross-reference error: line ~314 says "FR-09" but should be FR-23 (lint flags categories). | requirements.md | Req Analyst | `[x]` DONE |
| M-37   | Cross-reference error: line ~346 says "NFR-15" but should be NFR-10 (forward-only migrations). | requirements.md | Req Analyst | `[x]` DONE |
| M-38   | NFR-15 (web search) is an orphan requirement. "Should" priority but no spec covers it. Needs a spec (in S06 as an agent tool) or explicit deferral. | requirements.md | Req Analyst, Agent/CLI | `[x]` DONE |
| M-39   | "O(1) context per operation" (NFR-03) is imprecise. `_index.md` grows with wiki size — actually O(N). Should be restated as "bounded context" with a concrete token ceiling. | requirements.md | Req Analyst | `[x]` DONE |
| M-40   | NFR-03 (O(1) context) is not testable as stated. No concrete threshold or measurement method. Testable version: "context tokens per operation must not exceed X regardless of wiki size." | requirements.md | Req Analyst | `[x]` DONE |

### Dependencies

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-41   | `pandas` is ~150MB+ for CSV reading. The `csv` stdlib module handles this. `pandas` pulls in `numpy` for no benefit. Should be dropped or made an optional extra. | S03 | Python | `[x]` DONE |

### S13 — Lint

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-42   | S13 (Lint) has open-ended scope. "Detect cross-article inconsistencies," "impute missing data," and "suggest follow-up questions" are each unbounded. No fixed v1 rule set — risk of indefinite expansion. | S13 | PM | `[x]` DONE |

### Filesystem

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| M-43   | No handling for filesystem failures. Disk full, network mount unavailable, `os.replace()` failure — none addressed. Atomic write protects against partial writes but not write failures themselves. | S07, S09 | Architect | `[x]` DONE |

---

## MINOR Findings

### Requirements.md

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-01   | Cross-reference error: line ~361 says "FR-29" but should be FR-19 (structured metrics). | requirements.md | Req Analyst | `[ ]` TODO |
| m-02   | NFR-06 (no article version history) is an orphan requirement. Should be added as a negative acceptance criterion in S07. | requirements.md, S07 | Req Analyst | `[ ]` TODO |
| m-03   | NFR-04 (LLM is sole author) is not testable as stated. "Human rarely touches wiki" is a usage pattern. Testable: "all wiki writes go through the agent's write path." | requirements.md | Req Analyst | `[ ]` TODO |
| m-04   | FR-06 (reason before acting) is difficult to test. No observable criterion for "reasoning step." Testable: "each action preceded by a logged reasoning step with classification and plan." | requirements.md | Req Analyst | `[ ]` TODO |
| m-05   | Confidence scoring not deterministically testable. Three-tier definitions rely on LLM judgment. Golden-file tests with canned inputs could verify expected levels. | requirements.md | Req Analyst | `[ ]` TODO |
| m-06   | FR-23 (lint passes) has no success criteria. No definition of "consistent" or pass/fail threshold. | requirements.md, S13 | Req Analyst | `[ ]` TODO |

### S04 — File Locking

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-07   | S04 contradicts itself on stale lock behavior. Says both "stale lock detection" and "lock is never forcibly broken." Stale detection IS a form of breaking. Needs clarification that stale detection is the sole exception. | S04 | Req Analyst | `[ ]` TODO |
| m-08   | Lock semantics for concurrent CLI not fully specified. Two simultaneous CLI commands (e.g., `process` + `retract`). Second command: blocks? fails? queues? Only timeout behavior from CLI-waits-for-daemon is defined. | S04 | Architect | `[ ]` TODO |

### S16 — Dry-Run

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-09   | S16 dry-run is classified as read-only but writes to the budgets table (tokens consumed still count). Lock coordination should acknowledge this. | S16 | Req Analyst | `[ ]` TODO |
| m-10   | Dry-run testability requires a write abstraction layer. If writes are scattered (`open()` calls), there's no single mock point. A `WikiWriter` class (S07) replaced by `DryRunWriter` (S16) is needed. | S16, S07 | Python | `[ ]` TODO |

### S17 — Utility Commands

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-11   | `agora config set` is a write operation but bypasses the write lock (classified as read-only in S04). Race condition if daemon reads config while CLI writes it. | S17, S04 | Req Analyst | `[ ]` TODO |
| m-12   | `agora config set` validation rules unspecified. No behavior for invalid keys, invalid values, type coercion, or nested key notation. | S17 | Req Analyst | `[ ]` TODO |
| m-13   | S17 bundles three unrelated commands (config, stats, logs). Pragmatic but a developer might reasonably split. | S17 | PM | `[ ]` TODO |
| m-14   | S17 could be Phase 2 or late Phase 1. Only depends on S01, S02, S05 (all Phase 1). `agora config` is useful for developer workflow during the entire build. | S17 | PM | `[ ]` TODO |

### S07 — Wiki Structure

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-15   | S07 init behavior (category seeding) overlaps with S01's ownership of `agora init`. Unclear which spec is responsible. | S07, S01 | PM | `[ ]` TODO |
| m-16   | Category seed format unspecified. S07 says "agora init seeds categories from `categories.seed` config" but does not define the format of seed entries or mapping to `_categories.md`. | S07 | Req Analyst | `[ ]` TODO |
| m-17   | S07 has dual responsibility — wiki writer (I/O) and wiki schema (data contract). The schema is depended on by many specs; the writer is one implementation. Could benefit from separation. | S07 | Architect | `[ ]` TODO |
| m-18   | Atomic writes cross-cutting ownership. S07 owns the pattern, but S13, S14, S15 all modify wiki files and list NFR-09. Implied they reuse S07's utilities but never stated. | S07 | PM | `[ ]` TODO |

### S08 — Daemon Lifecycle

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-19   | Daemon status reporting overlap between S08 (`agora status`) and S17 (`agora stats`). Both surface overlapping data. Boundary is reasonable but worth noting for implementers. | S08, S17 | PM | `[ ]` TODO |
| m-20   | Signal handling semantics should be documented. `signal.signal()` handlers run on main thread only — if blocked on `litellm.completion()`, signal deferred until call returns. This is fine for "finish current file" but needs explicit documentation. | S08 | Python | `[ ]` TODO |

### S09 — Error Handling

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-21   | litellm error taxonomy not mapped. S09 should explicitly classify litellm exceptions (`RateLimitError`, `AuthenticationError`, `ServiceUnavailableError`, etc.) into transient/permanent buckets. | S09 | Agent/CLI, Python | `[x]` DONE |

### S10 — Token Budgets

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-22   | S10 could be built in Phase 1. Only depends on S01 and S02 (both Phase 1). Placing it earlier would unblock development. | S10 | PM | `[ ]` TODO |
| m-23   | Budget tracking enforcement coordination between S10 (detects exhaustion) and S08 (controls daemon loop) is an integration concern. Acknowledged via cross-references but worth noting. | S10, S08 | PM | `[ ]` TODO |

### S11 — Search

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-24   | "Top N by relevance" in Q&A is undefined. N is never specified or made configurable. | S11, S12 | Req Analyst | `[ ]` TODO |
| m-25   | FTS index can drift from filesystem (crash after article write but before FTS update). No `search --reindex` command or automatic reindex on startup. | S11 | Architect | `[ ]` TODO |

### S13 — Lint

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-26   | Backlink discovery algorithm not specified. "Links to articles created after the referrer" — mechanism undefined. Does the agent re-scan every article body? | S13 | Req Analyst | `[ ]` TODO |

### S14, S15 — Retraction & Archive

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-27   | Partial failure during multi-article operations (lint, retract, archive). No transactional rollback. Idempotent re-run is the implicit recovery strategy but not documented. | S13, S14, S15 | Architect | `[ ]` TODO |

### S18 — Wiki Language

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-28   | S18 could be Phase 3 instead of Phase 4. Only depends on S01 and S06. Trivial prompt modification. | S18 | PM | `[ ]` TODO |

### S19 — Dashboard

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-29   | `rich` vs `textual` undecided. Two very different architectural choices. `rich` (static) is simpler; `textual` (interactive TUI) is substantially more complex. | S19 | PM, Python | `[ ]` TODO |

### S20 — Sidecar Metadata

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-30   | Sidecar metadata loading point unclear. When does sidecar get loaded — during format conversion (S03)? Before agent (S06)? No defined integration point. | S20 | Architect | `[ ]` TODO |

### Dependencies & Tooling

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-31   | `nbconvert` is heavyweight — pulls in Jupyter's full dependency tree. `nbformat` + custom renderer is lighter. Should be an optional extra. | S03 | Python | `[x]` DONE |
| m-32   | No CLI framework specified. 14+ subcommands with `argparse` is verbose. `click` or `typer` would be more Pythonic. | S01 | Python | `[ ]` TODO |
| m-33   | No `pathlib` prescription across specs. File manipulation should use `pathlib.Path` over `os.path`. | cross-cutting | Python | `[ ]` TODO |
| m-34   | Logging rotation handler not named. S05 describes rotation by size/count but doesn't prescribe `RotatingFileHandler` from stdlib. | S05 | Python | `[ ]` TODO |
| m-35   | Help text not specified for CLI commands. None of the specs mention `--help` output. Implicit with click/typer but should be noted. | S01 | Agent/CLI | `[ ]` TODO |

### Extensibility

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-36   | Tier 4 (future formats: .epub, git repos, audio) has no extensibility design. Acceptable for v1 but no forward-looking plugin architecture. | S03 | Req Analyst | `[x]` DONE |
| m-37   | No extension point for custom agent tools. Adding web search or other capabilities requires modifying S06 internals. | S06 | Architect | `[ ]` TODO |

### Miscellaneous

| ID     | Finding | Spec | Flagged By | Status |
|--------|---------|------|------------|--------|
| m-38   | Duplicate detection behavior underspecified. "Same hash = duplicate, skipped" — but "skipped" is undefined. Logged? Status set to `done`? No-op? | S02 | Req Analyst | `[ ]` TODO |
| m-39   | Confidence scoring relies on subjective LLM judgment ("credible source but unverified"). Inherently subjective but acceptable for LLM-authored system. Note for implementers. | S06 | Req Analyst | `[ ]` TODO |
| m-40   | `_index.md` context size unbounded. Sub-index spill at ~30 articles helps, but master index grows with wiki size. Should define max index content loaded into context. | S06, S07 | Agent/CLI | `[x]` DONE |
| m-41   | No concurrency model for the agent itself. Current design is sequential (fine for v1), but architecture should not preclude future parallelism. | S06 | Agent/CLI | `[ ]` TODO |
| m-42   | `agora process <file>` semantics underspecified even in requirements. Does it require the daemon? Acquire the lock? Respect budgets? | S08 | Agent/CLI | `[ ]` TODO |
| m-43   | Phase 4 is a grab bag. Unrelated items (utility commands, language, dashboard, sidecar, output formats) with widely varying complexity. S18 is trivial; S19 is substantial. | cross-cutting | PM | `[ ]` TODO |

---

## Recommended Fix Order

### Wave 1 — Unblock the Critical Path
1. **Write S03** (Format Conversion) — converter protocol, registry, file-type allowlist, vision routing, golden-file fixtures
2. **Expand S06** into sub-specs — S06a (LLM client + chunking), S06b (ReAct loop + tool registry + stopping conditions + prompt templates)
3. **Define interface contracts** — typed `AgentResult` (S06→S07), converter output (S03→S06), daemon→agent invocation
4. **Fix S02** — add WAL mode, `busy_timeout`, `user_version`, connection management

### Wave 2 — Stabilize Foundation
5. **Fix S08** — concurrency model, watchdog-before-catch-up, debouncing, daemonization mechanism, PID management
6. **Fix S01** — `pyproject.toml`, Python >=3.11, dependency bounds, optional extras, CLI framework, test infrastructure
7. **Create S00-conventions.md** — `pathlib`, `pydantic` config, `filelock`, `os.replace()`, `RotatingFileHandler`, exit codes, output channels
8. **Fix S04** — adopt `filelock`, clarify stale detection semantics

### Wave 3 — Tighten Specs
9. **Fix requirements.md** — 4 cross-reference errors, tighten O(1) claim, assign/defer NFR-15, measurable thresholds
10. **Fix S09** — complete error taxonomy with litellm exception mapping
11. **Fix S07** — `WikiWriter` abstraction, fsync, `os.replace()`, FTS trigger ownership, cross-file write plan
12. **Bound S13** — define fixed v1 lint rule set

### Wave 4 — Polish & Phase Adjustments
13. **Adjust phase assignments** — S17 to Phase 2, S10 to Phase 1, S18 to Phase 3
14. **Document Phase 2 critical path** — S06→S07→S08→S09 (sequential)
15. **Resolve remaining minors** — m-01 through m-43

---

## Appendix A — Dependency Graph

```
Phase 1 — Foundation
  S01 (Config/Scaffolding)         [no deps]
    ├──> S02 (SQLite State)
    ├──> S03 (Format Conversion)   [EMPTY - CRITICAL]
    ├──> S04 (File Locking)
    └──> S05 (Logging)

Phase 2 — Core Pipeline (SEQUENTIAL critical path)
  S06a (LLM Client & Chunking)    [S01]
  S06 (ReAct Agent)                [S01, S02, S03, S06a]
    └──> S07 (Wiki Structure)      [S01, S06]
           └──> S08 (Daemon)       [S01, S02, S04, S06, S07]
                  └──> S09 (Errors)[S01, S02, S08]
  S10 (Token Budgets)              [S01, S02]  ← parallel with S06+

Phase 3 — Features (mostly parallel)
  S11 (Search/FTS)                 [S02, S07]
  S12 (Q&A)                        [S06, S11]
  S13 (Lint)                       [S06, S07, S04]
  S14 (Retraction)                 [S02, S06, S07, S04]
  S15 (Archive)                    [S07, S04]
  S16 (Dry-Run)                    [S06, S07]

Phase 4 — Polish
  S17 (Utility Commands)           [S01, S02, S05]  ← could be Phase 2
  S18 (Wiki Language)              [S01, S06]        ← could be Phase 3
  S19 (Dashboard)                  [S08, S10, S05, S13, S12]
  S20 (Sidecar Metadata)           [S06, S03]
  S21 (Output Formats)             [S12, S06]
```

## Appendix B — Risk Matrix

```
                         IMPACT
                 Low          Medium          High
            +------------+------------+------------+
     High   |            | S13 Lint   | S06 Agent  |
            |            | S08 Daemon | S03 Format |
 LIKELIHOOD |            |            |  (empty!)  |
            +------------+------------+------------+
     Med    | S19 Dash   | S09 Errors | S07 Wiki   |
            | S18 Lang   | S14 Retract|            |
            +------------+------------+------------+
     Low    | S17 Utils  | S15 Archive| S02 SQLite |
            | S20 Sidecar| S16 DryRun |            |
            | S21 Output | S12 Q&A    |            |
            | S05 Logging| S11 Search |            |
            +------------+------------+------------+
            | S01 Config |            |            |
            | S04 Locking|            |            |
            | S10 Budgets|            |            |
            +------------+------------+------------+
```
