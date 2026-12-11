"""Deterministic scattered multi-version sample workspace generator (zero real PII)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from docx import Document as DocxDocument

from docvault_version_hub.config import DEFAULT_DEMO_DIR


def build_demo_workspace(target_dir: Path = DEFAULT_DEMO_DIR, *, overwrite: bool = True) -> Path:
    """Create a realistic messy folder tree with v1/v2/v3 specs, JSON schemas, DOCX, and duplicates."""
    if overwrite and target_dir.exists():
        shutil.rmtree(target_dir)

    inbox = target_dir / "inbox_downloads"
    specs = target_dir / "specs_archive"
    backup = target_dir / "team_share" / "backup"
    for folder in (inbox, specs, backup):
        folder.mkdir(parents=True, exist_ok=True)

    # 1. Thai Gov Autofill Spec across v1, v2, v3_final + renamed exact duplicate
    v1_md = (
        "# Gov Form Autofill Spec v1\n\n"
        "- Field: national_id (13 digits)\n"
        "- Field: full_name (Thai)\n"
        "- Field: address_line\n"
        "- Validation: Required non-empty\n"
    )
    v2_md = (
        "# Gov Form Autofill Spec v2\n\n"
        "- Field: national_id (13 digits, MOD-11 checksum)\n"
        "- Field: full_name (Thai, normalize Sara Am)\n"
        "- Field: district & province (separate fields)\n"
        "- Field: postal_code (5 digits)\n"
    )
    v3_md = (
        "# Gov Form Autofill Spec v3 Final\n\n"
        "- Field: national_id (13 digits, MOD-11 checksum, Thai digits allowed)\n"
        "- Field: full_name (Thai, NFC + strip zero-width spaces)\n"
        "- Field: birth_date (DD/MM/YYYY Buddhist Era)\n"
        "- Field: district & province (autofill lock, prevent swap)\n"
        "- Field: postal_code (5 digits)\n"
    )

    (specs / "gov_autofill_spec_v1.md").write_text(v1_md, encoding="utf-8")
    (inbox / "gov_autofill_spec_v2.md").write_text(v2_md, encoding="utf-8")
    (inbox / "gov_autofill_spec_v3_final.md").write_text(v3_md, encoding="utf-8")
    # Exact byte-for-byte duplicate under a messy backup name
    (backup / "gov_autofill_spec_v3_copy.md").write_text(v3_md, encoding="utf-8")

    # 2. Form Schema JSON v1 -> v2 (demonstrates JSON key diff)
    schema_v1 = {
        "schema_version": "1.0",
        "fields": ["national_id", "full_name", "address"],
        "date_format": "CE",
    }
    schema_v2 = {
        "schema_version": "2.0",
        "fields": ["national_id", "full_name", "birth_date", "district", "province", "postal_code"],
        "date_format": "BE",
        "thai_digit_normalization": True,
    }
    (specs / "citizen_form_schema_v1.json").write_text(json.dumps(schema_v1, indent=2), encoding="utf-8")
    (inbox / "citizen_form_schema_v2.json").write_text(json.dumps(schema_v2, indent=2), encoding="utf-8")

    # 3. DOCX QA Runbook v1 -> v2 + duplicate
    doc_v1 = DocxDocument()
    doc_v1.add_heading("QA OCR Test Runbook v1", level=1)
    doc_v1.add_paragraph("Run manual spot checks on 5 scanned citizen request forms.")
    doc_v1.save(str(specs / "qa_ocr_runbook_v1.docx"))

    doc_v2 = DocxDocument()
    doc_v2.add_heading("QA OCR Test Runbook v2", level=1)
    doc_v2.add_paragraph("Run automated qa-bench regression gate across 12 synthetic forms with CER <= 0.02.")
    doc_v2.save(str(inbox / "qa_ocr_runbook_v2.docx"))
    shutil.copyfile(inbox / "qa_ocr_runbook_v2.docx", backup / "qa_ocr_runbook_v2_backup.docx")

    return target_dir
