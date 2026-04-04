"""Tier 3 converter — vision (LLM-based image description).

Phase 1 placeholder: returns deferred message without making LLM calls.
Full integration requires S06a LLMClient.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agora.converters.base import ConversionMetadata, ConversionResult

__all__ = ["VisionConverter"]

_PLACEHOLDER = "[Vision conversion deferred — requires S06a LLMClient]"


class VisionConverter:
    """Describe images via a vision-capable LLM.

    In Phase 1, returns a placeholder result. The ``llm_client`` parameter
    is accepted but unused until S06a is available.
    """

    def __init__(self, *, llm_client: Any = None) -> None:
        self._llm_client = llm_client

    def convert(self, path: Path) -> ConversionResult:
        metadata: ConversionMetadata = {"title": path.name}
        return ConversionResult(
            content=_PLACEHOLDER,
            metadata=metadata,
            warnings=["Vision conversion deferred to Phase 2 (requires S06a LLMClient)"],
        )

    def supported_extensions(self) -> set[str]:
        return {".png", ".jpg", ".jpeg", ".svg"}
