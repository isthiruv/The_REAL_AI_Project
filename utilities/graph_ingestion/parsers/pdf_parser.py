"""PDF parser — extracts text and tables from each page using pdfplumber."""

from __future__ import annotations
from pathlib import Path
from parsers.base import BaseParser
from schemas import ParsedDocument


class PdfParser(BaseParser):

    @property
    def supported_extensions(self) -> list[str]:
        return [".pdf"]

    def parse(self, filepath: Path) -> ParsedDocument:
        try:
            import pdfplumber
        except ImportError:
            raise ImportError("pdfplumber required: pip install pdfplumber")

        sections: list[dict] = []
        all_parts: list[str] = []

        with pdfplumber.open(str(filepath)) as pdf:
            metadata = {
                "page_count": len(pdf.pages),
                **(pdf.metadata or {}),
            }

            for i, page in enumerate(pdf.pages, start=1):
                page_parts: list[str] = []

                # Extract plain text
                text = page.extract_text() or ""
                if text.strip():
                    page_parts.append(text.strip())

                # Extract tables
                for t_idx, table in enumerate(page.extract_tables() or []):
                    rows = []
                    for row in table:
                        row_text = " | ".join(
                            (cell or "").strip() for cell in row
                        )
                        if row_text.strip():
                            rows.append(row_text)
                    if rows:
                        page_parts.append(f"[Table {t_idx + 1}]\n" + "\n".join(rows))

                page_content = "\n\n".join(page_parts)
                label = f"Page {i}"
                sections.append({"title": label, "content": page_content})
                all_parts.append(f"--- {label} ---\n{page_content}")

        content = "\n\n".join(all_parts)
        return self._make_doc(
            filepath, content, sections, metadata,
            page_count=metadata.get("page_count", 0)
        )
