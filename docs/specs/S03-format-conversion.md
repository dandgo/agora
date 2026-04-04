# S03 — Format Conversion

## Summary

Implement the format conversion layer that normalizes raw input files into plain markdown before the ReAct agent processes them. Defines a converter registry mapping file extensions to handler functions, enforces the file-type allowlist (NFR-12), and handles the three active format tiers: Native (direct read), Conversion (Python libraries), and Vision (LLM-based image description). This is the entry point for all raw content and the enforcement point for input sanitization.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-05 | Agent produces structured wiki `.md` from raw content (conversion is the prerequisite) | Must |
| NFR-12 | Input sanitization: allowlisted file types, reject executables | Must |

## Depends On

- **S01** — config for LLM provider/model (vision tier), file paths, allowlist overrides
- **S02** — SQLite state for recording conversion failures

## Design References

- **Supported Input Formats**: `docs/requirements.md` — Supported Input Formats table (Tiers 1–4)
- **Tech Stack**: `docs/requirements.md` — Format conversion libraries
- **Testing Strategy**: `docs/requirements.md` — Golden-file tests for format conversion
- **Security**: `docs/requirements.md` — Input sanitization (NFR-12)

## Architecture

### Converter Protocol

All converters implement a common interface:

```python
from pathlib import Path
from typing import Protocol

class ConversionMetadata(TypedDict, total=False):
    """Typed metadata fields that converters may populate.
    
    P-01 note: All fields are optional at the type level because field
    availability depends on the converter (e.g., PDFConverter always knows
    page_count, CSVConverter always knows word_count, but neither field is
    universal). Consumers must check for field presence at runtime. A
    per-converter TypedDict refinement could be added in v2 for stricter
    static analysis.
    """
    title: str
    author: str
    page_count: int
    word_count: int
    dimensions: tuple[int, int]  # (width, height) for images
    language: str
    # Sidecar fields (merged from .meta.yaml by S20 hook)
    source_url: str
    source_type: str
    priority: str              # "high" | "normal" | "low"
    relates_to: list[str]
    notes: str

@dataclass(slots=True)
class ConversionResult:
    """Output of a format converter."""
    content: str                   # markdown text
    metadata: ConversionMetadata   # typed metadata (converter-extracted + sidecar)
    warnings: list[str]            # non-fatal issues encountered during conversion

class Converter(Protocol):
    def convert(self, path: Path) -> ConversionResult: ...
    def supported_extensions(self) -> set[str]: ...
```

**Initialization pattern:** Converters that require external dependencies (e.g., `VisionConverter` needs `LLMClient`) receive them at construction time, not at call time. The converter registry initializes each converter with its dependencies:

```python
# Registry initialization (at pipeline startup)
llm_client = LLMClient(config.llm)  # from S06a
CONVERTER_REGISTRY = {
    ".md": MarkdownConverter(),
    ".pdf": PDFConverter(),
    ".png": VisionConverter(llm_client=llm_client),
    # ... etc
}
```

The `Converter` protocol's `convert(path)` method signature is unchanged — dependencies are injected at construction, not at call time. This keeps the protocol simple while supporting converters with external dependencies.

### Converter Registry

A registry maps file extensions to converter instances. The registry is the single lookup point used by the ingest pipeline (S08) to resolve which converter handles a given file.

```python
# Registry maps extensions to converter INSTANCES (not classes).
# Converters requiring dependencies receive them at construction time.
CONVERTER_REGISTRY: dict[str, Converter] = {
    # Tier 1 — Native
    ".md": MarkdownConverter(),
    ".txt": PlainTextConverter(),
    ".html": HTMLConverter(),
    # Tier 2 — Conversion
    ".pdf": PDFConverter(),
    ".docx": DocxConverter(),
    ".csv": CSVConverter(),
    ".json": JSONConverter(),
    ".ipynb": NotebookConverter(),
    # Tier 3 — Vision (initialized with LLMClient at pipeline startup)
    ".png": VisionConverter(llm_client=llm_client),
    ".jpg": VisionConverter(llm_client=llm_client),
    ".jpeg": VisionConverter(llm_client=llm_client),
    ".svg": VisionConverter(llm_client=llm_client),
}
```

Unregistered extensions are rejected at the allowlist check before reaching the registry.

### Tier Details

**Tier 1 — Native** (direct read / tag stripping):

| Extension | Library | Behavior |
|-----------|---------|----------|
| `.md` | None (stdlib) | Read as-is. Strip YAML frontmatter if present (return in `metadata`). |
| `.txt` | None (stdlib) | Read as-is. Wrap in a single markdown section. |
| `.html` | `beautifulsoup4` | Strip tags, preserve heading structure, extract links. `BeautifulSoup(content, "html.parser").get_text()` with structure preservation. |

**Tier 2 — Conversion** (Python libraries):

| Extension | Library | Behavior |
|-----------|---------|----------|
| `.pdf` | `pypdf >= 4.0` | Extract text page-by-page. Preserve heading hierarchy where detectable. Metadata from PDF info dict. |
| `.docx` | `python-docx >= 1.0` | Extract paragraphs with heading levels. Preserve bold/italic as markdown. Tables as markdown tables. |
| `.csv` | `csv` (stdlib) | Read with `csv.DictReader`. Render as a markdown table. Include row count and column names in metadata. **Not `pandas`** — stdlib is sufficient and avoids a ~150MB dependency. |
| `.json` | `json` (stdlib) | Pretty-print as a fenced code block. If array-of-objects, also render as markdown table. |
| `.ipynb` | `nbformat >= 5.0` | Parse with `nbformat.read()`. Render code cells as fenced blocks, markdown cells as-is, output cells as blockquotes. **Not `nbconvert`** — `nbformat` is lighter; custom renderer avoids Jupyter dependency tree. |

**Tier 3 — Vision** (LLM-based):

| Extension | Library | Behavior |
|-----------|---------|----------|
| `.png`, `.jpg`, `.jpeg`, `.svg` | `litellm` (vision model) | Send image to a vision-capable LLM with a structured prompt. Returns markdown description. |

Vision conversion requires a separate LLM call during the conversion phase (before the ReAct agent runs). The vision model is configured via `llm.vision_model` in settings (falls back to `llm.model` if not set). The prompt is fixed (not user-configurable):

```
Describe this image in detail. Extract:
1. A concise title
2. Key concepts and entities
3. Relationships between concepts
4. Any text visible in the image

Format your response as markdown with a heading and structured sections.
```

**Phase dependency:** Tier 3 (Vision) requires S06a's `LLMClient` for LLM calls. Since S06a is Phase 2, Tier 3 cannot be fully implemented in Phase 1. During Phase 1, implement the `VisionConverter` class with the correct interface but skip the LLM call — return a placeholder `ConversionResult` with `content = "[Vision conversion deferred — requires S06a LLMClient]"` and a warning. The actual LLM integration is completed when S06a is available.

**Tier 4 — Future** (not implemented in v1):

`.epub`, git repos, audio. The converter registry pattern makes future additions a single-file change: implement `Converter`, register extensions.

### File-Type Allowlist (NFR-12)

The allowlist is the **first check** before any conversion logic runs:

1. Extract the file extension (case-insensitive, e.g., `.PDF` → `.pdf`).
2. Check against the allowlist: the set of keys in `CONVERTER_REGISTRY`.
3. **Reject** if the extension is not in the allowlist.
4. **Reject** if the file has an executable bit set (`os.access(path, os.X_OK)`). **Windows fallback**: `os.X_OK` is unreliable on Windows (always returns `True` for readable files). On Windows (`sys.platform == "win32"`), supplement with extension-based executable detection: reject files whose final extension is in `{".exe", ".bat", ".cmd", ".ps1", ".sh", ".com", ".msi", ".scr"}`.
5. **Reject** files with double extensions that hide executables (e.g., `file.pdf.exe`). The double-extension check examines `Path(name).suffixes` — if any suffix is in the executable extension set, reject.
6. Log rejected files at `WARNING` level with the reason.
7. Record rejection in SQLite: set file status to `failed` with error message `"rejected: <reason>"`.

The allowlist is not user-configurable in v1. Extending it requires adding a converter to the registry.

### Error Handling

| Scenario | Behavior |
|----------|----------|
| Corrupt file (e.g., encrypted PDF, malformed DOCX) | Catch library-specific exceptions. Set file status to `failed` with error detail. Log at `ERROR`. Do not retry (permanent failure). |
| Empty file (0 bytes) | Reject immediately. Status `failed`, error `"empty file"`. |
| File too large (> configurable `max_file_size_mb`, default 50MB) | Reject before reading. Status `failed`, error `"exceeds size limit"`. |
| Password-protected PDF | `pypdf` raises `PdfReadError`. Treat as permanent failure. |
| Vision LLM failure | Follows S09 retry logic (transient = retry with backoff; permanent = fail). |
| Encoding detection failure | Attempt UTF-8, then fall back to `charset-normalizer` detection via `from charset_normalizer import from_bytes` (for `.txt`, `.html`, `.csv`). If undecodable, set status `failed`. |

### Output Contract

The `ConversionResult` returned by any converter is the input to S06 (ReAct Agent). The agent receives:

- `content`: normalized markdown string (no frontmatter — that's the agent's job)
- `metadata`: dict with converter-extracted info (varies by format — title, author, page count, dimensions, etc.)
- `warnings`: list of non-fatal issues (e.g., "3 pages had no extractable text")

### Sidecar Metadata Hook

S20 defines optional `.meta.yaml` sidecar files that provide hints to the agent. The conversion pipeline includes a sidecar loading hook:

1. After format conversion completes, check for `<raw_file_path>.meta.yaml` alongside the raw file.
2. If found, parse the YAML and merge its fields into `ConversionResult.metadata`.
3. If the YAML is malformed, log a warning and continue without sidecar data.
4. If not found, `ConversionResult.metadata` contains only converter-extracted info.

This hook is the integration point for S20. **Validation boundary:** S03 performs raw YAML parse + merge only (no schema validation of sidecar field values in Phase 1). When S20 (Phase 4) is built, it registers a validation callback into S03's sidecar hook that validates field values (`priority`, `source_type`, `relates_to`, `source_url`) after YAML parse and before merge into `ConversionMetadata`. Until S20 is implemented, the hook performs raw merge with no field-level validation. S03 never rejects a file due to sidecar content.

## Acceptance Criteria

- [ ] `Converter` protocol defined with `convert(Path) -> ConversionResult` and `supported_extensions() -> set[str]`
- [ ] `ConversionResult` dataclass with `content: str`, `metadata: ConversionMetadata`, `warnings: list[str]`
- [ ] `ConversionMetadata` TypedDict with optional typed fields: `title`, `author`, `page_count`, `word_count`, `dimensions`, `language`, plus sidecar fields (`source_url`, `source_type`, `priority`, `relates_to`, `notes`). **Usage note**: All fields are optional (`total=False`), so consumers must use `.get()` or `in` checks for field access, not direct key indexing.
- [ ] Converter registry maps extensions to converter instances; single lookup function `get_converter(ext) -> Converter | None`
- [ ] **Tier 1**: `MarkdownConverter`, `PlainTextConverter`, `HTMLConverter` implemented
- [ ] **Tier 2**: `PDFConverter`, `DocxConverter`, `CSVConverter`, `JSONConverter`, `NotebookConverter` implemented
- [ ] **Tier 3**: `VisionConverter` implemented; uses `litellm` with vision-capable model; config key `llm.vision_model` with fallback to `llm.model`
- [ ] File-type allowlist enforced: unregistered extensions rejected before conversion
- [ ] Executable bit check: files with `os.X_OK` rejected. On Windows, supplement with extension-based detection (`.exe`, `.bat`, `.cmd`, `.ps1`, `.sh`, `.com`, `.msi`, `.scr`).
- [ ] Double-extension check: files like `*.pdf.exe` rejected
- [ ] Empty files (0 bytes) rejected
- [ ] File size limit enforced (configurable `max_file_size_mb`, default 50MB)
- [ ] Rejected files logged at `WARNING` and recorded as `failed` in SQLite
- [ ] Corrupt/unreadable files caught per-library and recorded as permanent failures
- [ ] Encoding detection: UTF-8 first, `charset-normalizer` fallback (`from charset_normalizer import from_bytes`) for text-based formats
- [ ] CSV conversion uses `csv` stdlib (not `pandas`)
- [ ] Notebook conversion uses `nbformat` (not `nbconvert`)
- [ ] All path manipulation uses `pathlib.Path`
- [ ] Tests: unit tests per converter with known-good inputs
- [ ] Tests: golden-file tests — `tests/fixtures/sample.<ext>` compared against `tests/fixtures/sample.<ext>.expected.md`
- [ ] Tests: rejection tests for disallowed extensions, executables, empty files, oversized files
- [ ] Tests: vision converter tested with mock LLM returning canned image description

## NFRs Applied

- **NFR-12** — Input sanitization: file-type allowlist and executable rejection enforced here
- **NFR-09** — Atomic writes: not directly applicable (conversion is read-only), but `ConversionResult` is immutable
- **NFR-07** — Single-user only (no concurrent conversion concerns in v1)
- Per **ADR-010** — click CLI framework (converter selection via CLI)
- Per **ADR-012** — bounded context per operation (conversion output fed to agent)
