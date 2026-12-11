# DocVault Version Hub

Scattered Document Scanner, **SHA-256 Content Deduplicator**, **Automatic Version Lineage** (`ACTIVE_LATEST` vs `SUPERSEDED` vs `DUPLICATE`), **Unified & JSON-Schema Diff Engine**, and **SQLite FTS5 Search**.

[![CI](https://github.com/Padjaphon-boonchoo/docvault-version-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/Padjaphon-boonchoo/docvault-version-hub/actions/workflows/ci.yml)

## Why This Tool

Teams working across fast-moving specs, form schemas, and QA runbooks accumulate scattered files like `spec_v1.md`, `spec_v2.md`, `spec_v3_final.md`, and `spec_v3_copy.md`. DocVault resolves the clutter automatically:
- **Exact Duplicate Detection (`SHA-256`)**: Finds identical files even when renamed or copied into backup folders.
- **Automatic Version Lineage**: Infers logical document families and version rankings (`v1 -> v2 -> v3_final`), marking one `ACTIVE_LATEST` canonical file per family.
- **Text & JSON Schema Diffing**: Highlights line-level changes plus `added_keys` / `removed_keys` / `changed_keys` for JSON form schemas.
- **Fast Local FTS5 Search**: Indexes `.md`, `.txt`, `.json`, `.csv`, `.yaml`, `.pdf`, and `.docx` locally without sending private documents to external APIs.

## Architecture

```mermaid
flowchart LR
    DIR["Scattered Folders (.pdf, .docx, .md, .json)"] --> SCN["Scanner & Multi-Format Extractor"]
    SCN --> HASH["SHA-256 Deduplicator + Filename Version Parser"]
    HASH --> REG["SQLite Registry + FTS5 Index"]
    REG --> LIN["Lineage (ACTIVE_LATEST / SUPERSEDED / DUPLICATE)"]
    REG --> DIF["Unified Diff & JSON Schema Key Diff"]
    REG --> API["CLI (docvault) / FastAPI / Streamlit Hub"]
```

## Demo Run Results (`uv run docvault demo`)

| Metric | Result |
|---|---|
| Scattered Files Indexed (`.md`, `.json`, `.docx`) | **9 files** across **3 doc families** |
| Active Latest / Superseded / Exact Duplicates | **3 / 4 / 2** (`36,986` reclaimable bytes) |
| JSON Schema Diff (`v1` -> `v2`) | `+7 / -3` lines, `added_keys: ["thai_digit_normalization"]` |
| Automated Test Suite (`pytest`) | **5 / 5 passed** (incl. FastAPI & Streamlit E2E) |

## Quickstart

```zsh
# 1. Install dependencies
uv sync

# 2. Run built-in scattered workspace demo
uv run docvault demo

# 3. Index your own local document folder
uv run docvault index /path/to/your/scattered_docs

# 4. Search only latest canonical versions
uv run docvault search "MOD-11" --latest

# 5. Launch Streamlit Hub or FastAPI service
uv run streamlit run app.py
uv run uvicorn docvault_version_hub.api:app --reload
```

## Quality Checks

```zsh
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```
