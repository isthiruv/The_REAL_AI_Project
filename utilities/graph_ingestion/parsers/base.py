"""Abstract base class for all document parsers."""

from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path
from schemas import ParsedDocument


class BaseParser(ABC):
    """
    Every parser must implement parse() and declare its supported extensions.
    The factory in __init__.py selects the right parser automatically.
    """

    @abstractmethod
    def parse(self, filepath: Path) -> ParsedDocument:
        """Parse the file at filepath and return a ParsedDocument."""
        ...

    @property
    @abstractmethod
    def supported_extensions(self) -> list[str]:
        """List of lowercase file extensions this parser handles (e.g. ['.pptx'])."""
        ...

    def _make_doc(
        self,
        filepath: Path,
        content: str,
        sections: list[dict] | None = None,
        metadata: dict | None = None,
        page_count: int = 0,
    ) -> ParsedDocument:
        """Helper to build a ParsedDocument from parsed content."""
        return ParsedDocument(
            filename=filepath.name,
            file_type=filepath.suffix.lower().lstrip("."),
            content=content,
            sections=sections or [],
            metadata=metadata or {},
            word_count=len(content.split()),
            page_count=page_count,
        )
