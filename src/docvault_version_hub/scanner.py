"""Recursive folder scanner, filename version parser, and SHA-256 content hashing."""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from docvault_version_hub.extractor import SUPPORTED_EXTENSIONS, ExtractionError, extract_text

IGNORED_DIRS: frozenset[str] = frozenset(
    {".git", ".venv", "__pycache__", "node_modules", ".pytest_cache", ".ruff_cache"}
)

_VERSION_TOKEN_RE = re.compile(r"(?:^|[_\-\s.])v(\d+(?:\.\d+)*)(?=[_\-\s.]|$)", re.IGNORECASE)
_COPY_SUFFIX_RE = re.compile(
    r"(?:[_\-\s.](?:copy|backup|bak|draft|final|latest|new|edit|revised|rev\d*))+",
    re.IGNORECASE,
)
_DATE_TOKEN_RE = re.compile(r"(?:^|[_\-\s.])(20\d{2}[-_]?\d{2}[-_]?\d{2})(?=[_\-\s.]|$)")


@dataclass(frozen=True)
class ScannedDocument:
    """Normalized representation of a discovered document file."""

    doc_id: str
    file_path: str
    file_name: str
    extension: str
    doc_family: str
    version_tag: str
    version_rank: tuple[int, ...]
    sha256: str
    size_bytes: int
    modified_at: str
    text_content: str


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest for file bytes in 64 KB chunks."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def parse_family_and_version(file_name: str) -> tuple[str, str, tuple[int, ...]]:
    """Infer logical ``doc_family``, ``version_tag``, and sortable ``version_rank`` from filename.

    Examples:
        ``gov_form_spec_v2_final.md`` -> (``gov_form_spec``, ``v2``, ``(0, 2, 0)``)
        ``gov_form_spec_copy.md`` -> (``gov_form_spec``, ``unversioned``, ``(0, 0)``)
    """
    stem = Path(file_name).stem
    lowered = stem.lower()

    ver_match = _VERSION_TOKEN_RE.search(lowered)
    if ver_match:
        ver_str = ver_match.group(1)
        parts = tuple(int(p) for p in ver_str.split("."))
        version_tag = f"v{ver_str}"
        # Prefer explicit version numbers; bump slightly if tagged 'final'
        final_bonus = 1 if "final" in lowered or "latest" in lowered else 0
        version_rank = (1, *parts, final_bonus)
    elif date_match := _DATE_TOKEN_RE.search(lowered):
        raw_date = date_match.group(1).replace("-", "").replace("_", "")
        version_tag = date_match.group(1)
        version_rank = (1, int(raw_date))
    elif "final" in lowered or "latest" in lowered:
        version_tag = "final"
        version_rank = (1, 999)
    else:
        version_tag = "v0"
        version_rank = (0, 0)

    family = _VERSION_TOKEN_RE.sub("", lowered)
    family = _DATE_TOKEN_RE.sub("", family)
    family = _COPY_SUFFIX_RE.sub("", family)
    family = re.sub(r"[_\-\s]+", "_", family).strip("_") or lowered
    return family, version_tag, version_rank


def scan_directory(root_dir: Path, *, max_file_bytes: int = 15 * 1024 * 1024) -> list[ScannedDocument]:
    """Recursively scan ``root_dir`` and extract supported documents with SHA-256 hashes."""
    resolved_root = root_dir.resolve()
    if not resolved_root.is_dir():
        raise FileNotFoundError(f"Directory not found: {resolved_root}")

    docs: list[ScannedDocument] = []
    for dirpath, dirnames, filenames in os.walk(resolved_root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            if fpath.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            try:
                text = extract_text(fpath, max_bytes=max_file_bytes)
            except ExtractionError:
                continue

            sha = compute_sha256(fpath)
            stat = fpath.stat()
            family, ver_tag, ver_rank = parse_family_and_version(fname)
            mod_iso = datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat()
            doc_id = hashlib.sha256(str(fpath).encode("utf-8")).hexdigest()[:16]

            docs.append(
                ScannedDocument(
                    doc_id=doc_id,
                    file_path=str(fpath),
                    file_name=fname,
                    extension=fpath.suffix.lower(),
                    doc_family=family,
                    version_tag=ver_tag,
                    version_rank=ver_rank,
                    sha256=sha,
                    size_bytes=stat.st_size,
                    modified_at=mod_iso,
                    text_content=text,
                )
            )
    return docs
