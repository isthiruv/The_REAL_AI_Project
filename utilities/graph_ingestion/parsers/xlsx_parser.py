"""Excel (.xlsx / .xls / .csv) parser — extracts headers, rows, and sheet metadata."""

from __future__ import annotations
from pathlib import Path
from parsers.base import BaseParser
from schemas import ParsedDocument


class XlsxParser(BaseParser):

    @property
    def supported_extensions(self) -> list[str]:
        return [".xlsx", ".xls", ".csv"]

    def parse(self, filepath: Path) -> ParsedDocument:
        ext = filepath.suffix.lower()
        if ext == ".csv":
            return self._parse_csv(filepath)
        return self._parse_excel(filepath)

    # ── Excel ──────────────────────────────────────────────────────────────────

    def _parse_excel(self, filepath: Path) -> ParsedDocument:
        try:
            import openpyxl
        except ImportError:
            raise ImportError("openpyxl required: pip install openpyxl")

        wb = openpyxl.load_workbook(str(filepath), read_only=True, data_only=True)
        sections: list[dict] = []
        all_parts: list[str] = []
        total_rows = 0

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows_data: list[list[str]] = []

            for row in ws.iter_rows(values_only=True):
                row_cells = [str(c).strip() if c is not None else "" for c in row]
                # Skip entirely empty rows
                if any(c for c in row_cells):
                    rows_data.append(row_cells)

            if not rows_data:
                continue

            total_rows += len(rows_data)
            # Treat first row as header
            headers = rows_data[0]
            header_line = " | ".join(headers)
            body_lines = [" | ".join(r) for r in rows_data[1:]]
            sheet_text = f"Sheet: {sheet_name}\nHeaders: {header_line}\n" + "\n".join(body_lines)

            sections.append({"title": sheet_name, "content": sheet_text})
            all_parts.append(f"=== Sheet: {sheet_name} ===\n{sheet_text}")

        content = "\n\n".join(all_parts)
        metadata = {
            "sheet_names": wb.sheetnames,
            "sheet_count": len(wb.sheetnames),
            "total_rows": total_rows,
        }
        wb.close()
        return self._make_doc(filepath, content, sections, metadata)

    # ── CSV ────────────────────────────────────────────────────────────────────

    def _parse_csv(self, filepath: Path) -> ParsedDocument:
        import csv

        rows_data: list[list[str]] = []
        with open(filepath, newline="", encoding="utf-8-sig") as fh:
            reader = csv.reader(fh)
            for row in reader:
                if any(cell.strip() for cell in row):
                    rows_data.append([c.strip() for c in row])

        if not rows_data:
            return self._make_doc(filepath, "", [], {})

        headers = rows_data[0]
        body_lines = [" | ".join(r) for r in rows_data[1:]]
        content = f"Headers: {' | '.join(headers)}\n" + "\n".join(body_lines)
        sections = [{"title": "CSV Data", "content": content}]
        metadata = {"column_count": len(headers), "row_count": len(rows_data) - 1}

        return self._make_doc(filepath, content, sections, metadata)
