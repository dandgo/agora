# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this directory.

## Purpose

Format conversion layer that normalizes raw input files into plain markdown before the ReAct agent processes them. Also the enforcement point for the file-type allowlist (NFR-12).

## Module Map

```
__init__.py       — public API: Converter, ConversionResult, ConversionMetadata, get_converter, validate_file, load_sidecar
base.py           — Converter protocol, ConversionResult dataclass (slots=True), ConversionMetadata TypedDict (total=False)
registry.py       — CONVERTER_REGISTRY dict (extension -> instance), get_converter() case-insensitive lookup
security.py       — validate_file(): empty, oversized, double-extension, unsupported extension, executable bit checks
_encoding.py      — read_text(): UTF-8 first, charset-normalizer fallback
sidecar.py        — load_sidecar(): parses .meta.yaml alongside raw files, merges into ConversionMetadata
tier1.py          — MarkdownConverter, PlainTextConverter, HTMLConverter (native formats)
tier2.py          — PDFConverter, DocxConverter, CSVConverter, JSONConverter, NotebookConverter (library-based)
tier3.py          — VisionConverter (Phase 1 placeholder — returns deferred message, no LLM call)
```

## Key Patterns

- **Converter protocol**: `convert(Path) -> ConversionResult` + `supported_extensions() -> set[str]`. Dependencies injected at construction, not at call time.
- **Registry is the allowlist**: `CONVERTER_REGISTRY.keys()` defines the set of accepted extensions. `validate_file()` checks against it.
- **Validation runs before conversion**: Pipeline order is `validate_file()` -> `get_converter()` -> `converter.convert()` -> `load_sidecar()`.
- **ConversionMetadata is total=False**: All fields optional. Consumers must use `.get()` or `in` checks, never direct indexing.
- **tier2.py has file-level pyright suppressions** for `reportUnknownVariableType`, `reportUnknownMemberType`, `reportUnknownArgumentType` because nbformat, python-docx, and `json.loads` return untyped objects.
- **No pandas, no nbconvert**: CSV uses stdlib `csv`, notebooks use `nbformat` directly. AST-verified in tests.
- **Sidecar never causes rejection**: Malformed `.meta.yaml` logs a warning and returns empty metadata.
