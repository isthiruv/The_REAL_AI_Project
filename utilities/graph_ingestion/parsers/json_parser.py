"""JSON / JSONL parser — flattens nested structures into human-readable text for LLM processing."""

from __future__ import annotations
import json
from pathlib import Path
from parsers.base import BaseParser
from schemas import ParsedDocument


class JsonParser(BaseParser):

    @property
    def supported_extensions(self) -> list[str]:
        return [".json", ".jsonl", ".ndjson"]

    def parse(self, filepath: Path) -> ParsedDocument:
        ext = filepath.suffix.lower()
        if ext in (".jsonl", ".ndjson"):
            return self._parse_jsonl(filepath)
        return self._parse_json(filepath)

    # ── JSON ───────────────────────────────────────────────────────────────────

    def _parse_json(self, filepath: Path) -> ParsedDocument:
        raw = filepath.read_text(encoding="utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {filepath.name}: {exc}") from exc

        sections: list[dict] = []
        parts: list[str] = []

        if isinstance(data, dict):
            for key, value in data.items():
                section_text = self._value_to_text(value)
                sections.append({"title": str(key), "content": section_text})
                parts.append(f"[{key}]\n{section_text}")
        elif isinstance(data, list):
            for i, item in enumerate(data):
                section_text = self._value_to_text(item)
                title = f"Item {i + 1}"
                sections.append({"title": title, "content": section_text})
                parts.append(f"[{title}]\n{section_text}")
        else:
            parts.append(str(data))

        content = "\n\n".join(parts)
        metadata = {
            "top_level_type": type(data).__name__,
            "top_level_keys": list(data.keys()) if isinstance(data, dict) else [],
            "array_length": len(data) if isinstance(data, list) else None,
        }
        return self._make_doc(filepath, content, sections, metadata)

    # ── JSONL ──────────────────────────────────────────────────────────────────

    def _parse_jsonl(self, filepath: Path) -> ParsedDocument:
        sections: list[dict] = []
        parts: list[str] = []
        errors: int = 0

        for i, line in enumerate(filepath.read_text(encoding="utf-8").splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                section_text = self._value_to_text(obj)
                title = f"Record {i}"
                sections.append({"title": title, "content": section_text})
                parts.append(f"[{title}]\n{section_text}")
            except json.JSONDecodeError:
                errors += 1

        content = "\n\n".join(parts)
        metadata = {"record_count": len(sections), "parse_errors": errors}
        return self._make_doc(filepath, content, sections, metadata)

    # ── Helpers ────────────────────────────────────────────────────────────────

    def _value_to_text(self, value: object, indent: int = 0) -> str:
        """Recursively convert a JSON value into readable key: value lines."""
        prefix = "  " * indent
        if isinstance(value, dict):
            lines = []
            for k, v in value.items():
                if isinstance(v, (dict, list)):
                    lines.append(f"{prefix}{k}:")
                    lines.append(self._value_to_text(v, indent + 1))
                else:
                    lines.append(f"{prefix}{k}: {v}")
            return "\n".join(lines)
        elif isinstance(value, list):
            lines = []
            for i, item in enumerate(value):
                if isinstance(item, (dict, list)):
                    lines.append(f"{prefix}[{i}]:")
                    lines.append(self._value_to_text(item, indent + 1))
                else:
                    lines.append(f"{prefix}- {item}")
            return "\n".join(lines)
        else:
            return f"{prefix}{value}"
