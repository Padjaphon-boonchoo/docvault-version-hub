"""SQLite + FTS5 document registry for version lineage, deduplication, and full-text search."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docvault_version_hub.scanner import ScannedDocument, scan_directory


@dataclass(frozen=True)
class IndexSummary:
    """Summary metrics after indexing a scattered workspace."""

    scanned_files: int
    doc_families: int
    active_latest_count: int
    superseded_count: int
    exact_duplicates_count: int
    reclaimable_bytes: int


class DocumentRegistry:
    """Persistent SQLite + FTS5 registry for multi-version document management."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._db_path), timeout=5.0)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    doc_id TEXT PRIMARY KEY,
                    file_path TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    extension TEXT NOT NULL,
                    doc_family TEXT NOT NULL,
                    version_tag TEXT NOT NULL,
                    version_rank_json TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    modified_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    canonical_doc_id TEXT,
                    text_content TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
                    doc_id UNINDEXED,
                    file_name,
                    doc_family,
                    text_content,
                    tokenize='unicode61'
                )
                """
            )

    def index_workspace(self, root_dir: Path, *, max_file_bytes: int = 15 * 1024 * 1024) -> IndexSummary:
        """Scan ``root_dir``, resolve duplicates and version lineage, and rebuild index."""
        docs = scan_directory(root_dir, max_file_bytes=max_file_bytes)

        # Group by family to determine latest active vs superseded, and track SHA-256 duplicates
        by_family: dict[str, list[ScannedDocument]] = defaultdict(list)
        for doc in docs:
            by_family[doc.doc_family].append(doc)

        seen_sha_canonical: dict[str, str] = {}
        assigned_rows: list[tuple[Any, ...]] = []
        active_count = 0
        superseded_count = 0
        dup_count = 0
        reclaimable_bytes = 0

        for family, family_docs in sorted(by_family.items()):
            # Sort newest/highest version first so the canonical copy is the latest version
            ordered = sorted(
                family_docs,
                key=lambda d: (d.version_rank, d.modified_at, d.file_path),
                reverse=True,
            )
            latest_assigned = False
            for doc in ordered:
                canonical_id = seen_sha_canonical.get(doc.sha256)
                if canonical_id is not None:
                    status = "DUPLICATE"
                    dup_count += 1
                    reclaimable_bytes += doc.size_bytes
                else:
                    seen_sha_canonical[doc.sha256] = doc.doc_id
                    if not latest_assigned:
                        status = "ACTIVE_LATEST"
                        latest_assigned = True
                        active_count += 1
                    else:
                        status = "SUPERSEDED"
                        superseded_count += 1

                assigned_rows.append(
                    (
                        doc.doc_id,
                        doc.file_path,
                        doc.file_name,
                        doc.extension,
                        family,
                        doc.version_tag,
                        json.dumps(list(doc.version_rank)),
                        doc.sha256,
                        doc.size_bytes,
                        doc.modified_at,
                        status,
                        canonical_id,
                        doc.text_content,
                    )
                )

        with self._connect() as conn:
            conn.execute("DELETE FROM documents")
            conn.execute("DELETE FROM documents_fts")
            conn.executemany(
                """
                INSERT INTO documents (
                    doc_id, file_path, file_name, extension, doc_family, version_tag,
                    version_rank_json, sha256, size_bytes, modified_at, status,
                    canonical_doc_id, text_content
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                assigned_rows,
            )
            conn.executemany(
                "INSERT INTO documents_fts (doc_id, file_name, doc_family, text_content) VALUES (?, ?, ?, ?)",
                [(r[0], r[2], r[4], r[12]) for r in assigned_rows],
            )

        return IndexSummary(
            scanned_files=len(docs),
            doc_families=len(by_family),
            active_latest_count=active_count,
            superseded_count=superseded_count,
            exact_duplicates_count=dup_count,
            reclaimable_bytes=reclaimable_bytes,
        )

    def list_documents(
        self,
        *,
        family: str | None = None,
        status: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """List indexed documents filtered by optional family or status."""
        clauses: list[str] = []
        params: list[Any] = []
        if family:
            clauses.append("doc_family = ?")
            params.append(family)
        if status:
            clauses.append("status = ?")
            params.append(status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)

        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                f"""
                SELECT doc_id, file_path, file_name, extension, doc_family, version_tag,
                       sha256, size_bytes, modified_at, status, canonical_doc_id
                FROM documents
                {where_sql}
                ORDER BY doc_family, version_rank_json DESC, modified_at DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        """Retrieve a single document including its extracted text."""
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        return dict(row) if row else None

    def list_families(self) -> list[dict[str, Any]]:
        """Summarize each logical document family with version count and active latest file."""
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT
                    doc_family,
                    COUNT(*) AS total_files,
                    SUM(CASE WHEN status = 'ACTIVE_LATEST' THEN 1 ELSE 0 END) AS active_count,
                    SUM(CASE WHEN status = 'SUPERSEDED' THEN 1 ELSE 0 END) AS superseded_count,
                    SUM(CASE WHEN status = 'DUPLICATE' THEN 1 ELSE 0 END) AS duplicate_count
                FROM documents
                GROUP BY doc_family
                ORDER BY doc_family
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def search(self, query: str, *, only_latest: bool = False, limit: int = 25) -> list[dict[str, Any]]:
        """Full-text search across indexed documents using SQLite FTS5 or LIKE fallback."""
        cleaned = query.strip()
        if not cleaned:
            return []

        tokens = [t.replace('"', "") for t in cleaned.split() if t.strip()]
        fts_expr = " ".join(f'"{t}"' for t in tokens)
        latest_clause = "AND d.status = 'ACTIVE_LATEST'" if only_latest else ""

        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                f"""
                SELECT
                    d.doc_id, d.file_name, d.file_path, d.doc_family, d.version_tag, d.status,
                    snippet(documents_fts, 3, '[', ']', '...', 16) AS snippet
                FROM documents_fts
                JOIN documents d ON documents_fts.doc_id = d.doc_id
                WHERE documents_fts MATCH ? {latest_clause}
                ORDER BY bm25(documents_fts)
                LIMIT ?
                """,
                (fts_expr, limit),
            ).fetchall()
            if rows:
                return [dict(r) for r in rows]

            # Substring fallback for Thai phrases without word spaces
            like_pat = f"%{cleaned}%"
            fallback_rows = conn.execute(
                f"""
                SELECT doc_id, file_name, file_path, doc_family, version_tag, status,
                       substr(text_content, 1, 180) AS snippet
                FROM documents d
                WHERE (d.text_content LIKE ? OR d.file_name LIKE ?) {latest_clause}
                LIMIT ?
                """,
                (like_pat, like_pat, limit),
            ).fetchall()
        return [dict(r) for r in fallback_rows]

    def summary_stats(self) -> dict[str, Any]:
        """Return aggregate vault statistics."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_files,
                    COUNT(DISTINCT doc_family) AS doc_families,
                    SUM(CASE WHEN status = 'ACTIVE_LATEST' THEN 1 ELSE 0 END) AS active_latest,
                    SUM(CASE WHEN status = 'SUPERSEDED' THEN 1 ELSE 0 END) AS superseded,
                    SUM(CASE WHEN status = 'DUPLICATE' THEN 1 ELSE 0 END) AS duplicates,
                    COALESCE(SUM(CASE WHEN status = 'DUPLICATE' THEN size_bytes ELSE 0 END), 0) AS duplicate_bytes
                FROM documents
                """
            ).fetchone()
        return {
            "total_files": int(row[0] or 0),
            "doc_families": int(row[1] or 0),
            "active_latest": int(row[2] or 0),
            "superseded": int(row[3] or 0),
            "duplicates": int(row[4] or 0),
            "duplicate_bytes": int(row[5] or 0),
        }
