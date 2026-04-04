# ADR-017: Lightweight Format Conversion Dependencies

**Status**: Accepted
**Date**: 2026-04-04
**Findings**: M-15

## Context

The initial requirements document listed `pandas` for CSV conversion and `nbconvert` for Jupyter notebook conversion. Both are heavy dependencies: `pandas` adds ~150MB to the install, and `nbconvert` pulls in much of the Jupyter dependency tree.

## Decision

Use lightweight alternatives:
- **CSV**: Python's stdlib `csv` module with `csv.DictReader`, rendered as markdown tables. Sufficient for the read-and-render use case.
- **Jupyter notebooks**: `nbformat` for parsing (read cells, metadata) with a custom renderer for code/markdown/output cells. Avoids the Jupyter dependency tree entirely.

## Consequences

- Install size reduced by ~200MB compared to `pandas` + `nbconvert`
- `pip install agora-kb` is fast and lightweight
- CSV handling is limited to basic table rendering (no dataframe operations) — sufficient for v1
- Notebook rendering is custom code rather than using nbconvert's battle-tested converters, but the rendering logic is simple (code → fenced blocks, markdown → pass-through, output → blockquotes)
