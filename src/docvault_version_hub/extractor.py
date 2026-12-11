"""Multi-format text extraction (.md, .txt, .json, .csv, .yaml, .pdf, .docx)."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".md", ".txt", ".json", ".csv", ".yaml", ".yml", ".pdf", ".docx"})


class ExtractionError(RuntimeError):
    """Raised when a document cannot be safely read or extracted."""


def extract_text(file_path: Path, *, max_bytes: int = 15 * 1024 * 1024) -> str:
    """Extract normalized UTF-8 text from supported document formats."""
    if not file_path.is_file():
        raise ExtractionError(f"File does not exist: {file_path}")
    size = file_path.stat().st_size
    if size > max_bytes:
        raise ExtractionError(f"File exceeds max_bytes ({size} > {max_bytes}): {file_path}")

    ext = file_path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ExtractionError(f"Unsupported extension '{ext}': {file_path}")

    if ext == ".pdf":
        reader = PdfReader(str(file_path))
        pages = [page.extract_text() or "" for page in reader.pages]
        raw = "\n".join(pages)
    elif ext == ".docx":
        doc = DocxDocument(str(file_path))
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        raw = "\n".join(parts)
    elif ext == ".json":
        text = file_path.read_text(encoding="utf-8", errors="replace")
        try:
            parsed = json.loads(text)
            raw = json.dumps(parsed, ensure_ascii=False, indent=2, sort_keys=True)
        except json.JSONDecodeError:
            raw = text
    else:
        raw = file_path.read_text(encoding="utf-8", errors="replace")

    return unicodedata.normalize("NFC", raw).strip()
