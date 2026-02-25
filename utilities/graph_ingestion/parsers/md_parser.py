"""Markdown (.md / .markdown) parser — extracts sections by heading and strips HTML."""

from __future__ import annotations
import re
from pathlib import Path
from parsers.base import BaseParser
from schemas import ParsedDocument


class MarkdownParser(BaseParser):

    @property
    def supported_extensions(self) -> list[str]:
        return [".md", ".markdown", ".mdx"]

    def parse(self, filepath: Path) -> ParsedDocument:
        raw = filepath.read_text(encoding="utf-8")

        # ── YAML / TOML frontmatter ────────────────────────────────────────────
        metadata: dict = {}
        frontmatter_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", raw, re.DOTALL)
        if frontmatter_match:
            fm_text = frontmatter_match.group(1)
            raw = raw[frontmatter_match.end():]
            # Simple key: value extraction (no full YAML parse needed)
            for line in fm_text.splitlines():
                if ":" in line:
                    k, _, v = line.partition(":")
                    metadata[k.strip()] = v.strip()

        # ── Section splitting by headings ──────────────────────────────────────
        heading_pattern = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
        sections: list[dict] = []
        parts: list[str] = []

        positions = [(m.start(), m.group(1), m.group(2).strip())
                     for m in heading_pattern.finditer(raw)]

        if not positions:
            # No headings — treat whole file as one section
            clean = self._strip_markup(raw)
            sections.append({"title": filepath.stem, "content": clean})
            parts.append(clean)
        else:
            # Text before first heading
            if positions[0][0] > 0:
                pre = self._strip_markup(raw[:positions[0][0]]).strip()
                if pre:
                    sections.append({"title": "Preamble", "content": pre})
                    parts.append(pre)

            for idx, (pos, hashes, title) in enumerate(positions):
                end = positions[idx + 1][0] if idx + 1 < len(positions) else len(raw)
                body = raw[pos:end]
                # Remove the heading line itself from the body
                body = re.sub(r"^#{1,6}\s+.+\n?", "", body, count=1)
                clean_body = self._strip_markup(body).strip()
                sections.append({"title": title, "content": clean_body})
                parts.append(f"{'#' * len(hashes)} {title}\n{clean_body}")

        content = "\n\n".join(parts)
        metadata.update({
            "heading_count": len(positions),
            "has_frontmatter": bool(frontmatter_match),
        })

        return self._make_doc(
            filepath, content, sections, metadata,
            page_count=len(sections)
        )

    # ── Helpers ────────────────────────────────────────────────────────────────

    def _strip_markup(self, text: str) -> str:
        """Remove HTML tags, image/link syntax, and excessive whitespace."""
        # Remove HTML tags
        text = re.sub(r"<[^>]+>", "", text)
        # Convert markdown links/images to text
        text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
        # Strip inline code backticks
        text = re.sub(r"`([^`]*)`", r"\1", text)
        # Collapse blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()
