"""Format conversion layer for Agora.

Normalizes raw input files into plain markdown before the ReAct agent
processes them.  Enforces the file-type allowlist (NFR-12).
"""

from agora.converters.base import ConversionMetadata, ConversionResult, Converter
from agora.converters.registry import CONVERTER_REGISTRY, get_converter
from agora.converters.security import validate_file
from agora.converters.sidecar import load_sidecar

__all__ = [
    "CONVERTER_REGISTRY",
    "ConversionMetadata",
    "ConversionResult",
    "Converter",
    "get_converter",
    "load_sidecar",
    "validate_file",
]
