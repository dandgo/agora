"""Tier 2 converters — formats requiring Python library extraction."""

# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false
# pyright: reportUnknownArgumentType=false
# Rationale: nbformat, python-docx, and json.loads return untyped objects.
# Per-line suppression would require 30+ comments with no benefit.

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any, ClassVar

import nbformat  # pyright: ignore[reportMissingTypeStubs]
from docx import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from agora.converters._encoding import read_text
from agora.converters.base import ConversionMetadata, ConversionResult
from agora.errors import PermanentError

__all__ = [
    "CSVConverter",
    "DocxConverter",
    "JSONConverter",
    "NotebookConverter",
    "PDFConverter",
]


class PDFConverter:
    """Extract text from PDF files page-by-page using pypdf."""

    def convert(self, path: Path) -> ConversionResult:
        warnings: list[str] = []
        try:
            reader = PdfReader(path)
        except PdfReadError as exc:
            msg = f"rejected: corrupt or password-protected PDF: {exc}"
            raise PermanentError(msg) from exc
        except Exception as exc:
            msg = f"rejected: cannot read PDF: {exc}"
            raise PermanentError(msg) from exc

        pages: list[str] = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if text and text.strip():
                pages.append(text.strip())
            else:
                warnings.append(f"Page {i + 1} had no extractable text")

        content = "\n\n---\n\n".join(pages)
        metadata: ConversionMetadata = {
            "page_count": len(reader.pages),
            "word_count": len(content.split()),
        }
        info = reader.metadata
        if info:
            if info.title:
                metadata["title"] = info.title
            if info.author:
                metadata["author"] = info.author

        return ConversionResult(content=content, metadata=metadata, warnings=warnings)

    def supported_extensions(self) -> set[str]:
        return {".pdf"}


class DocxConverter:
    """Extract paragraphs from DOCX files preserving heading levels."""

    _HEADING_MAP: ClassVar[dict[str, str]] = {
        "Heading 1": "#",
        "Heading 2": "##",
        "Heading 3": "###",
        "Heading 4": "####",
    }

    def convert(self, path: Path) -> ConversionResult:
        try:
            doc = Document(str(path))
        except Exception as exc:
            msg = f"rejected: corrupt DOCX: {exc}"
            raise PermanentError(msg) from exc

        parts: list[str] = []
        for para in doc.paragraphs:
            style_name: str = para.style.name if para.style and para.style.name else ""
            prefix = self._HEADING_MAP.get(style_name, "")
            text = para.text.strip()
            if not text:
                continue
            if prefix:
                parts.append(f"{prefix} {text}")
            else:
                # Preserve bold/italic inline
                runs: list[str] = []
                for run in para.runs:
                    t = run.text
                    if not t:
                        continue
                    if run.bold and run.italic:
                        runs.append(f"***{t}***")
                    elif run.bold:
                        runs.append(f"**{t}**")
                    elif run.italic:
                        runs.append(f"*{t}*")
                    else:
                        runs.append(t)
                parts.append("".join(runs) if runs else text)

        # Tables
        for table in doc.tables:
            rows: list[str] = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                rows.append("| " + " | ".join(cells) + " |")
            if rows:
                header_sep = "| " + " | ".join("---" for _ in table.rows[0].cells) + " |"
                rows.insert(1, header_sep)
                parts.append("\n".join(rows))

        content = "\n\n".join(parts)
        metadata: ConversionMetadata = {"word_count": len(content.split())}
        return ConversionResult(content=content, metadata=metadata)

    def supported_extensions(self) -> set[str]:
        return {".docx"}


class CSVConverter:
    """Render CSV files as markdown tables using stdlib csv."""

    def convert(self, path: Path) -> ConversionResult:
        text = read_text(path)
        reader = csv.DictReader(io.StringIO(text))
        fieldnames = reader.fieldnames or []
        rows_data: list[dict[str, str]] = list(reader)

        if not fieldnames:
            return ConversionResult(
                content="*Empty CSV file*",
                metadata={"word_count": 0},
            )

        # Build markdown table
        header = "| " + " | ".join(fieldnames) + " |"
        separator = "| " + " | ".join("---" for _ in fieldnames) + " |"
        lines = [header, separator]
        for row in rows_data:
            cells = [row.get(f, "") for f in fieldnames]
            lines.append("| " + " | ".join(cells) + " |")

        content = "\n".join(lines)
        metadata: ConversionMetadata = {
            "word_count": len(content.split()),
        }
        return ConversionResult(content=content, metadata=metadata)

    def supported_extensions(self) -> set[str]:
        return {".csv"}


class JSONConverter:
    """Render JSON as a fenced code block, with table for array-of-objects."""

    def convert(self, path: Path) -> ConversionResult:
        raw = path.read_text(encoding="utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            msg = f"rejected: invalid JSON: {exc}"
            raise PermanentError(msg) from exc

        pretty = json.dumps(data, indent=2, ensure_ascii=False)
        parts = [f"```json\n{pretty}\n```"]

        # If array-of-objects, also render as table
        if isinstance(data, list) and data and isinstance(data[0], dict):
            first: dict[str, object] = data[0]
            keys: list[str] = list(first.keys())
            header = "| " + " | ".join(keys) + " |"
            separator = "| " + " | ".join("---" for _ in keys) + " |"
            table_rows: list[str] = []
            for item in data:
                row_dict: dict[str, object] = item
                cells = [str(row_dict.get(k, "")) for k in keys]
                table_rows.append("| " + " | ".join(cells) + " |")
            parts.append("\n".join([header, separator, *table_rows]))

        content = "\n\n".join(parts)
        metadata: ConversionMetadata = {"word_count": len(content.split())}
        return ConversionResult(content=content, metadata=metadata)

    def supported_extensions(self) -> set[str]:
        return {".json"}


class NotebookConverter:
    """Render Jupyter notebooks using nbformat (not nbconvert)."""

    def convert(self, path: Path) -> ConversionResult:
        try:
            with open(path, encoding="utf-8") as f:
                nb: Any = nbformat.read(f, as_version=4)  # pyright: ignore[reportUnknownMemberType]
        except Exception as exc:
            msg = f"rejected: corrupt notebook: {exc}"
            raise PermanentError(msg) from exc

        parts: list[str] = []
        cell: Any
        for cell in nb.cells:
            if cell.cell_type == "markdown":
                parts.append(str(cell.source))
            elif cell.cell_type == "code":
                parts.append(f"```python\n{cell.source}\n```")
                # Render outputs as blockquotes
                output: Any
                for output in cell.get("outputs", []):
                    text = ""
                    if "text" in output:
                        text = str(output["text"])
                    elif "data" in output and "text/plain" in output["data"]:
                        text = str(output["data"]["text/plain"])
                    if text:
                        quoted = "\n".join(f"> {line}" for line in text.strip().splitlines())
                        parts.append(quoted)

        content = "\n\n".join(parts)
        metadata: ConversionMetadata = {"word_count": len(content.split())}
        return ConversionResult(content=content, metadata=metadata)

    def supported_extensions(self) -> set[str]:
        return {".ipynb"}
