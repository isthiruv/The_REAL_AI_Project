"""
Tests for all document parsers.
These tests do NOT require OpenAI or Neo4j — they only test file parsing.
"""

from __future__ import annotations
import json
import csv
import textwrap
from pathlib import Path

import pytest


# ── Helpers ────────────────────────────────────────────────────────────────────

def write(tmp_path: Path, name: str, content: str | bytes, mode: str = "w") -> Path:
    p = tmp_path / name
    if mode == "wb":
        p.write_bytes(content)
    else:
        p.write_text(content, encoding="utf-8")
    return p


# ── TxtParser ─────────────────────────────────────────────────────────────────

class TestTxtParser:
    def test_basic_text(self, tmp_path):
        from parsers.txt_parser import TxtParser
        f = write(tmp_path, "sample.txt", "Hello world\nThis is a test.\n")
        doc = TxtParser().parse(f)
        assert "Hello world" in doc.content
        assert doc.file_type == "txt"
        assert doc.word_count > 0

    def test_html_strips_tags(self, tmp_path):
        from parsers.txt_parser import TxtParser
        html = "<html><body><h1>Title</h1><p>Content here</p></body></html>"
        f = write(tmp_path, "page.html", html)
        doc = TxtParser().parse(f)
        assert "<h1>" not in doc.content
        assert "Title" in doc.content
        assert "Content here" in doc.content

    def test_xml_strips_tags(self, tmp_path):
        from parsers.txt_parser import TxtParser
        xml = "<root><item>Value A</item><item>Value B</item></root>"
        f = write(tmp_path, "data.xml", xml)
        doc = TxtParser().parse(f)
        assert "Value A" in doc.content
        assert "<item>" not in doc.content

    def test_yaml_file(self, tmp_path):
        from parsers.txt_parser import TxtParser
        yaml_content = "name: Graph Agent\nversion: 1.0\ndescription: An AI agent"
        f = write(tmp_path, "config.yaml", yaml_content)
        doc = TxtParser().parse(f)
        assert doc.file_type == "yaml"
        assert "Graph Agent" in doc.content


# ── MarkdownParser ─────────────────────────────────────────────────────────────

class TestMarkdownParser:
    def test_sections_by_heading(self, tmp_path):
        from parsers.md_parser import MarkdownParser
        md = textwrap.dedent("""
        # Introduction
        This is the intro.

        ## Background
        Some background info.

        ## Methods
        Methodology here.
        """)
        f = write(tmp_path, "doc.md", md)
        doc = MarkdownParser().parse(f)
        assert len(doc.sections) >= 3
        titles = [s["title"] for s in doc.sections]
        assert "Introduction" in titles
        assert "Background" in titles

    def test_frontmatter_extraction(self, tmp_path):
        from parsers.md_parser import MarkdownParser
        md = textwrap.dedent("""
        ---
        title: My Document
        author: Test User
        ---
        # Content
        Hello world.
        """).lstrip()
        f = write(tmp_path, "doc.md", md)
        doc = MarkdownParser().parse(f)
        assert doc.metadata.get("has_frontmatter") is True
        assert doc.metadata.get("title") == "My Document"

    def test_strips_html_tags(self, tmp_path):
        from parsers.md_parser import MarkdownParser
        md = "# Heading\n<p>Paragraph</p>\nNormal text"
        f = write(tmp_path, "doc.md", md)
        doc = MarkdownParser().parse(f)
        assert "<p>" not in doc.content

    def test_link_text_preserved(self, tmp_path):
        from parsers.md_parser import MarkdownParser
        md = "# Links\nSee [OpenAI](https://openai.com) for details."
        f = write(tmp_path, "doc.md", md)
        doc = MarkdownParser().parse(f)
        assert "OpenAI" in doc.content
        assert "https://openai.com" not in doc.content


# ── JsonParser ────────────────────────────────────────────────────────────────

class TestJsonParser:
    def test_flat_object(self, tmp_path):
        from parsers.json_parser import JsonParser
        data = {"name": "GraphAgent", "version": 2, "active": True}
        f = write(tmp_path, "config.json", json.dumps(data))
        doc = JsonParser().parse(f)
        assert "GraphAgent" in doc.content
        assert doc.metadata["top_level_type"] == "dict"

    def test_array(self, tmp_path):
        from parsers.json_parser import JsonParser
        data = [{"id": 1, "label": "Alpha"}, {"id": 2, "label": "Beta"}]
        f = write(tmp_path, "items.json", json.dumps(data))
        doc = JsonParser().parse(f)
        assert "Alpha" in doc.content
        assert len(doc.sections) == 2

    def test_nested_object(self, tmp_path):
        from parsers.json_parser import JsonParser
        data = {"outer": {"inner": {"deep": "value"}}}
        f = write(tmp_path, "nested.json", json.dumps(data))
        doc = JsonParser().parse(f)
        assert "value" in doc.content

    def test_invalid_json_raises(self, tmp_path):
        from parsers.json_parser import JsonParser
        f = write(tmp_path, "bad.json", "{not: valid json}")
        with pytest.raises(ValueError, match="Invalid JSON"):
            JsonParser().parse(f)

    def test_jsonl(self, tmp_path):
        from parsers.json_parser import JsonParser
        lines = [json.dumps({"id": i, "text": f"Record {i}"}) for i in range(3)]
        f = write(tmp_path, "data.jsonl", "\n".join(lines))
        doc = JsonParser().parse(f)
        assert doc.metadata["record_count"] == 3
        assert "Record 2" in doc.content


# ── XlsxParser (CSV path) ─────────────────────────────────────────────────────

class TestXlsxParser:
    def test_csv_basic(self, tmp_path):
        from parsers.xlsx_parser import XlsxParser
        rows = [["Name", "Age", "Role"], ["Alice", "30", "Engineer"], ["Bob", "25", "Designer"]]
        f = tmp_path / "data.csv"
        with open(f, "w", newline="") as fh:
            csv.writer(fh).writerows(rows)
        doc = XlsxParser().parse(f)
        assert "Name" in doc.content
        assert "Alice" in doc.content
        assert doc.metadata["column_count"] == 3
        assert doc.metadata["row_count"] == 2

    def test_csv_empty_rows_skipped(self, tmp_path):
        from parsers.xlsx_parser import XlsxParser
        content = "A,B,C\n,,\nX,Y,Z\n"
        f = write(tmp_path, "sparse.csv", content)
        doc = XlsxParser().parse(f)
        assert "X" in doc.content


# ── Parser factory ─────────────────────────────────────────────────────────────

class TestParserFactory:
    def test_known_extensions_resolve(self, tmp_path):
        from parsers import get_parser
        extensions = [".txt", ".md", ".json", ".csv", ".html", ".pdf"]
        for ext in extensions:
            # Just test that get_parser returns something without raising
            f = tmp_path / ("file" + ext)
            f.write_text("dummy")
            parser = get_parser(f)
            assert parser is not None

    def test_unknown_extension_raises(self, tmp_path):
        from parsers import get_parser
        f = tmp_path / "file.xyz123"
        f.write_text("dummy")
        with pytest.raises(ValueError, match="Unsupported file type"):
            get_parser(f)

    def test_supported_extensions_list(self):
        from parsers import supported_extensions
        exts = supported_extensions()
        assert ".pptx" in exts
        assert ".docx" in exts
        assert ".pdf" in exts
        assert ".json" in exts
        assert ".md" in exts
        assert ".csv" in exts
        assert ".txt" in exts
