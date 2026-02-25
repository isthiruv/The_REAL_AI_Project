"""PowerPoint (.pptx) parser — extracts text from slides, titles, notes, and shapes."""

from __future__ import annotations
from pathlib import Path
from parsers.base import BaseParser
from schemas import ParsedDocument


class PptxParser(BaseParser):

    @property
    def supported_extensions(self) -> list[str]:
        return [".pptx", ".ppt"]

    def parse(self, filepath: Path) -> ParsedDocument:
        try:
            from pptx import Presentation
            from pptx.util import Inches
        except ImportError:
            raise ImportError("python-pptx required: pip install python-pptx")

        prs = Presentation(str(filepath))
        sections: list[dict] = []
        all_text_parts: list[str] = []

        for i, slide in enumerate(prs.slides, start=1):
            slide_title = ""
            slide_body_parts: list[str] = []

            # Extract title
            if slide.shapes.title and slide.shapes.title.text.strip():
                slide_title = slide.shapes.title.text.strip()

            # Extract all shape text
            for shape in slide.shapes:
                if not shape.has_text_frame:
                    continue
                for para in shape.text_frame.paragraphs:
                    text = para.text.strip()
                    if text and text != slide_title:
                        slide_body_parts.append(text)

            # Extract speaker notes
            notes_text = ""
            if slide.has_notes_slide:
                notes_tf = slide.notes_slide.notes_text_frame
                notes_text = notes_tf.text.strip()
                if notes_text:
                    slide_body_parts.append(f"[Speaker Notes] {notes_text}")

            slide_content = "\n".join(slide_body_parts)
            label = slide_title or f"Slide {i}"
            full_slide = f"--- Slide {i}: {label} ---\n{slide_content}"
            sections.append({"title": label, "content": slide_content})
            all_text_parts.append(full_slide)

        content = "\n\n".join(all_text_parts)
        metadata = {
            "slide_count": len(prs.slides),
            "author": prs.core_properties.author or "",
            "title": prs.core_properties.title or filepath.stem,
        }

        return self._make_doc(
            filepath, content, sections, metadata,
            page_count=len(prs.slides)
        )
