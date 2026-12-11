"""FastAPI service exposing document indexing, FTS5 search, lineage, and version diffs."""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from docvault_version_hub import __version__
from docvault_version_hub.config import DEFAULT_DEMO_DIR, Settings
from docvault_version_hub.diffing import diff_documents
from docvault_version_hub.registry import DocumentRegistry
from docvault_version_hub.sample_docs import build_demo_workspace


class IndexRequest(BaseModel):
    """Directory path to scan and index."""

    directory: str = Field(..., min_length=1)


class DiffRequest(BaseModel):
    """Pair of document IDs to compare."""

    old_doc_id: str = Field(..., min_length=1)
    new_doc_id: str = Field(..., min_length=1)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the DocVault Version Hub FastAPI app."""
    resolved = settings or Settings.from_env()
    registry = DocumentRegistry(resolved.db_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if registry.summary_stats()["total_files"] == 0:
            demo_dir = build_demo_workspace(DEFAULT_DEMO_DIR)
            registry.index_workspace(demo_dir, max_file_bytes=resolved.max_file_bytes)
        yield

    app = FastAPI(
        title="DocVault Version Hub API",
        description="Scattered document deduplication, version lineage, diffing, and FTS5 search.",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.registry = registry

    @app.get("/health", tags=["system"])
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__, "stats": registry.summary_stats()}

    @app.post("/v1/index", tags=["indexing"])
    def index_folder(payload: IndexRequest) -> dict[str, Any]:
        target = Path(payload.directory)
        if not target.is_dir():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Directory not found: {target}")
        summary = registry.index_workspace(target, max_file_bytes=resolved.max_file_bytes)
        return asdict(summary)

    @app.get("/v1/documents", tags=["registry"])
    def documents(family: str | None = None, doc_status: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        return registry.list_documents(family=family, status=doc_status, limit=limit)

    @app.get("/v1/families", tags=["registry"])
    def families() -> list[dict[str, Any]]:
        return registry.list_families()

    @app.get("/v1/search", tags=["search"])
    def search(q: str, only_latest: bool = False, limit: int = 25) -> list[dict[str, Any]]:
        return registry.search(q, only_latest=only_latest, limit=limit)

    @app.post("/v1/diff", tags=["diff"])
    def diff(payload: DiffRequest) -> dict[str, Any]:
        old_doc = registry.get_document(payload.old_doc_id)
        new_doc = registry.get_document(payload.new_doc_id)
        if old_doc is None or new_doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document ID not found.")
        return asdict(diff_documents(old_doc, new_doc))

    @app.get("/v1/stats", tags=["observability"])
    def stats() -> dict[str, Any]:
        return registry.summary_stats()

    return app


app = create_app()
