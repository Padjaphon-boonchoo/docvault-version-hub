"""Tests for unified & JSON schema diffing, FastAPI endpoints, and Streamlit UI."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from docvault_version_hub.api import create_app
from docvault_version_hub.config import Settings
from docvault_version_hub.diffing import diff_documents
from docvault_version_hub.registry import DocumentRegistry
from docvault_version_hub.sample_docs import build_demo_workspace


def test_json_schema_and_markdown_diff(tmp_path: Path) -> None:
    ws = build_demo_workspace(tmp_path / "ws")
    registry = DocumentRegistry(tmp_path / "vault.db")
    registry.index_workspace(ws)

    schemas = registry.list_documents(family="citizen_form_schema")
    assert len(schemas) == 2
    new_doc = registry.get_document(schemas[0]["doc_id"])
    old_doc = registry.get_document(schemas[1]["doc_id"])
    assert new_doc is not None and old_doc is not None

    d = diff_documents(old_doc, new_doc)
    assert d.json_schema_diff is not None
    assert "thai_digit_normalization" in d.json_schema_diff["added_keys"]
    assert "schema_version" in d.json_schema_diff["changed_keys"]
    assert d.added_lines > 0


def test_fastapi_endpoints(tmp_path: Path) -> None:
    ws = build_demo_workspace(tmp_path / "ws_api")
    app = create_app(Settings(db_path=tmp_path / "api.db"))

    with TestClient(app) as client:
        idx = client.post("/v1/index", json={"directory": str(ws)})
        assert idx.status_code == 200
        assert idx.json()["scanned_files"] == 9

        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["stats"]["duplicates"] == 2

        search = client.get("/v1/search", params={"q": "qa-bench", "only_latest": True})
        assert search.status_code == 200
        assert len(search.json()) == 1

        docs = client.get("/v1/documents", params={"family": "gov_autofill_spec"})
        assert docs.status_code == 200
        distinct = [d for d in docs.json() if d["status"] != "DUPLICATE"]
        assert len(distinct) == 3

        diff_res = client.post(
            "/v1/diff",
            json={"old_doc_id": distinct[-1]["doc_id"], "new_doc_id": distinct[0]["doc_id"]},
        )
        assert diff_res.status_code == 200
        assert diff_res.json()["added_lines"] > 0


def test_streamlit_hub(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DOCVAULT_DB_PATH", str(tmp_path / "st.db"))
    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(app_path, default_timeout=20)
    at.run()
    assert not at.exception
    assert len(at.dataframe) >= 1
