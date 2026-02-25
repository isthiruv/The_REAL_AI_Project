"""
Parser registry and factory.
Call get_parser(filepath) to get the right parser for any supported file type.
"""

from __future__ import annotations
from pathlib import Path

from parsers.base import BaseParser
from parsers.pptx_parser import PptxParser
from parsers.docx_parser import DocxParser
from parsers.xlsx_parser import XlsxParser
from parsers.json_parser import JsonParser
from parsers.md_parser import MarkdownParser
from parsers.txt_parser import TxtParser
from parsers.pdf_parser import PdfParser

# ── Registry ──────────────────────────────────────────────────────────────────
_ALL_PARSERS: list[BaseParser] = [
    PptxParser(),
    DocxParser(),
    XlsxParser(),
    JsonParser(),
    MarkdownParser(),
    TxtParser(),
    PdfParser(),
]

_EXTENSION_MAP: dict[str, BaseParser] = {}
for _parser in _ALL_PARSERS:
    for _ext in _parser.supported_extensions:
        _EXTENSION_MAP[_ext.lower()] = _parser


def get_parser(filepath: Path) -> BaseParser:
    """Return the appropriate parser for the given file path.

    Raises ValueError if the file type is unsupported.
    """
    ext = filepath.suffix.lower()
    if ext not in _EXTENSION_MAP:
        supported = sorted(_EXTENSION_MAP.keys())
        raise ValueError(
            f"Unsupported file type '{ext}'. "
            f"Supported extensions: {supported}"
        )
    return _EXTENSION_MAP[ext]


def supported_extensions() -> list[str]:
    """Return all file extensions this utility can ingest."""
    return sorted(_EXTENSION_MAP.keys())


__all__ = ["get_parser", "supported_extensions", "BaseParser"]
