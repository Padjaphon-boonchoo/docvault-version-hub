"""CLI entrypoint for indexing scattered folders, searching, and diffing versions."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from docvault_version_hub.config import DEFAULT_DEMO_DIR, Settings
from docvault_version_hub.diffing import diff_documents
from docvault_version_hub.registry import DocumentRegistry
from docvault_version_hub.sample_docs import build_demo_workspace


def main() -> None:
    """Execute docvault subcommands (index, search, diff, demo)."""
    parser = argparse.ArgumentParser(description="DocVault Version Hub CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    idx_p = sub.add_parser("index", help="Scan a directory and build/refresh the SQLite FTS5 registry.")
    idx_p.add_argument("directory", help="Path to scattered document directory.")

    srch_p = sub.add_parser("search", help="Search indexed documents.")
    srch_p.add_argument("query", help="Search keyword or phrase.")
    srch_p.add_argument("--latest", action="store_true", help="Restrict results to ACTIVE_LATEST documents.")

    diff_p = sub.add_parser("diff", help="Diff two indexed documents by doc_id.")
    diff_p.add_argument("old_id")
    diff_p.add_argument("new_id")

    sub.add_parser("demo", help="Seed a sample scattered workspace, index it, and run demo search/diff.")

    args = parser.parse_args()
    settings = Settings.from_env()
    registry = DocumentRegistry(settings.db_path)

    if args.command == "index":
        summary = registry.index_workspace(Path(args.directory), max_file_bytes=settings.max_file_bytes)
        print(json.dumps(asdict(summary), ensure_ascii=False, indent=2))
        return

    if args.command == "search":
        hits = registry.search(args.query, only_latest=args.latest)
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return

    if args.command == "diff":
        old_doc = registry.get_document(args.old_id)
        new_doc = registry.get_document(args.new_id)
        if not old_doc or not new_doc:
            raise SystemExit("One or both doc_ids not found in registry.")
        diff = diff_documents(old_doc, new_doc)
        print(json.dumps(asdict(diff), ensure_ascii=False, indent=2))
        return

    if args.command == "demo":
        demo_dir = build_demo_workspace(DEFAULT_DEMO_DIR)
        summary = registry.index_workspace(demo_dir)
        hits = registry.search("MOD-11", only_latest=True)
        schemas = registry.list_documents(family="citizen_form_schema")
        schema_diff = None
        if len(schemas) >= 2:
            old_d = registry.get_document(schemas[-1]["doc_id"])
            new_d = registry.get_document(schemas[0]["doc_id"])
            if old_d and new_d:
                schema_diff = asdict(diff_documents(old_d, new_d))

        print(
            json.dumps(
                {
                    "summary": asdict(summary),
                    "latest_mod11_search_hits": hits,
                    "sample_json_schema_diff": schema_diff,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
