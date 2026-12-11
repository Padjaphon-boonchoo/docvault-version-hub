"""Unit and integration tests for version parsing, SHA-256 deduplication, and FTS5 search."""

from __future__ import annotations

from pathlib import Path

from docvault_version_hub.registry import DocumentRegistry
from docvault_version_hub.sample_docs import build_demo_workspace
from docvault_version_hub.scanner import parse_family_and_version


def test_parse_family_and_version_ordering() -> None:
    fam1, tag1, rank1 = parse_family_and_version("gov_autofill_spec_v1.md")
    fam2, tag2, rank2 = parse_family_and_version("gov_autofill_spec_v2.md")
    fam3, tag3, rank3 = parse_family_and_version("gov_autofill_spec_v3_final.md")
    fam_dup, _, _ = parse_family_and_version("gov_autofill_spec_v3_copy.md")

    assert fam1 == fam2 == fam3 == fam_dup == "gov_autofill_spec"
    assert (tag1, tag2, tag3) == ("v1", "v2", "v3")
    assert rank1 < rank2 < rank3


def test_index_deduplication_lineage_and_fts_search(tmp_path: Path) -> None:
    ws = build_demo_workspace(tmp_path / "scattered")
    registry = DocumentRegistry(tmp_path / "vault.db")
    summary = registry.index_workspace(ws)

    # 8 files total: 3 MD + 1 MD dup + 2 JSON + 2 DOCX + 1 DOCX dup = 8? Wait:
    # 4 MD (v1, v2, v3, v3_copy) + 2 JSON (v1, v2) + 3 DOCX (v1, v2, v2_backup) = 9 files, 3 families, 2 exact dups
    assert summary.scanned_files == 9
    assert summary.doc_families == 3
    assert summary.active_latest_count == 3
    assert summary.exact_duplicates_count == 2
    assert summary.superseded_count == 4
    assert summary.reclaimable_bytes > 0

    latest_hits = registry.search("MOD-11", only_latest=True)
    assert len(latest_hits) == 1
    assert latest_hits[0]["status"] == "ACTIVE_LATEST"
    assert latest_hits[0]["version_tag"] == "v3"

    all_hits = registry.search("MOD-11", only_latest=False)
    assert len(all_hits) >= 2
