"""Plain-text parser — handles .txt, .xml, .yaml, .toml, .html, and generic text files."""

from __future__ import annotations
import re
from pathlib import Path
from parsers.base import BaseParser
from schemas import ParsedDocument


class TxtParser(BaseParser):

    @property
    def supported_extensions(self) -> list[str]:
        return [".txt", ".text", ".xml", ".html", ".htm",
                ".yaml", ".yml", ".toml", ".ini", ".cfg", ".log", ".rst"]

    def parse(self, filepath: Path) -> ParsedDocument:
        # Try UTF-8 first, fall back to latin-1
        try:
            raw = filepath.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw = filepath.read_text(encoding="latin-1")

        ext = filepath.suffix.lower()

        if ext in (".html", ".htm"):
            content, sections = self._parse_html(raw)
        elif ext in (".xml",):
            content, sections = self._parse_xml(raw)
        else:
            content, sections = self._parse_plain(raw)

        metadata = {"original_extension": ext}
        return self._make_doc(filepath, content, sections, metadata)

    # ── HTML ───────────────────────────────────────────────────────────────────

    def _parse_html(self, raw: str) -> tuple[str, list[dict]]:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(raw, "html.parser")
            # Remove script/style tags
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            text = soup.get_text(separator="\n")
        except ImportError:
            # Fallback: regex strip
            text = re.sub(r"<[^>]+>", " ", raw)

        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        sections = [{"title": "HTML Content", "content": text}]
        return text, sections

    # ── XML ────────────────────────────────────────────────────────────────────

    def _parse_xml(self, raw: str) -> tuple[str, list[dict]]:
        # Strip tags and keep text content
        text = re.sub(r"<[^>]+>", " ", raw)
        text = re.sub(r"\s{2,}", " ", text).strip()
        text = re.sub(r"\n{3,}", "\n\n", text)
        sections = [{"title": "XML Content", "content": text}]
        return text, sections

    # ── Plain text ─────────────────────────────────────────────────────────────

    def _parse_plain(self, raw: str) -> tuple[str, list[dict]]:
        lines = raw.splitlines()
        sections: list[dict] = []
        current_title = "Main Content"
        current_parts: list[str] = []

        for line in lines:
            stripped = line.strip()
            # Heuristic: ALL-CAPS short lines may be section headers
            if (stripped and len(stripped) < 80
                    and stripped == stripped.upper()
                    and not stripped.isdigit()
                    and len(stripped.split()) > 1):
                if current_parts:
                    sections.append({
                        "title": current_title,
                        "content": "\n".join(current_parts)
                    })
                current_title = stripped.title()
                current_parts = []
            elif stripped:
                current_parts.append(stripped)

        if current_parts:
            sections.append({"title": current_title, "content": "\n".join(current_parts)})

        if not sections:
            sections = [{"title": "Content", "content": raw.strip()}]

        content = "\n\n".join(
            f"== {s['title']} ==\n{s['content']}" for s in sections
        )
        return content, sections
