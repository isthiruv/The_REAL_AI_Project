"""Word Document (.docx) parser — extracts paragraphs, headings, and tables."""

from __future__ import annotations
from pathlib import Path
from parsers.base import BaseParser
from schemas import ParsedDocument


class DocxParser(BaseParser):

    @property
    def supported_extensions(self) -> list[str]:
        return [".docx", ".doc"]

    def parse(self, filepath: Path) -> ParsedDocument:
        try:
            import docx
        except ImportError:
            raise ImportError("python-docx required: pip install python-docx")

        doc = docx.Document(str(filepath))
        sections: list[dict] = []
        all_parts: list[str] = []
        current_section_title = "Introduction"
        current_section_parts: list[str] = []

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            style = para.style.name if para.style else ""

            if style.startswith("Heading"):
                # Save previous section
                if current_section_parts:
                    sections.append({
                        "title": current_section_title,
                        "content": "\n".join(current_section_parts)
                    })
                    all_parts.append(
                        f"## {current_section_title}\n" + "\n".join(current_section_parts)
                    )
                current_section_title = text
                current_section_parts = []
            else:
                current_section_parts.append(text)

        # Add final section
        if current_section_parts:
            sections.append({"title": current_section_title, "content": "\n".join(current_section_parts)})
            all_parts.append(f"## {current_section_title}\n" + "\n".join(current_section_parts))

        # Extract tables
        table_parts: list[str] = []
        for t_idx, table in enumerate(doc.tables):
            rows = []
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    rows.append(row_text)
            if rows:
                table_parts.append(f"[Table {t_idx + 1}]\n" + "\n".join(rows))

        if table_parts:
            all_parts.append("\n".join(table_parts))
            sections.append({"title": "Tables", "content": "\n".join(table_parts)})

        content = "\n\n".join(all_parts)
        props = doc.core_properties
        metadata = {
            "author": props.author or "",
            "title": props.title or filepath.stem,
            "paragraph_count": len(doc.paragraphs),
            "table_count": len(doc.tables),
        }

        return self._make_doc(filepath, content, sections, metadata)
