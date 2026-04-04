"""Tier 1 converters — native formats (direct read / tag stripping)."""

from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from agora.converters._encoding import read_text
from agora.converters.base import ConversionMetadata, ConversionResult

__all__ = ["HTMLConverter", "MarkdownConverter", "PlainTextConverter"]

_FRONTMATTER_RE = re.compile(r"\A---\n(.+?\n)---\n?", re.DOTALL)


class MarkdownConverter:
    """Read markdown as-is, stripping YAML frontmatter if present."""

    def convert(self, path: Path) -> ConversionResult:
        raw = path.read_text(encoding="utf-8")
        metadata: ConversionMetadata = {}
        m = _FRONTMATTER_RE.match(raw)
        if m:
            fm_block = m.group(1)
            # Extract title from frontmatter if present
            for line in fm_block.splitlines():
                if line.startswith("title:"):
                    metadata["title"] = line.split(":", 1)[1].strip().strip("\"'")
                    break
            raw = raw[m.end() :]
        metadata["word_count"] = len(raw.split())
        return ConversionResult(content=raw.strip(), metadata=metadata)

    def supported_extensions(self) -> set[str]:
        return {".md"}


class PlainTextConverter:
    """Read plain text and wrap in a markdown section."""

    def convert(self, path: Path) -> ConversionResult:
        content = read_text(path)
        title = path.stem.replace("_", " ").replace("-", " ").title()
        wrapped = f"# {title}\n\n{content.strip()}"
        metadata: ConversionMetadata = {
            "title": title,
            "word_count": len(content.split()),
        }
        return ConversionResult(content=wrapped, metadata=metadata)

    def supported_extensions(self) -> set[str]:
        return {".txt"}


_HEADING_TAGS = {"h1": "#", "h2": "##", "h3": "###", "h4": "####", "h5": "#####", "h6": "######"}


class HTMLConverter:
    """Strip HTML tags with beautifulsoup4, preserving heading structure."""

    def convert(self, path: Path) -> ConversionResult:
        raw = read_text(path)
        soup = BeautifulSoup(raw, "html.parser")
        metadata: ConversionMetadata = {}

        # Extract title from <title> tag
        title_tag = soup.find("title")
        if title_tag and title_tag.string:
            metadata["title"] = title_tag.string.strip()

        # Build markdown from body content
        parts: list[str] = []
        target = soup.body if soup.body else soup
        for el in target.descendants:
            if not isinstance(el, Tag):
                continue
            if el.name in _HEADING_TAGS:
                prefix = _HEADING_TAGS[el.name]
                text = el.get_text(strip=True)
                if text:
                    parts.append(f"\n{prefix} {text}\n")
            elif el.name == "p":
                text = el.get_text(strip=True)
                if text:
                    parts.append(f"\n{text}\n")
            elif el.name == "li":
                text = el.get_text(strip=True)
                if text:
                    parts.append(f"- {text}")
            elif el.name == "a" and el.get("href"):
                text = el.get_text(strip=True)
                if text:
                    href = el["href"]
                    parts.append(f"[{text}]({href})")

        content = "\n".join(parts).strip()
        if not content:
            # Fallback: just extract text
            content = soup.get_text(separator="\n", strip=True)

        metadata["word_count"] = len(content.split())
        return ConversionResult(content=content, metadata=metadata)

    def supported_extensions(self) -> set[str]:
        return {".html"}
