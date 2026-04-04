# S02 — SQLite State Layer

## Summary

Implement the SQLite database at `.agora/state.db` with the `files`, `metrics`, `budgets`, and `search_fts` tables. Provide a data access layer for file state tracking, SHA-256 deduplication, and the per-file state machine (`pending` → `processing` → `done` | `failed`).

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-04 | SHA-256 change detection — skip unchanged files, re-ingest modified, deduplicate identical content | Must |

## Depends On

- **S01** — config provides database path and project root

## Design References

- **SQLite State Schema**: `docs/requirements.md` — SQLite State Schema section (full table definitions, indexes)
- **Incremental Processing**: `docs/requirements.md` — Incremental Processing section
- **Content Update Strategy**: `docs/requirements.md` — Content Update Strategy section

## Acceptance Criteria

- [ ] Database created at `.agora/state.db` on first access
- [ ] `files` table: `id`, `path`, `sha256`, `status`, `error`, `retries`, `created_at`, `updated_at`
- [ ] `metrics` table: `id`, `file_id`, `tokens_input`, `tokens_output`, `estimated_cost_usd`, `processing_time_ms`, `articles_created`, `articles_updated`, `timestamp`
- [ ] `budgets` table: `id`, `scope`, `window_start`, `tokens_used`, `cost_usd`
- [ ] `search_fts` FTS5 virtual table: `article_path`, `title`, `tags`, `categories`, `body` (tokenizer: `porter unicode61`)
- [ ] Indexes on: `files(sha256)`, `files(status)`, `metrics(file_id)`, `budgets(scope, window_start)`
- [ ] SHA-256 hashing utility: compute hash for any file path
- [ ] State transitions enforced: `pending` → `processing` → `done`/`failed`
- [ ] Duplicate detection: same hash across any path is identified
- [ ] Tests: unit tests for schema creation, state transitions, hash computation, duplicate detection

## NFRs Applied

- **NFR-08** — Processing state tracked in SQLite
- **NFR-10** — Schema forward-only (no retroactive migrations)
