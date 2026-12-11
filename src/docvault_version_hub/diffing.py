"""Side-by-side text unified diff and JSON form-schema structural diff."""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DocumentDiff:
    """Comparison result between two document versions."""

    old_name: str
    new_name: str
    similarity_ratio: float
    added_lines: int
    removed_lines: int
    unified_diff: str
    json_schema_diff: dict[str, Any] | None


def _compute_json_diff(old_text: str, new_text: str) -> dict[str, Any] | None:
    try:
        old_obj = json.loads(old_text)
        new_obj = json.loads(new_text)
    except json.JSONDecodeError:
        return None

    if not isinstance(old_obj, dict) or not isinstance(new_obj, dict):
        return None

    old_keys = set(old_obj.keys())
    new_keys = set(new_obj.keys())
    added = sorted(new_keys - old_keys)
    removed = sorted(old_keys - new_keys)
    changed = sorted(k for k in (old_keys & new_keys) if old_obj[k] != new_obj[k])
    return {
        "added_keys": added,
        "removed_keys": removed,
        "changed_keys": changed,
    }


def diff_documents(old_doc: dict[str, Any], new_doc: dict[str, Any]) -> DocumentDiff:
    """Compute unified text diff, similarity ratio, and optional JSON key diff."""
    old_text = str(old_doc.get("text_content", ""))
    new_text = str(new_doc.get("text_content", ""))

    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    ratio = round(difflib.SequenceMatcher(None, old_text, new_text).ratio(), 4)

    diff_lines = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=str(old_doc.get("file_name", "old")),
            tofile=str(new_doc.get("file_name", "new")),
            lineterm="",
        )
    )
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))

    json_diff = None
    if old_doc.get("extension") == ".json" and new_doc.get("extension") == ".json":
        json_diff = _compute_json_diff(old_text, new_text)

    return DocumentDiff(
        old_name=str(old_doc.get("file_name", "old")),
        new_name=str(new_doc.get("file_name", "new")),
        similarity_ratio=ratio,
        added_lines=added,
        removed_lines=removed,
        unified_diff="\n".join(diff_lines),
        json_schema_diff=json_diff,
    )
